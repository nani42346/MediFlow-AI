"""Department inbox: what happens to an action after a manager approves it.

Every approved recommendation is a task for its department: New -> Accepted -> Done.
A task gets a database row only when the department first acts on it, so approvals made
before the inbox existed appear as New. Everything is simulated; nobody is contacted.
"""
import threading
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import DepartmentTask, Recommendation, ShiftRoster, Unit
from app.services.database import audit, get_clock, session_scope
from app.services.investigation_service import REVIEWER_ROLES, DecisionError
from app.tools.base import plural
from app.tools.staffing_tools import RosterBook

STATUSES = ("New", "Accepted", "Done")
_lock = threading.Lock()


def task_row(rec: Recommendation, task: DepartmentTask | None) -> dict:
    approval = max((a for a in rec.approvals if a.decision == "Approved"), key=lambda a: a.id, default=None)
    iso = lambda t: t.isoformat() if t else None
    return {"recommendation_id": rec.recommendation_id, "investigation_id": rec.investigation_id, "title": rec.title, "detail": rec.detail, "impact": rec.impact, "priority": rec.priority,
            "department": rec.department or "Unassigned", "action_type": rec.action_type, "simulated_result": rec.simulated_result,
            "approved_by": approval.reviewer if approval else None, "approved_at": iso(approval.created_at if approval else rec.created_at),
            "status": task.status if task else "New", "accepted_by": task.accepted_by if task else None, "accepted_at": iso(task.accepted_at) if task else None,
            "done_by": task.done_by if task else None, "done_at": iso(task.done_at) if task else None, "note": task.note if task else "", "result": task.result if task else None}


def inbox(session: Session) -> dict:
    """All tasks, newest approval first, and the number in each state for every department."""
    q = (select(Recommendation, DepartmentTask).outerjoin(DepartmentTask, DepartmentTask.recommendation_id == Recommendation.recommendation_id)
         .where(Recommendation.status == "Approved").options(selectinload(Recommendation.approvals)))
    tasks = sorted((task_row(r, t) for r, t in session.execute(q)), key=lambda t: t["approved_at"], reverse=True)
    names = sorted({t["department"] for t in tasks})
    return {"tasks": tasks, "departments": [{"department": n} | {s.lower(): sum(t["department"] == n and t["status"] == s for t in tasks) for s in STATUSES} for n in names]}


def confirm_cover(session: Session, payload: dict) -> str:
    """The ward confirms the nurses who were asked. Each one is checked again, because the roster may have changed."""
    clock, start, end = get_clock(session), datetime.fromisoformat(payload["shift_start"]), datetime.fromisoformat(payload["shift_end"])
    if start <= clock:
        return "No change to the roster: that shift has already started."
    unit, book = session.get(Unit, payload["unit_id"]), RosterBook(session, clock, start, end)
    asked = session.scalars(select(ShiftRoster).where(ShiftRoster.unit_id == unit.unit_id, ShiftRoster.start_time == start, ShiftRoster.roster_status == "Requested",
                                                      ShiftRoster.staff_id.in_(payload["staff_ids"]))).all()
    confirmed = 0
    for r in asked:
        if book.check_cover(r.staff_id, unit) is None:
            r.roster_status = "Scheduled"
            book.worked[r.staff_id].append(r)
            confirmed += 1
    text = f"Simulated: {plural(confirmed, 'nurse')} confirmed for the shift."
    if confirmed < len(payload["staff_ids"]):
        text += f" {plural(len(payload['staff_ids']) - confirmed, 'nurse')} could not be confirmed because the roster has changed."
    if payload.get("agency_nurses"):
        text += f" {plural(payload['agency_nurses'], 'agency nurse')} must be arranged outside this tool, so that part of the gap stays open."
    return text


def move_task(recommendation_id: str, status: str, actor: str, role: str, note: str = "") -> dict:
    """Accept a new task, or finish an accepted one."""
    if role not in REVIEWER_ROLES:
        raise DecisionError(403, f"The role '{role}' can view the inbox but cannot update tasks.")
    with _lock, session_scope() as s:
        rec = s.get(Recommendation, recommendation_id)
        if not rec:
            raise DecisionError(404, f"Recommendation {recommendation_id} was not found.")
        if rec.status != "Approved":
            raise DecisionError(409, "Only approved actions are sent to a department.")
        task = s.get(DepartmentTask, recommendation_id)
        now, current = datetime.now(), task.status if task else "New"
        if STATUSES.index(status) != STATUSES.index(current) + 1:
            raise DecisionError(409, "Accept the task before marking it as done." if (current, status) == ("New", "Done") else f"This task is already {current.lower()}.")
        if status == "Accepted":
            task = DepartmentTask(recommendation_id=recommendation_id, status=status, accepted_by=actor, accepted_at=now)
            s.add(task)
        else:
            task.status, task.done_by, task.done_at, task.note = status, actor, now, note.strip()
            if rec.action_type == "request_cover":
                task.result = confirm_cover(s, rec.action_payload)
        audit(s, actor, f"task_{status.lower()}", "recommendation", recommendation_id, f"{rec.department}: {task.note or rec.title}")
        if task.result:
            audit(s, "simulation", "simulated_action", "recommendation", recommendation_id, task.result)
        s.flush()
        return task_row(rec, task)
