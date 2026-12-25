"""Patient flow tools: ED boarding, discharge delays, movements and surge projection."""
import math
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from statistics import mean

from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AdtEvent, DischargePlan, EdVisit, SeasonalIndicator, SurgicalSchedule, Unit
from app.services.policy_service import get_rules
from app.tools.base import ScopeArgs, ToolOutput, business_tool, hours_between, plural, scoped_units, unit_label
from app.tools.bed_tools import bed_snapshot, summarise

IN_DEPARTMENT = ("Waiting", "In Treatment", "Boarding")


def average(values) -> float | None:
    values = list(values)
    return round(mean(values), 1) if values else None


def delayed_discharges(session: Session, clock: datetime, hospital_id=None, unit_id=None) -> tuple[list[dict], dict, dict]:
    """Patients still in a bed after their expected discharge time plus the policy threshold."""
    rules, ref = get_rules(session, "POL-DISCH")
    units = scoped_units(session, hospital_id, unit_id)
    limit = clock - timedelta(hours=rules["delay_threshold_hours"])
    plans = session.scalars(select(DischargePlan).where(DischargePlan.unit_id.in_(units), DischargePlan.discharge_status != "Completed",
                                                        DischargePlan.expected_discharge_date <= limit)).all()
    rows = [{"discharge_plan_id": p.discharge_plan_id, "patient_id": p.patient_id, "admission_id": p.admission_id, "unit_id": p.unit_id,
             "unit": unit_label(units[p.unit_id]), "expected_discharge": p.expected_discharge_date.isoformat(), "hours_delayed": hours_between(p.expected_discharge_date, clock),
             "delay_reason": p.delay_reason or "Reason not recorded", "pending_task": p.pending_task or "Record the reason and owner", "escalated": p.escalated} for p in plans]
    return sorted(rows, key=lambda r: -r["hours_delayed"]), rules, ref


@business_tool("discharge_delay_tool", "Find delayed discharges, how long they are delayed and why.", ScopeArgs)
def discharge_delay_tool(session, clock, a: ScopeArgs) -> ToolOutput:
    rows, rules, ref = delayed_discharges(session, clock, a.hospital_id, a.unit_id)
    units = scoped_units(session, a.hospital_id, a.unit_id)
    reasons, hours = Counter(r["delay_reason"] for r in rows), defaultdict(float)
    for r in rows:
        hours[r["delay_reason"]] += r["hours_delayed"]
    long = [r for r in rows if r["hours_delayed"] > rules["escalation_delay_hours"]]
    due = session.scalar(select(func.count()).select_from(DischargePlan).where(DischargePlan.unit_id.in_(units), DischargePlan.discharge_status != "Completed",
                         DischargePlan.expected_discharge_date > clock, DischargePlan.expected_discharge_date <= clock + timedelta(hours=24)))
    past = session.scalars(select(DischargePlan).where(DischargePlan.unit_id.in_(units), DischargePlan.discharge_status == "Completed",
                                                       DischargePlan.estimated_discharge_time > clock - timedelta(days=14))).all()
    history = Counter(p.delay_reason for p in past if p.delay_reason)
    out = ToolOutput({"delayed_count": len(rows), "delayed": rows, "over_escalation_limit": len(long), "average_delay_hours": average(r["hours_delayed"] for r in rows),
                      "by_reason": [{"reason": k, "count": v, "bed_hours_lost": round(hours[k], 1)} for k, v in reasons.most_common()],
                      "by_unit": dict(Counter(r["unit"] for r in rows)), "due_next_24h": due,
                      "last_14_days": {"completed": len(past), "delayed": sum(history.values()), "by_reason": dict(history.most_common())}, "policy": ref})
    if rows:
        out.add("DIS-count", f"{plural(len(rows), 'patient is', 'patients are')} still in a bed after the expected discharge time, by {out.data['average_delay_hours']} hours on average",
                len(rows), "discharge_plans")
        out.add("DIS-reasons", "Recorded delay reasons: " + ", ".join(f"{k.lower()} ({v})" for k, v in reasons.most_common()), dict(reasons), "discharge_plans")
        if long:
            out.add("DIS-long", f"{plural(len(long), 'delay')} exceed{'s' if len(long) == 1 else ''} the {rules['escalation_delay_hours']} hour escalation limit", len(long), "discharge_plans")
    else:
        out.add("DIS-count", "No discharges are currently delayed", 0, "discharge_plans")
    out.add("DIS-due", f"{plural(due, 'discharge is', 'discharges are')} expected in the next 24 hours", due, "discharge_plans")
    if reasons["Reason not recorded"]:
        out.warnings.append(f"{plural(reasons['Reason not recorded'], 'delayed discharge has', 'delayed discharges have')} no recorded reason, which breaks the discharge policy.")
    return out


