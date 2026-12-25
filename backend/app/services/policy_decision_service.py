"""A manager settles a policy conflict by confirming which approved version applies.

The other versions in force become Superseded in the register. The policy files are not edited,
and the choice can be undone. Loading the policies again from the files also clears it.
"""
import threading
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AppState, Policy
from app.services.database import audit, session_scope, set_state
from app.services.investigation_service import REVIEWER_ROLES, DecisionError
from app.services.policy_service import CONFIRMATIONS, confirmations, resolve_authority

_lock = threading.Lock()


def _check(session: Session, policy_id: str, role: str) -> None:
    if role not in REVIEWER_ROLES:
        raise DecisionError(403, f"The role '{role}' can view policies but cannot confirm a version.")
    if not session.scalar(select(Policy.policy_id).where(Policy.policy_id == policy_id).limit(1)):
        raise DecisionError(404, f"Policy {policy_id} was not found.")


def confirm_version(policy_id: str, version: str, actor: str, role: str, note: str = "") -> dict:
    with _lock, session_scope() as s:
        _check(s, policy_id, role)
        auth = resolve_authority(s, policy_id)
        if auth["state"] != "conflict":
            raise DecisionError(409, "This policy has no version conflict to settle.")
        active = {v["version"]: v["policy_version_id"] for v in auth["active_versions"]}
        if version not in active:
            raise DecisionError(422, f"Version {version} is not approved and in date, so it cannot be confirmed.")
        replaced = [v for v in active if v != version]
        for v in replaced:
            s.get(Policy, active[v]).approval_status = "Superseded"
        record = {"version": version, "replaced": replaced, "confirmed_by": actor, "confirmed_at": datetime.now().isoformat(), "note": note.strip()}
        set_state(s, CONFIRMATIONS, confirmations(s) | {policy_id: record})
        audit(s, actor, "policy_version_confirmed", "policy", policy_id, f"Version {version} applies, {', '.join(replaced)} superseded" + (f": {record['note']}" if record["note"] else ""))
        s.flush()
        return {"authority": resolve_authority(s, policy_id), "confirmation": record}


def undo_confirmation(policy_id: str, actor: str, role: str) -> dict:
    with _lock, session_scope() as s:
        _check(s, policy_id, role)
        saved = dict(confirmations(s))
        record = saved.pop(policy_id, None)
        if not record:
            raise DecisionError(409, "No confirmed version to undo for this policy.")
        for v in s.scalars(select(Policy).where(Policy.policy_id == policy_id, Policy.version.in_(record["replaced"]))):
            v.approval_status = "Approved"
        s.get(AppState, CONFIRMATIONS).value = saved
        audit(s, actor, "policy_confirmation_undone", "policy", policy_id, f"Version {', '.join(record['replaced'])} is approved again")
        s.flush()
        return {"authority": resolve_authority(s, policy_id), "confirmation": None}
