"""Bed tools: lookup, occupancy and readiness."""
from collections import Counter
from datetime import datetime
from typing import Literal

from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Bed, BedStatusLog, Equipment, IsolationCleaning
from app.services.policy_service import get_rules
from app.tools.base import ScopeArgs, ToolOutput, business_tool, hours_between, pct, plural, scoped_units, unit_label

BLOCK_LABELS = {"Cleaning": "Awaiting cleaning", "Maintenance": "Maintenance", "Isolation Hold": "Isolation hold",
                "Reserved": "Reserved", "Record conflict": "Records disagree"}


def bed_snapshot(session: Session, clock: datetime, hospital_id: str | None = None, unit_id: str | None = None) -> list[dict]:
    """Current state of every bed: latest status log entry joined with any open cleaning record."""
    rank = func.row_number().over(partition_by=BedStatusLog.bed_id, order_by=(BedStatusLog.status_timestamp.desc(), BedStatusLog.status_id.desc()))
    latest = select(BedStatusLog, rank.label("rn")).where(BedStatusLog.status_timestamp <= clock).subquery()
    q = select(Bed, latest.c.status, latest.c.status_timestamp, latest.c.blocked_reason).outerjoin(latest, (latest.c.bed_id == Bed.bed_id) & (latest.c.rn == 1))
    if hospital_id:
        q = q.where(Bed.hospital_id == hospital_id)
    if unit_id:
        q = q.where(Bed.unit_id == unit_id)
    units = scoped_units(session, hospital_id, unit_id)
    cleaning = {c.bed_id: c for c in session.scalars(select(IsolationCleaning).where(IsolationCleaning.cleaning_status != "Completed")
                                                     .order_by(IsolationCleaning.cleaning_requested))}
    beds = []
    for bed, status, since, reason in session.execute(q.order_by(Bed.bed_id)):
        clean = cleaning.get(bed.bed_id)
        if status == "Occupied":
            readiness, block = "Occupied", None
        elif status is None or bed.operational_status != "Operational":
            readiness, block = "Blocked", "Maintenance"
        elif status == "Available" and clean:
            readiness, block = "Blocked", "Record conflict"
            reason = "Status log says Available but the cleaning record is still open"
        elif status == "Available":
            readiness, block = "Ready", None
        else:
            readiness, block = "Blocked", status
        needs_cleaning = clean is not None and status != "Occupied"
        beds.append({
            "bed_id": bed.bed_id, "hospital_id": bed.hospital_id, "unit_id": bed.unit_id, "unit_name": units[bed.unit_id].unit_name,
            "ward_type": bed.ward_type, "bed_type": bed.bed_type, "isolation_capable": bed.isolation_capable, "status": status or "Unknown",
            "readiness": readiness, "block_type": block, "blocked_reason": reason or None,
            "cleaning_status": clean.cleaning_status if needs_cleaning else "Not required",
            "cleaning_type": clean.isolation_status if needs_cleaning else None,
            "maintenance_status": "Under maintenance" if block == "Maintenance" else "No open fault",
            "last_updated": since.isoformat() if since else None, "hours_in_status": hours_between(since, clock) if since else None,
            "vacated_hours": hours_between(clean.cleaning_requested, clock) if needs_cleaning else None,
            "estimated_ready_time": clean.estimated_ready_time.isoformat() if needs_cleaning and clean.estimated_ready_time else None,
        })
    return beds


def summarise(beds: list[dict]) -> dict:
    """Bed counts using the Bed Management Policy definitions."""
    c = Counter(b["readiness"] for b in beds)
    blocks = Counter(b["block_type"] for b in beds if b["block_type"])
    operational = len(beds) - blocks["Maintenance"]
    return {"total_beds": len(beds), "operational_beds": operational, "occupied": c["Occupied"], "vacant": len(beds) - c["Occupied"],
            "ready": c["Ready"], "blocked": c["Blocked"], "blocked_by_reason": {BLOCK_LABELS[k]: v for k, v in blocks.items()},
            "occupancy_pct": pct(c["Occupied"], operational)}


