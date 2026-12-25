"""Policy register, search and version comparison."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Investigation, Policy
from app.rag.retriever import search_policies
from app.schemas.request import PolicyConfirmRequest, PolicySearchRequest, PolicyUndoRequest
from app.services.database import get_clock, get_db
from app.services.investigation_service import DecisionError
from app.services.policy_decision_service import confirm_version, undo_confirmation
from app.services.policy_service import compare_versions, confirmations, list_conflicts, policy_ref, resolve_authority

router = APIRouter(prefix="/api/policies", tags=["Policies"])


@router.get("")
def policies(db: Session = Depends(get_db)):
    today = get_clock(db).date()
    rows = db.scalars(select(Policy).order_by(Policy.policy_name, Policy.effective_date.desc())).all()
    return {"policies": [policy_ref(p, today) for p in rows], "conflicts": list_conflicts(db)}


@router.post("/search")
def search(body: PolicySearchRequest, db: Session = Depends(get_db)):
    return search_policies(db, body.query, body.k)


@router.get("/{policy_id}")
def policy(policy_id: str, db: Session = Depends(get_db)):
    """All versions of one policy, which one has authority, and the investigations that used it."""
    today = get_clock(db).date()
    versions = db.scalars(select(Policy).where(Policy.policy_id == policy_id).order_by(Policy.effective_date.desc())).all()
    if not versions:
        raise HTTPException(404, f"Policy {policy_id} was not found.")
    used = [{"investigation_id": i.investigation_id, "question": i.question, "created_at": i.created_at.isoformat()} for i in db.scalars(select(Investigation).order_by(Investigation.created_at.desc()))
            if any(p["policy_id"] == policy_id for p in (i.result or {}).get("policy_references", []))]
    return {"policy_id": policy_id, "authority": resolve_authority(db, policy_id), "confirmation": confirmations(db).get(policy_id), "versions": [policy_ref(v, today) | {"content": v.content, "parameters": v.parameters} for v in versions], "used_by": used[:10]}


@router.get("/{policy_id}/compare")
def compare(policy_id: str, old: str, new: str, db: Session = Depends(get_db)):
    a, b = (db.get(Policy, f"{policy_id}-v{v}") for v in (old, new))
    if not a or not b:
        raise HTTPException(404, "One of these versions was not found.")
    return {"old": old, "new": new, "lines": compare_versions(a, b)}


@router.post("/{policy_id}/confirm")
def confirm(policy_id: str, body: PolicyConfirmRequest):
    """A manager confirms which approved version applies. The others become Superseded."""
    try:
        return confirm_version(policy_id, body.version, body.actor, body.actor_role, body.note)
    except DecisionError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


@router.post("/{policy_id}/undo")
def undo(policy_id: str, body: PolicyUndoRequest):
    try:
        return undo_confirmation(policy_id, body.actor, body.actor_role)
    except DecisionError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
