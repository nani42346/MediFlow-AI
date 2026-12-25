"""Starts investigations in the background and applies reviewer decisions."""
import logging
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from langgraph.types import Command
from sqlalchemy import select, update

from app.models import Investigation, Recommendation
from app.services.database import audit, get_clock, session_scope
from app.services.events import emit
from app.workflow.graph import get_graph, record_decision, simulate_action

log = logging.getLogger(__name__)
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="investigation")
_decision_lock = threading.Lock()

# Demonstration roles. The sign-in page has no password: the chosen role is sent with each decision and checked here.
REVIEWER_ROLES = {"Operations Manager", "Clinical Site Manager"}


class DecisionError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


def create_investigation(question: str, requested_by: str, hospital_id: str | None = None, parent_id: str | None = None, reviewer_note: str = "") -> str:
    now = datetime.now()
    inv_id = f"INV-{now:%y%m%d}-{uuid.uuid4().hex[:6].upper()}"
    with session_scope() as s:
        s.add(Investigation(investigation_id=inv_id, parent_investigation_id=parent_id, question=question, hospital_id=hospital_id, requested_by=requested_by, status="Running",
                            data_as_of=get_clock(s), created_at=now, result={"reviewer_note": reviewer_note} if reviewer_note else {}))
        audit(s, requested_by, "investigation_started", "investigation", inv_id, question)
    return inv_id


def run_investigation(inv_id: str) -> None:
    with session_scope() as s:
        inv = s.get(Investigation, inv_id)
        state = {"investigation_id": inv_id, "user_question": inv.question, "hospital_id": inv.hospital_id, "reviewer_note": inv.result.get("reviewer_note", ""),
                 "tool_results": [], "findings": [], "draft_recommendations": [], "warnings": [], "execution_trace": []}
    try:
        get_graph().invoke(state, _config(inv_id))
    except Exception as exc:
        log.exception("Investigation %s failed", inv_id)
        message = f"The investigation stopped because of an internal error ({type(exc).__name__}). No result was produced. See the backend log."
        with session_scope() as s:
            inv = s.get(Investigation, inv_id)
            inv.status, inv.completed_at, inv.result = "Failed", datetime.now(), {**inv.result, "error": message}
            audit(s, "system", "investigation_failed", "investigation", inv_id, type(exc).__name__)
        emit(inv_id, "supervisor", "finished", "failed", message)


def start_investigation(*args, **kwargs) -> str:
    inv_id = create_investigation(*args, **kwargs)
    _pool.submit(run_investigation, inv_id)
    return inv_id


def _config(inv_id: str) -> dict:
    return {"configurable": {"thread_id": inv_id}}


def decide(recommendation_id: str, decision: str, reviewer: str, role: str, comments: str) -> dict:
    """Record a reviewer decision by resuming the paused workflow. Raises DecisionError if it is not allowed."""
    if role not in REVIEWER_ROLES:
        raise DecisionError(403, f"The role '{role}' can view recommendations but cannot decide on them.")
    if decision != "Approved" and not comments.strip():
        raise DecisionError(422, "Add a comment to explain a rejection or a revision request.")
    with _decision_lock:        # two reviewers cannot decide on the same item
        with session_scope() as s:
            rec = s.get(Recommendation, recommendation_id)
            if not rec:
                raise DecisionError(404, f"Recommendation {recommendation_id} was not found.")
            if rec.status == "Blocked":
                raise DecisionError(409, "The safety checks blocked this recommendation, so it cannot be decided on.")
            if rec.status != "Pending":
                raise DecisionError(409, f"This recommendation was already decided: {rec.status}.")
            inv_id, inv = rec.investigation_id, s.get(Investigation, rec.investigation_id)
            question, hospital = inv.question, inv.hospital_id
        payload = {"recommendation_id": recommendation_id, "decision": decision, "reviewer": reviewer, "reviewer_role": role, "comments": comments.strip()}
        graph = get_graph()
        if "human_approval" in graph.get_state(_config(inv_id)).next:
            graph.invoke(Command(resume=payload), _config(inv_id))
        else:       # checkpoint file was deleted: run the same steps directly
            log.warning("No saved workflow for %s, applying the decision directly", inv_id)
            state = {"investigation_id": inv_id, "decision": payload}
            if decision == "Approved":
                state |= simulate_action(state)
            record_decision(state)
    follow_up = None
    if decision == "Revision Requested":
        follow_up = start_investigation(question, reviewer, hospital, parent_id=inv_id, reviewer_note=comments.strip())
    with session_scope() as s:
        rec = s.get(Recommendation, recommendation_id)
        return {"recommendation_id": recommendation_id, "investigation_id": inv_id, "status": rec.status, "simulated_result": rec.simulated_result, "follow_up_investigation_id": follow_up}


def close_interrupted() -> None:
    """Mark investigations that were running when the server stopped."""
    with session_scope() as s:
        ids = s.scalars(select(Investigation.investigation_id).where(Investigation.status == "Running")).all()
        if ids:
            s.execute(update(Investigation).where(Investigation.investigation_id.in_(ids)).values(status="Failed", completed_at=datetime.now(), result={"error": "The server stopped before this investigation finished. Please run it again."}))
