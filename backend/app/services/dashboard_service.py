"""Numbers for the dashboard pages. They come from the same tools the agents use, so both always agree."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Hospital, AppState, DischargePlan, EdVisit, Investigation, IsolationCleaning, Recommendation, ShiftRoster, Staff, StaffingBudget, WardCensus
from app.services.database import get_clock
from app.services.policy_service import list_conflicts
from app.tools import TOOLS
from app.tools.base import hours_between, plural, scoped_units, unit_label
from app.tools.bed_tools import bed_snapshot, summarise
from app.tools.patient_flow_tools import average, daily_flow
from app.tools.staffing_tools import NOT_WORKING, NURSE_TITLES, staffing_position


class ToolFailed(Exception):
    pass


def tool_data(name: str, **params) -> dict:
    r = TOOLS[name].func(**{k: v for k, v in params.items() if v is not None})
    if not r["ok"]:
        raise ToolFailed(r["error"])
    return r["data"]


def _visits(session: Session, clock: datetime, days: int, hospital_id: str | None) -> list[EdVisit]:
    q = select(EdVisit).where(EdVisit.arrival_time > clock - timedelta(days=days))
    return session.scalars(q.where(EdVisit.hospital_id == hospital_id) if hospital_id else q).all()


def _ed_at(visits: list[EdVisit], t: datetime) -> tuple[int, int, float]:
    """(waiting for assessment, boarding, average boarding hours) at one moment."""
    waiting = sum(v.arrival_time <= t < v.arrival_time + timedelta(minutes=v.wait_duration_minutes or 0) or (v.disposition == "Waiting" and v.arrival_time <= t) for v in visits)
    # An 'Admitted' visit with no boarding end is a known data defect, so it is left out.
    boarding = [hours_between(v.boarding_start, t) for v in visits if v.boarding_start and v.boarding_start <= t and (v.boarding_end > t if v.boarding_end else v.disposition == "Boarding")]
    return waiting, len(boarding), average(boarding) or 0.0


def overview(session: Session, hospital_id=None, unit_id=None) -> dict:
    clock, day_ago = get_clock(session), get_clock(session) - timedelta(days=1)
    units = scoped_units(session, hospital_id, unit_id)
    bed = summarise(bed_snapshot(session, clock, hospital_id, unit_id))
    ed = tool_data("ed_boarding_analysis_tool", hospital_id=hospital_id, unit_id=unit_id)
    dis = tool_data("discharge_delay_tool", hospital_id=hospital_id, unit_id=unit_id)
    rows, _ = staffing_position(session, clock, hospital_id, unit_id, "next")
    now_rows, _ = staffing_position(session, clock, hospital_id, unit_id, "current")
    prev = session.execute(select(func.sum(WardCensus.occupied_beds), func.sum(WardCensus.total_operational_beds)).where(WardCensus.unit_id.in_(units), WardCensus.census_date == day_ago.date())).one()
    visits = _visits(session, clock, 10, hospital_id)
    if unit_id and not unit_id.endswith("-ED"):
        visits = [v for v in visits if v.target_unit == unit_id]
    was_waiting, was_boarding, was_hours = _ed_at(visits, day_ago)
    limit = day_ago - timedelta(hours=1)
    was_delayed = session.scalar(select(func.count()).select_from(DischargePlan).where(DischargePlan.unit_id.in_(units), DischargePlan.expected_discharge_date <= limit,
                                                                                      (DischargePlan.estimated_discharge_time > day_ago) | (DischargePlan.discharge_status != "Completed")))
    gap, gap_now = sum(r["gap"] for r in rows), sum(r["gap"] for r in now_rows)
    waiting = ed["waiting_assessment"] if not unit_id or unit_id.endswith("-ED") else 0

    def kpi(key, label, value, unit, before, good, note, compare="vs 24 h ago"):
        delta = round(value - before, 1) if before is not None and value is not None else None
        return {"key": key, "label": label, "value": value, "unit": unit, "delta": delta, "delta_label": compare, "good_direction": good, "note": note}

    kpis = [
        kpi("operational", "Operational beds", bed["operational_beds"], "", prev[1], "up", f"{bed['total_beds']} beds in total, {bed['total_beds'] - bed['operational_beds']} under maintenance"),
        kpi("occupied", "Occupied beds", bed["occupied"], "", prev[0], None, f"{bed['vacant']} physically vacant"),
        kpi("available", "Beds ready now", bed["ready"], "", None, "up", f"{bed['blocked']} vacant beds are blocked"),
        kpi("occupancy", "Bed occupancy", bed["occupancy_pct"], "%", round(100 * prev[0] / prev[1], 1) if prev[1] else None, "down", "Target is 85% or less"),
        kpi("ed_waiting", "ED patients waiting", waiting + ed["boarding_count"], "", was_waiting + was_boarding, "down", f"{ed['boarding_count']} need a bed, {waiting} need assessment"),
        kpi("ed_boarding", "Average ED boarding", ed["average_boarding_hours"] or 0, "h", was_hours, "down", f"Longest wait {ed['longest_boarding_hours'] or 0} h"),
        kpi("delayed", "Delayed discharges", dis["delayed_count"], "", was_delayed, "down", f"{dis['due_next_24h']} discharges due in 24 h"),
        kpi("staff_gap", "Nurse shortage", gap, "", gap_now, "down", f"{rows[0]['shift']} shift, {plural(sum(r['gap'] > 0 for r in rows), 'unit')} short", "vs current shift"),
    ]
    alerts = _alerts(session, clock, hospital_id, unit_id, ed, dis, rows)
    worst = "critical" if any(a["severity"] == "critical" for a in alerts) else "warning" if alerts else "normal"
    recent = session.scalars(select(Investigation).order_by(Investigation.created_at.desc()).limit(5)).all()
    recs = session.scalars(select(Recommendation).order_by(Recommendation.created_at.desc(), Recommendation.recommendation_id).limit(5)).all()
    return {"data_clock": clock.isoformat(), "kpis": kpis, "alerts": alerts, "operational_status": {"level": worst, "label": {"critical": "Critical pressure", "warning": "Under pressure", "normal": "Normal operation"}[worst]},
            "bed_status": _bed_status(bed),
            "recent_investigations": [{"investigation_id": i.investigation_id, "question": i.question, "status": i.status, "intent": i.intent, "created_at": i.created_at.isoformat()} for i in recent],
            "recent_recommendations": [{"recommendation_id": r.recommendation_id, "investigation_id": r.investigation_id, "title": r.title, "priority": r.priority, "status": r.status} for r in recs],
            "pending_approvals": session.scalar(select(func.count()).select_from(Recommendation).where(Recommendation.status == "Pending")),
            "data_quality": session.get(AppState, "data_quality").value["issues"]}


def _bed_status(s: dict) -> list[dict]:
    return [{"status": "Occupied", "count": s["occupied"]}, {"status": "Ready", "count": s["ready"]}] + [{"status": k, "count": v} for k, v in s["blocked_by_reason"].items()]


def _alerts(session, clock, hospital_id, unit_id, ed, dis, staffing) -> list[dict]:
    alerts = []

    def add(severity, category, title, detail, link, question, hospital=hospital_id, policy_id=None):
        # "Fix this" hands the question to the agents, limited to that hospital.
        alerts.append({"severity": severity, "category": category, "title": title, "detail": detail, "link": link, "question": question, "hospital_id": hospital, "policy_id": policy_id})

    for u in tool_data("occupancy_analysis_tool", hospital_id=hospital_id, unit_id=unit_id)["units"]:
        if u["level"] == "Critical":
            add("critical", "Capacity", f"{u['unit_name']} ({u['hospital_id']}) is {u['occupancy_pct']}% full", f"{u['ready']} ready, {u['blocked']} blocked beds", "/bed-flow",
                f"How can we free beds in {u['unit_name']} ({u['hospital_id']})?", u["hospital_id"])
    if ed["over_critical_limit"]:
        add("critical", "Emergency", f"{plural(ed['over_critical_limit'], 'patient')} boarding over {ed['limits']['critical_hours']} hours", f"{ed['boarding_count']} boarding in total", "/bed-flow",
            "How can we move the emergency patients who are boarding?")
    for r in sorted(staffing, key=lambda r: -r["gap"]):
        if r["gap"]:
            add("critical" if r["bed_type"] == "ICU" else "warning", "Staffing", f"{r['unit']} is short of {plural(r['gap'], 'nurse')}", f"{r['shift']} shift: {r['available_qualified']} of {r['required']} required", "/staffing",
                f"How can we cover the nurse shortage in {r['unit']}?", r["unit_id"].split("-")[0])
    ready = tool_data("bed_readiness_tool", hospital_id=hospital_id, unit_id=unit_id)
    if ready["cleaning_past_target"]:
        add("warning", "Capacity", f"{plural(len(ready['cleaning_past_target']), 'bed')} past the cleaning target", ", ".join(ready["cleaning_past_target"][:4]), "/bed-flow",
            "How can we get the beds past the cleaning target ready?")
    if dis["over_escalation_limit"]:
        add("warning", "Discharge", f"{plural(dis['over_escalation_limit'], 'discharge')} delayed past the escalation limit", f"{dis['delayed_count']} delayed in total", "/bed-flow", "How can we clear the delayed discharges?")
    theatre = tool_data("theatre_schedule_tool", hospital_id=hospital_id, unit_id=unit_id)
    if theatre["conflicts"]:
        add("warning", "Theatre", f"{plural(len(theatre['conflicts']), 'theatre conflict')} in the next 48 hours", ", ".join(sorted({c["theatre_id"] for c in theatre["conflicts"]})), "/overview",
            "How can we fix the theatre scheduling conflicts?")
    for c in list_conflicts(session):
        name = (c["active_versions"] or c["excluded_versions"])[0]["policy_name"]
        add("warning", "Policy", f"{name} needs review", c["message"], "/policies", f"Which {name} version applies?", policy_id=c["policy_id"] if c["state"] == "conflict" else None)
    return sorted(alerts, key=lambda a: a["severity"] != "critical")


def patient_flow(session: Session, days: int, hospital_id=None, unit_id=None) -> dict:
    clock = get_clock(session)
    visits = _visits(session, clock, 14, hospital_id)
    if unit_id and not unit_id.endswith("-ED"):
        visits = [v for v in visits if v.target_unit == unit_id]
    trend = []
    for i in range(12, -1, -1):
        t = clock - timedelta(hours=6 * i)
        waiting, boarding, _ = _ed_at(visits, t)
        trend.append({"time": t.isoformat(), "waiting": waiting, "boarding": boarding})
    return {"daily": daily_flow(session, clock, days, hospital_id, unit_id), "ed_trend": trend}


def occupancy(session: Session, days: int, hospital_id=None, unit_id=None) -> dict:
    data, units = tool_data("occupancy_analysis_tool", hospital_id=hospital_id, unit_id=unit_id), scoped_units(session, hospital_id, unit_id)
    q = (select(WardCensus.census_date, func.sum(WardCensus.occupied_beds), func.sum(WardCensus.total_operational_beds)).where(WardCensus.unit_id.in_(units), WardCensus.census_date > get_clock(session).date() - timedelta(days=days))
         .group_by(WardCensus.census_date).order_by(WardCensus.census_date))
    data["history"] = [{"date": d.isoformat(), "occupancy_pct": round(100 * o / t, 1)} for d, o, t in session.execute(q)]
    return data


def turnaround(session: Session, hospital_id=None, unit_id=None) -> list[dict]:
    """Average hours from a bed being vacated to cleaning finished, over the last 14 days."""
    units, hours = scoped_units(session, hospital_id, unit_id), defaultdict(list)
    q = select(IsolationCleaning).where(IsolationCleaning.cleaning_status == "Completed", IsolationCleaning.cleaning_completed > get_clock(session) - timedelta(days=14))
    for c in session.scalars(q):
        uid = c.bed_id.rsplit("-", 1)[0]
        if uid in units:
            hours[uid].append(hours_between(c.cleaning_requested, c.cleaning_completed))
    return sorted(({"unit": unit_label(units[k]), "unit_id": k, "average_hours": average(v), "cleans": len(v)} for k, v in hours.items()), key=lambda r: -r["average_hours"])


def bottlenecks(session: Session, hospital_id=None, unit_id=None) -> list[dict]:
    """Units where waiting patients outnumber ready beds, with what is holding capacity back."""
    ed = tool_data("ed_boarding_analysis_tool", hospital_id=hospital_id, unit_id=unit_id)
    delayed = Counter(d["unit_id"] for d in tool_data("discharge_delay_tool", hospital_id=hospital_id, unit_id=unit_id)["delayed"])
    rows = [{**d, "delayed_discharges": delayed[d["unit_id"]], "unmet": d["boarding"] - d["ready_beds"]} for d in ed["demand_by_unit"] if d["boarding"] > d["ready_beds"]]
    return sorted(rows, key=lambda r: -r["unmet"])


def staffing(session: Session, hospital_id=None, unit_id=None) -> dict:
    clock, units = get_clock(session), scoped_units(session, hospital_id, unit_id)
    people = session.scalars(select(Staff).where(Staff.home_unit_id.in_(units))).all()
    nurse = {p.staff_id for p in people if p.designation in NURSE_TITLES}
    today = session.scalars(select(ShiftRoster).where(ShiftRoster.unit_id.in_(units), ShiftRoster.start_time > clock - timedelta(hours=12), ShiftRoster.start_time <= clock + timedelta(hours=24)).order_by(ShiftRoster.start_time)).all()
    working = [r for r in today if r.roster_status not in NOT_WORKING]
    on_duty = {r.staff_id for r in working if r.start_time <= clock < r.end_time}
    away = {r.staff_id for r in today if r.roster_status in ("Sick Leave", "On Leave")}
    active = {p.staff_id for p in people if p.employment_status == "Active"}
    next_rows, book = staffing_position(session, clock, hospital_id, unit_id, "next")
    shifts = defaultdict(lambda: Counter())
    for r in today:
        key = (r.start_time, r.shift_type)
        shifts[key]["working" if r.roster_status not in NOT_WORKING else "absent" if r.roster_status != "Requested" else "requested"] += 1
    dept = defaultdict(Counter)
    for p in people:
        dept[p.home_unit_id]["total"] += 1
        dept[p.home_unit_id]["on_duty"] += p.staff_id in on_duty
        dept[p.home_unit_id]["available"] += p.staff_id in active - away - on_duty
    icu = next(iter([u for u in units.values() if u.bed_type == "ICU"]), None)
    ot = Counter()
    for d, hours in session.execute(select(ShiftRoster.shift_date, func.count()).where(ShiftRoster.unit_id.in_(units), ShiftRoster.is_overtime, ShiftRoster.shift_date > clock.date() - timedelta(days=14), ShiftRoster.shift_date <= clock.date())
                                    .group_by(ShiftRoster.shift_date)):
        ot[d] = hours
    return {"totals": {"staff": len(people), "nurses": len(nurse), "active": len(active), "available": len(active - away - on_duty), "on_duty": len(on_duty), "absent": len(away - on_duty),
                       "icu_qualified": sum(book.skills[s].get("ICU Nursing") is not None and book.skills[s]["ICU Nursing"].certification_status == "Valid" for s in active) if icu or unit_id is None else 0,
                       "gap": sum(r["gap"] for r in next_rows)},
            "next_shift": {"name": next_rows[0]["shift"], "start": next_rows[0]["shift_start"], "units": next_rows},
            "by_shift": [{"shift": f"{name} {start:%d %b}", "start": start.isoformat(), "working": c["working"], "absent": c["absent"], "requested": c["requested"]} for (start, name), c in sorted(shifts.items())],
            "by_department": [{"unit_id": k, "unit": unit_label(units[k]), "total": v["total"], "on_duty": v["on_duty"], "off_duty": v["available"]} for k, v in sorted(dept.items(), key=lambda x: -x[1]["total"])],
            "overtime_shifts": [{"date": (clock.date() - timedelta(days=i)).isoformat(), "shifts": ot[clock.date() - timedelta(days=i)]} for i in range(13, -1, -1)]}


def duty_list(session: Session, hospital_id=None, unit_id=None) -> dict:
    """Every staff member with their duty time: the shift they are on now, or their next one."""
    clock, units = get_clock(session), scoped_units(session, hospital_id, unit_id)
    people = session.scalars(select(Staff).where(Staff.home_unit_id.in_(units)).order_by(Staff.staff_name)).all()
    names = dict(session.execute(select(Hospital.hospital_id, Hospital.hospital_name)).all())
    rows = session.scalars(select(ShiftRoster).where(ShiftRoster.staff_id.in_([p.staff_id for p in people]), ShiftRoster.end_time > clock, ShiftRoster.start_time <= clock + timedelta(days=3)).order_by(ShiftRoster.start_time)).all()
    mine = defaultdict(list)
    for r in rows:
        mine[r.staff_id].append(r)
    staff_rows, counts = [], defaultdict(Counter)
    for p in people:
        working = [r for r in mine[p.staff_id] if r.roster_status not in NOT_WORKING]
        now = next((r for r in working if r.start_time <= clock), None)
        absent = next((r for r in mine[p.staff_id] if r.roster_status in ("Sick Leave", "On Leave") and r.start_time <= clock + timedelta(hours=24)), None)
        status = "On duty" if now else "Absent" if absent else "Not active" if p.employment_status != "Active" else "Off duty"
        duty = now or absent or next(iter(working), None)
        counts[p.hospital_id][status] += 1
        staff_rows.append({"staff_id": p.staff_id, "staff_name": p.staff_name, "designation": p.designation, "unit": unit_label(units[p.home_unit_id]), "status": status,
                           "duty": duty and {"shift": duty.shift_type, "start": duty.start_time.isoformat(), "end": duty.end_time.isoformat()}})
    order = {"On duty": 0, "Absent": 1, "Off duty": 2, "Not active": 3}
    staff_rows.sort(key=lambda s: order[s["status"]])
    shifts = {}
    for r in rows:
        c = shifts.setdefault((r.start_time, r.end_time, r.shift_type), Counter())
        c["working"] += r.roster_status not in NOT_WORKING
        c["absent"] += r.roster_status in ("Sick Leave", "On Leave")
    return {"staff": staff_rows, "roles": [{"designation": k, "count": v} for k, v in Counter(p.designation for p in people).most_common()],
            "hospitals": [{"hospital_id": h, "hospital_name": names[h], "total": sum(c.values()), "on_duty": c["On duty"], "off_duty": c["Off duty"], "absent": c["Absent"]} for h, c in sorted(counts.items())],
            "shifts": [{"shift": name, "start": start.isoformat(), "end": end.isoformat(), "working": c["working"], "absent": c["absent"], "now": start <= clock} for (start, end, name), c in sorted(shifts.items(), key=lambda x: x[0])[:3]]}


def budget(session: Session, hospital_id=None, unit_id=None) -> dict:
    clock, units = get_clock(session), scoped_units(session, hospital_id, unit_id)
    month, rows = clock.strftime("%Y-%m"), session.scalars(select(StaffingBudget).where(StaffingBudget.unit_id.in_(units))).all()
    now, trend = [b for b in rows if b.month == month], defaultdict(Counter)
    for b in rows:
        trend[b.month]["overtime_spent"] += b.overtime_spent
        trend[b.month]["overtime_budget"] += b.overtime_budget
    total = lambda f: sum(getattr(b, f) for b in now)
    return {"month": month, "currency": get_settings().currency, "totals": {f: total(f) for f in ("allocated_budget", "spent_budget", "remaining_budget", "overtime_budget", "overtime_spent")},
            "units": sorted(({"unit_id": b.unit_id, "unit": unit_label(units[b.unit_id]), "allocated": b.allocated_budget, "spent": b.spent_budget, "remaining": b.remaining_budget, "used_pct": round(100 * b.spent_budget / b.allocated_budget, 1),
                              "overtime_budget": b.overtime_budget, "overtime_spent": b.overtime_spent} for b in now), key=lambda r: -r["used_pct"]),
            "overtime_trend": [{"month": m, **v} for m, v in sorted(trend.items())]}
