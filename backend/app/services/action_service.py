"""Simulated actions that follow an approval.

Nothing here touches a real hospital system. Some actions change the synthetic data so the
dashboard reacts; the rest only write a record. 'Reset simulation' undoes them all.
"""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AppState, BedStatusLog, DischargePlan, IsolationCleaning, Recommendation, ShiftRoster, Unit
from app.services.database import get_clock, set_state
from app.tools.base import plural
from app.tools.bed_tools import bed_snapshot
from app.tools.staffing_tools import RosterBook


def next_id(session: Session, prefix: str) -> str:
    """Ids for rows created after the dataset was loaded, for example SIM-BST-000012."""
    row = session.get(AppState, "sim_ids")
    n = (row.value["n"] if row else 0) + 1
    set_state(session, "sim_ids", {"n": n})
    session.flush()
    return f"SIM-{prefix}-{n:06d}"


def finish_cleaning(session: Session, bed_id: str, when: datetime, source: str) -> None:
    for c in session.scalars(select(IsolationCleaning).where(IsolationCleaning.bed_id == bed_id, IsolationCleaning.cleaning_status != "Completed")):
        c.cleaning_status, c.cleaning_completed, c.cleaning_start = "Completed", when, c.cleaning_start or when
    session.add(BedStatusLog(status_id=next_id(session, "BST"), bed_id=bed_id, status="Available", status_timestamp=when, source=source))


def simulate(session: Session, rec: Recommendation) -> str:
    """Apply one approved recommendation to the synthetic data. Returns a sentence describing what changed."""
    clock, p = get_clock(session), rec.action_payload
    if rec.action_type == "expedite_cleaning":
        waiting = {b["bed_id"] for b in bed_snapshot(session, clock) if b["block_type"] == "Cleaning"}
        done = [b for b in p["bed_ids"] if b in waiting]
        for bed in done:
            finish_cleaning(session, bed, clock, "simulated_action")
        skipped = len(p["bed_ids"]) - len(done)
        return f"Simulated: {plural(len(done), 'bed')} marked clean and ready." + (f" {plural(skipped, 'bed')} skipped because the status had already changed." if skipped else "")
    if rec.action_type == "escalate_discharges":
        plans = session.scalars(select(DischargePlan).where(DischargePlan.discharge_plan_id.in_(p["discharge_plan_ids"]), DischargePlan.discharge_status != "Completed")).all()
        for plan in plans:
            plan.escalated = True
        return f"Simulated: {plural(len(plans), 'discharge')} flagged as escalated. No patient was discharged."
    if rec.action_type == "request_cover":
        start, end = datetime.fromisoformat(p["shift_start"]), datetime.fromisoformat(p["shift_end"])
        if start <= clock:
            return "No change: that shift has already started."
        unit, book = session.get(Unit, p["unit_id"]), RosterBook(session, clock, start, end)
        asked = [s for s in p["staff_ids"] if book.check_cover(s, unit) is None]
        for sid in asked:
            session.add(ShiftRoster(roster_id=next_id(session, "RST"), staff_id=sid, unit_id=unit.unit_id, shift_date=start.date(), shift_type=p["shift"], start_time=start, end_time=end, roster_status="Requested", source="simulated_action"))
        text = f"Simulated: cover request recorded for {plural(len(asked), 'nurse')}"
        if p["agency_nurses"]:
            text += f" and {plural(p['agency_nurses'], 'agency nurse')}"
        return text + ". The gap stays open until people confirm; nobody was assigned."
    return f"Simulated: a notice was recorded for {rec.department}. No operational data changed."