@business_tool("ed_boarding_analysis_tool", "Analyse emergency patients waiting, boarding time and which units they are waiting for.", ScopeArgs)
def ed_boarding_analysis_tool(session, clock, a: ScopeArgs) -> ToolOutput:
    rules, ref = get_rules(session, "POL-ESC")
    # A unit belongs to one hospital, so only that hospital's emergency queue applies.
    hospital_id = session.get(Unit, a.unit_id).hospital_id if a.unit_id else a.hospital_id
    units = scoped_units(session, hospital_id)
    q = select(EdVisit)
    if hospital_id:
        q = q.where(EdVisit.hospital_id == hospital_id)
    here = session.scalars(q.where(EdVisit.disposition.in_(IN_DEPARTMENT))).all()
    boarders = [v for v in here if v.disposition == "Boarding" and (not a.unit_id or a.unit_id.endswith("-ED") or v.target_unit == a.unit_id)]
    recent = session.scalars(q.where(EdVisit.arrival_time > clock - timedelta(hours=24))).all()
    finished = session.scalars(q.where(EdVisit.boarding_end > clock - timedelta(hours=24), EdVisit.boarding_end <= clock)).all()
    rows = sorted(({"ed_visit_id": v.ed_visit_id, "patient_id": v.patient_id, "hospital_id": v.hospital_id, "triage_category": v.triage_category,
                    "target_unit": v.target_unit, "target": unit_label(units[v.target_unit]), "boarding_since": v.boarding_start.isoformat(),
                    "boarding_hours": hours_between(v.boarding_start, clock)} for v in boarders), key=lambda r: -r["boarding_hours"])
    beds = bed_snapshot(session, clock, hospital_id)
    demand = []
    for uid, n in Counter(r["target_unit"] for r in rows).most_common():
        s = summarise([b for b in beds if b["unit_id"] == uid])
        demand.append({"unit_id": uid, "unit": unit_label(units[uid]), "boarding": n, "ready_beds": s["ready"], "blocked_beds": s["blocked"],
                       "vacant_beds": s["vacant"], "occupancy_pct": s["occupancy_pct"], "longest_hours": max(r["boarding_hours"] for r in rows if r["target_unit"] == uid)})
    alert = [r for r in rows if r["boarding_hours"] > rules["boarding_alert_hours"]]
    critical = [r for r in rows if r["boarding_hours"] > rules["boarding_critical_hours"]]
    done_hours = [hours_between(v.boarding_start, v.boarding_end) for v in finished]
    waits = defaultdict(list)
    for v in recent:
        if v.wait_duration_minutes is not None:
            waits[v.triage_category].append(v.wait_duration_minutes)
    out = ToolOutput({
        "in_department": len(here), "waiting_assessment": sum(v.disposition == "Waiting" for v in here), "in_treatment": sum(v.disposition == "In Treatment" for v in here),
        "boarding_count": len(rows), "boarders": rows, "average_boarding_hours": average(r["boarding_hours"] for r in rows), "longest_boarding_hours": rows[0]["boarding_hours"] if rows else None,
        "over_alert_limit": len(alert), "over_critical_limit": len(critical), "demand_by_unit": demand,
        "last_24h": {"arrivals": len(recent), "admitted_from_boarding": len(finished), "average_completed_boarding_hours": average(done_hours),
                     "average_wait_minutes": average(m for w in waits.values() for m in w)},
        "wait_by_triage": [{"triage_category": k if k is not None else "Unknown", "average_wait_minutes": average(v), "patients": len(v)}
                           for k, v in sorted(waits.items(), key=lambda x: x[0] or 9)],
        "limits": {"alert_hours": rules["boarding_alert_hours"], "critical_hours": rules["boarding_critical_hours"], "alert_count": rules["boarders_alert_count"]}, "policy": ref})
    if rows:
        out.add("ED-boarding", f"{plural(len(rows), 'emergency patient is', 'emergency patients are')} boarding, for {out.data['average_boarding_hours']} hours on average and {rows[0]['boarding_hours']} hours at most",
                len(rows), "ed_visits")
        for d in demand[:4]:
            out.add(f"ED-{d['unit_id']}", f"{plural(d['boarding'], 'boarding patient needs', 'boarding patients need')} {d['unit']}, which has {plural(d['vacant_beds'], 'vacant bed')} and {plural(d['ready_beds'], 'ready bed')}",
                    {"boarding": d["boarding"], "ready": d["ready_beds"]}, "ed_visits, bed_status_logs")
        if alert:
            out.add("ED-alert", f"{plural(len(alert), 'patient has', 'patients have')} been boarding for more than {rules['boarding_alert_hours']} hours, {len(critical)} for more than {rules['boarding_critical_hours']} hours",
                    len(alert), "ed_visits")
    else:
        out.add("ED-boarding", "No emergency patients are boarding", 0, "ed_visits")
    out.add("ED-waiting", f"{plural(out.data['waiting_assessment'], 'patient is', 'patients are')} waiting for a first assessment and {out.data['in_treatment']} in treatment",
            out.data["waiting_assessment"], "ed_visits")
    return out