class BedLookupArgs(ScopeArgs):
    bed_type: str | None = Field(None, description="ICU, General, Surgical, Telemetry, Isolation or ED Bay")
    status: Literal["Available", "Occupied", "Cleaning", "Maintenance", "Isolation Hold", "Reserved"] | None = Field(None, description="Current status")
    limit: int = Field(50, ge=1, le=500, description="Maximum beds to list")


@business_tool("bed_lookup_tool", "List beds and their current status, filtered by hospital, unit, bed type and status.", BedLookupArgs)
def bed_lookup_tool(session, clock, a: BedLookupArgs) -> ToolOutput:
    beds = [b for b in bed_snapshot(session, clock, a.hospital_id, a.unit_id)
            if (not a.bed_type or b["bed_type"].lower() == a.bed_type.lower()) and (not a.status or b["status"] == a.status)]
    counts = dict(Counter(b["status"] for b in beds))
    out = ToolOutput({"matching_beds": len(beds), "by_status": counts, "beds": beds[: a.limit]})
    out.add("BED-status", f"{plural(len(beds), 'bed')} checked: " + ", ".join(f"{v} {k.lower()}" for k, v in sorted(counts.items(), key=lambda x: -x[1])),
            counts, "beds, bed_status_logs")
    if not beds:
        out.warnings.append("No beds match these filters.")
    return out


@business_tool("occupancy_analysis_tool", "Calculate operational, occupied, vacant, ready and blocked beds and occupancy by unit.", ScopeArgs)
def occupancy_analysis_tool(session, clock, a: ScopeArgs) -> ToolOutput:
    rules, ref = get_rules(session, "POL-BED")
    beds = bed_snapshot(session, clock, a.hospital_id, a.unit_id)
    units = []
    for uid, u in scoped_units(session, a.hospital_id, a.unit_id).items():
        s = summarise([b for b in beds if b["unit_id"] == uid])
        rate = s["occupancy_pct"]
        s["level"] = "Critical" if rate >= rules["critical_occupancy_pct"] else "High" if rate >= rules["high_occupancy_pct"] else \
            "Above target" if rate > rules["target_occupancy_pct"] else "Normal"
        units.append({"unit_id": uid, "unit_name": u.unit_name, "hospital_id": u.hospital_id, "ward_type": u.ward_type, **s})
    units.sort(key=lambda x: -x["occupancy_pct"])
    inpatient = summarise([b for b in beds if b["ward_type"] != "Emergency"])
    out = ToolOutput({"overall": summarise(beds), "inpatient": inpatient, "units": units,
                      "thresholds": {k: rules[k] for k in ("target_occupancy_pct", "high_occupancy_pct", "critical_occupancy_pct")}, "policy": ref})
    scope = inpatient if inpatient["total_beds"] else out.data["overall"]
    name = "Inpatient" if not a.unit_id else units[0]["unit_name"] + f" ({units[0]['hospital_id']})"
    out.add("OCC-total", f"{name} occupancy is {scope['occupancy_pct']}%: {scope['occupied']} of {scope['operational_beds']} operational beds are occupied",
            scope["occupancy_pct"], "beds, bed_status_logs")
    for u in [u for u in units if u["level"] in ("Critical", "High") and not a.unit_id][:6]:
        out.add(f"OCC-{u['unit_id']}", f"{u['unit_name']} ({u['hospital_id']}) is at {u['occupancy_pct']}% ({u['level'].lower()}): "
                f"{u['occupied']} of {u['operational_beds']} operational beds", u["occupancy_pct"], "beds, bed_status_logs")
    return out


