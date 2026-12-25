"""Policy register: reads the Markdown files and decides which version has authority.

This is plain Python, not AI. Search can find a similar-sounding document, but only
this module decides whether that document may be used as current policy.
"""
import difflib
from datetime import date
from pathlib import Path

import yaml
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import PROJECT_ROOT, get_settings
from app.models import AppState, Policy
from app.services.database import get_clock

META_FIELDS = ("policy_id", "policy_name", "version", "approval_status", "effective_date", "expiry_date", "department", "policy_owner")


CONFIRMATIONS = "policy_confirmations"      # app_state key: the version a manager confirmed for each policy


def confirmations(session: Session) -> dict:
    state = session.get(AppState, CONFIRMATIONS)
    return state.value if state else {}


def parse_policy_file(path: Path) -> tuple[dict, str]:
    """Split a policy file into its YAML header and Markdown body."""
    _, header, body = path.read_text(encoding="utf-8").split("---\n", 2)
    meta = yaml.safe_load(header)
    missing = [f for f in META_FIELDS if f not in meta]
    if missing:
        raise ValueError(f"{path.name} is missing: {', '.join(missing)}")
    for f in ("effective_date", "expiry_date"):
        meta[f] = date.fromisoformat(str(meta[f]))
    meta["version"] = str(meta["version"])
    return meta, body.strip()


def policy_files() -> list[Path]:
    return sorted(get_settings().policies_dir.rglob("*.md"))


def version_key(policy_id: str, version: str) -> str:
    return f"{policy_id}-v{version}"


def sync_policies(session: Session) -> int:
    session.execute(delete(Policy))
    session.execute(delete(AppState).where(AppState.key == CONFIRMATIONS))      # the files decide again
    files = policy_files()
    for path in files:
        meta, body = parse_policy_file(path)
        session.add(Policy(policy_version_id=version_key(meta["policy_id"], meta["version"]), content=body, parameters=meta.get("parameters") or {},
                           source_file=path.relative_to(PROJECT_ROOT).as_posix() if path.is_relative_to(PROJECT_ROOT) else path.name,
                           **{f: meta[f] for f in META_FIELDS}))
    session.flush()
    return len(files)


def effective_status(policy: Policy, today: date) -> str:
    """Approved only counts when the policy is also in date."""
    if policy.approval_status != "Approved":
        return policy.approval_status
    if policy.expiry_date < today:
        return "Expired"
    return "Not Yet Effective" if policy.effective_date > today else "Approved"


def policy_ref(p: Policy, today: date) -> dict:
    return {"policy_version_id": p.policy_version_id, "policy_id": p.policy_id, "policy_name": p.policy_name, "version": p.version,
            "approval_status": p.approval_status, "effective_status": effective_status(p, today), "effective_date": p.effective_date.isoformat(),
            "expiry_date": p.expiry_date.isoformat(), "department": p.department, "policy_owner": p.policy_owner, "source_file": p.source_file}


def resolve_authority(session: Session, policy_id: str) -> dict:
    """Find the one version in force. state: clear | conflict | none."""
    today = get_clock(session).date()
    versions = session.scalars(select(Policy).where(Policy.policy_id == policy_id).order_by(Policy.effective_date.desc())).all()
    active = [v for v in versions if effective_status(v, today) == "Approved"]
    state = "clear" if len(active) == 1 else "conflict" if active else "none"
    message = {
        "clear": f"Version {active[0].version} is the only approved version in date." if active else "",
        "conflict": f"Versions {' and '.join(v.version for v in active)} are both approved and in date. Human review is needed to confirm which one applies.",
        "none": "No approved version is in date. Human review is needed.",
    }[state]
    return {"policy_id": policy_id, "state": state, "message": message, "authoritative": policy_ref(active[0], today) if state == "clear" else None,
            "active_versions": [policy_ref(v, today) for v in active],
            "excluded_versions": [policy_ref(v, today) for v in versions if v not in active]}


class PolicyRuleUnavailable(Exception):
    pass


def get_rules(session: Session, policy_id: str) -> tuple[dict, dict]:
    """Return (parameters, reference) from the version in force. Tools use this for every threshold."""
    auth = resolve_authority(session, policy_id)
    if auth["state"] != "clear":
        raise PolicyRuleUnavailable(f"{policy_id}: {auth['message']}")
    ref = auth["authoritative"]
    return session.get(Policy, ref["policy_version_id"]).parameters, ref


def list_conflicts(session: Session) -> list[dict]:
    ids = session.scalars(select(Policy.policy_id).distinct().order_by(Policy.policy_id)).all()
    return [a for a in (resolve_authority(session, i) for i in ids) if a["state"] != "clear"]


def compare_versions(a: Policy, b: Policy) -> list[dict]:
    """Line-by-line difference between two versions."""
    clean = lambda p: [line for line in p.content.splitlines() if line.strip()]
    kinds = {"+ ": "added", "- ": "removed", "  ": "same"}
    return [{"type": kinds[d[:2]], "text": d[2:]} for d in difflib.ndiff(clean(a), clean(b)) if d[:2] in kinds]