class MovementArgs(ScopeArgs):
    days: int = Field(7, ge=1, le=60, description="How many days of history to analyse")


def daily_flow(session: Session, clock: datetime, days: int, hospital_id=None, unit_id=None) -> list[dict]:
    """Admissions, discharges and transfers per 24-hour period ending at the data clock."""
    units, start = scoped_units(session, hospital_id, unit_id), clock - timedelta(days=days)
    counts = [Counter() for _ in range(days)]
    for e in session.scalars(select(AdtEvent).where(AdtEvent.event_timestamp > start, AdtEvent.event_timestamp <= clock)):
        slot = min(int((e.event_timestamp - start).total_seconds() // 86400), days - 1)
        if e.event_type == "Discharge" and e.from_unit in units:
            counts[slot]["discharges"] += 1
        elif e.event_type == "Admission" and e.to_unit in units:
            counts[slot]["admissions"] += 1
        elif e.event_type == "Transfer" and (e.to_unit in units or e.from_unit in units):
            counts[slot]["transfers"] += 1
    return [{"date": (start + timedelta(days=i + 1)).date().isoformat(), "admissions": c["admissions"], "discharges": c["discharges"], "transfers": c["transfers"]}
            for i, c in enumerate(counts)]


@business_tool("patient_movement_tool", "Compare admissions, discharges and transfers over recent days.", MovementArgs)
def patient_movement_tool(session, clock, a: MovementArgs) -> ToolOutput:
    days = daily_flow(session, clock, a.days, a.hospital_id, a.unit_id)
    adm, dis = sum(d["admissions"] for d in days), sum(d["discharges"] for d in days)
    last = days[-1]
    out = ToolOutput({"daily": days, "total_admissions": adm, "total_discharges": dis, "net_change": adm - dis, "total_transfers": sum(d["transfers"] for d in days)})
    out.add("FLOW-net", f"Over {plural(a.days, 'day')} there were {adm} admissions and {dis} discharges; in the last 24 hours, {last['admissions']} and {last['discharges']}",
            {"admissions": adm, "discharges": dis}, "adt_events")
    return out


class SurgeArgs(ScopeArgs):
    admission_increase_pct: float | None = Field(None, ge=0, le=200, description="Extra emergency admissions in percent. Empty uses the seasonal indicators.")
    horizon_hours: int = Field(24, ge=6, le=72, description="Hours to look ahead")


@business_tool("surge_projection_tool", "Estimate bed supply, demand and extra nurses needed if emergency admissions rise.", SurgeArgs)
def surge_projection_tool(session, clock, a: SurgeArgs) -> ToolOutput:
    rules, ref = get_rules(session, "POL-SURGE")
    ratios = get_rules(session, "POL-STAFF")[0]["patients_per_nurse"]
    end, scale = clock + timedelta(hours=a.horizon_hours), a.horizon_hours / 24
    increase, basis = a.admission_increase_pct, "requested scenario"
    if increase is None:
        rows = session.scalars(select(SeasonalIndicator).where(SeasonalIndicator.date > clock.date(), SeasonalIndicator.date <= end.date())).all()
        per_day = defaultdict(float)
        for r in rows:
            per_day[r.date] += r.expected_admission_change
        increase, basis = round(mean(per_day.values()), 1) if per_day else 0.0, "seasonal indicators"
    beds = bed_snapshot(session, clock, a.hospital_id, a.unit_id)
    units = {k: u for k, u in scoped_units(session, a.hospital_id, a.unit_id).items() if u.ward_type != "Emergency"}
    week = clock - timedelta(days=7)
    decisions = Counter(session.scalars(select(EdVisit.target_unit).where(EdVisit.boarding_start > week, EdVisit.boarding_start <= clock)))
    waiting = Counter(session.scalars(select(EdVisit.target_unit).where(EdVisit.disposition == "Boarding")))
    leaving = Counter(session.scalars(select(DischargePlan.unit_id).where(DischargePlan.discharge_status != "Completed", DischargePlan.expected_discharge_date <= end)))
    surgery = Counter(session.scalars(select(SurgicalSchedule.required_unit).where(SurgicalSchedule.status == "Scheduled", SurgicalSchedule.scheduled_start > clock, SurgicalSchedule.scheduled_start <= end)))
    rows = []
    for uid, u in units.items():
        mine = [b for b in beds if b["unit_id"] == uid]
        s = summarise(mine)
        returning = sum(1 for b in mine if b["readiness"] == "Blocked" and b["estimated_ready_time"] and datetime.fromisoformat(b["estimated_ready_time"]) <= end)
        base = decisions[uid] / 7 * scale
        new = math.ceil(base * (1 + increase / 100))
        demand, supply = waiting[uid] + new + surgery[uid], s["ready"] + returning + leaving[uid]
        extra = max(0, demand - leaving[uid])
        rows.append({"unit_id": uid, "unit": unit_label(u), "usual_admissions": round(base, 1), "expected_admissions": new, "already_boarding": waiting[uid], "elective": surgery[uid],
                     "ready_now": s["ready"], "returning_beds": returning, "expected_discharges": leaving[uid], "demand": demand, "supply": supply, "shortfall": max(0, demand - supply),
                     "extra_nurses_per_shift": max(0, math.ceil((s["occupied"] + min(extra, s["vacant"])) / ratios[u.bed_type]) - math.ceil(s["occupied"] / ratios[u.bed_type]))})
    rows.sort(key=lambda r: -r["shortfall"])
    inpatient = summarise([b for b in beds if b["ward_type"] != "Emergency"])
    boarding = sum(waiting[u] for u in units)
    level = 2 if inpatient["occupancy_pct"] >= rules["level2_occupancy_pct"] or boarding >= rules["level2_boarders"] else \
        1 if inpatient["occupancy_pct"] >= rules["level1_occupancy_pct"] or boarding >= rules["level1_boarders"] else 0
    short, demand, supply = sum(r["shortfall"] for r in rows), sum(r["demand"] for r in rows), sum(r["supply"] for r in rows)
    out = ToolOutput({"admission_increase_pct": increase, "increase_basis": basis, "horizon_hours": a.horizon_hours, "until": end.isoformat(), "units": rows, "total_demand": demand, "total_supply": supply,
                      "total_shortfall": short, "current_surge_level": level, "boarding": boarding, "occupancy_pct": inpatient["occupancy_pct"],
                      "extra_nurses_per_shift": sum(r["extra_nurses_per_shift"] for r in rows),
                      "assumptions": ["Usual demand is the average of the last 7 days.", "Discharges leave at their expected time.", "Beds return at their estimated ready time.", "Beds in one unit do not cover another unit."],
                      "policy": ref})
    out.add("SUR-level", f"Current conditions meet Surge Level {level}" if level else "Current conditions are below Surge Level 1", level, "bed_status_logs, ed_visits, policies")
    out.data["level_reason"] = f"{inpatient['occupancy_pct']}% occupancy and {plural(boarding, 'boarding patient')}"
    out.add("SUR-reason", f"Surge level is based on {out.data['level_reason']}", {"occupancy": inpatient["occupancy_pct"], "boarding": boarding}, "bed_status_logs, ed_visits")
    out.add("SUR-demand", f"With {increase:g}% more emergency admissions ({basis}), {demand} patients will need a bed in the next {a.horizon_hours} hours and about {supply} beds will be available",
            {"demand": demand, "supply": supply}, "ed_visits, discharge_plans, surgical_schedules, bed_status_logs")
    parts = {k: sum(r[k] for r in rows) for k in ("ready_now", "returning_beds", "expected_discharges")}
    out.add("SUR-supply", f"The {supply} beds are {parts['ready_now']} ready now, {parts['returning_beds']} blocked beds expected back and {parts['expected_discharges']} expected discharges", parts, "bed_status_logs, discharge_plans")
    if short:
        top = [r for r in rows if r["shortfall"]]
        out.add("SUR-short", f"{plural(short, 'bed')} short across {plural(len(top), 'unit')}: " + ", ".join(f"{r['unit']} {r['shortfall']}" for r in top[:5]), short, "calculated projection")
    return out