@business_tool("bed_readiness_tool", "Find beds that are vacant but not ready for a new patient, with the reason and time waiting.", ScopeArgs)
def bed_readiness_tool(session, clock, a: ScopeArgs) -> ToolOutput:
    rules, ref = get_rules(session, "POL-CLEAN")
    beds = [b for b in bed_snapshot(session, clock, a.hospital_id, a.unit_id) if b["ward_type"] != "Emergency" or a.unit_id]
    s, blocked = summarise(beds), [b for b in beds if b["readiness"] == "Blocked"]
    for b in blocked:
        limit = rules["terminal_turnaround_minutes"] if b["cleaning_type"] == "Terminal clean" else rules["standard_turnaround_minutes"]
        b["turnaround_target_hours"] = limit / 60
        b["past_target"] = b["block_type"] == "Cleaning" and (b["vacated_hours"] or 0) * 60 > limit
    late = [b for b in blocked if b["past_target"]]
    ready = [b for b in beds if b["readiness"] == "Ready"]
    out = ToolOutput({"summary": s, "blocked_beds": sorted(blocked, key=lambda b: (b["block_type"], -(b["hours_in_status"] or 0))),
                      "ready_beds": [{k: b[k] for k in ("bed_id", "unit_id", "unit_name", "bed_type")} for b in ready],
                      "ready_by_unit": dict(Counter(b["unit_id"] for b in ready)), "cleaning_past_target": [b["bed_id"] for b in late], "policy": ref})
    reasons = ", ".join(f"{v} {k.lower()}" for k, v in s["blocked_by_reason"].items())
    out.add("RDY-gap", f"{plural(s['vacant'], 'inpatient bed is', 'inpatient beds are') if not a.unit_id else plural(s['vacant'], 'bed is', 'beds are')} "
            f"physically vacant but only {s['ready']} {'is' if s['ready'] == 1 else 'are'} ready for admission",
            {"vacant": s["vacant"], "ready": s["ready"]}, "bed_status_logs, isolation_cleaning")
    if blocked:
        out.add("RDY-reasons", f"{plural(s['blocked'], 'vacant bed is', 'vacant beds are')} blocked: {reasons}", s["blocked_by_reason"], "bed_status_logs, isolation_cleaning")
    if late:
        out.add("RDY-late", f"{plural(len(late), 'bed is', 'beds are')} past the cleaning turnaround target; the longest wait is {max(b['vacated_hours'] for b in late)} hours",
                [b["bed_id"] for b in late], "isolation_cleaning")
    if ready:
        where = Counter(f"{b['unit_name']} ({b['hospital_id']})" for b in ready)
        out.add("RDY-where", "Ready beds are in: " + ", ".join(f"{k} {v}" for k, v in where.items()), dict(where), "bed_status_logs")
    conflicts = [b["bed_id"] for b in blocked if b["block_type"] == "Record conflict"]
    if conflicts:
        out.warnings.append(f"Records disagree for {', '.join(conflicts)}: marked Available while cleaning is still open. Treated as not ready until a bed manager checks.")
    return out


@business_tool("equipment_status_tool", "Check equipment that is unavailable or overdue for maintenance.", ScopeArgs)
def equipment_status_tool(session, clock, a: ScopeArgs) -> ToolOutput:
    units = scoped_units(session, a.hospital_id, a.unit_id)
    items = session.scalars(select(Equipment).where(Equipment.unit_id.in_(units))).all()
    down = [e for e in items if e.equipment_status != "Functional"]
    out = ToolOutput({"total": len(items), "unavailable": [{"equipment_id": e.equipment_id, "name": e.equipment_name, "unit": unit_label(units[e.unit_id]),
                                                            "status": e.equipment_status} for e in down],
                      "overdue_maintenance": sum(1 for e in items if e.maintenance_due_date and e.maintenance_due_date < clock.date())})
    out.add("EQP-down", f"{len(down)} of {plural(len(items), 'equipment item')} are out of service", len(down), "equipment")
    return out
