"""Reports built from stored investigations, recommendations and audit records."""
import csv
import io
from datetime import date, datetime, time

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.models import AuditLog, Investigation, Recommendation
from app.workflow.routing import AGENT_LABELS, INTENT_LABELS


def find_investigations(session: Session, date_from: date | None = None, date_to: date | None = None, intent=None, agent=None, status=None, department=None) -> list[Investigation]:
    q = select(Investigation).options(selectinload(Investigation.recommendations).selectinload(Recommendation.approvals)).order_by(Investigation.created_at.desc())
    if date_from:
        q = q.where(Investigation.created_at >= datetime.combine(date_from, time.min))
    if date_to:
        q = q.where(Investigation.created_at <= datetime.combine(date_to, time.max))
    if intent:
        q = q.where(Investigation.intent == intent)
    if status:
        q = q.where(Investigation.status == status)
    rows = session.scalars(q).all()
    if agent:
        rows = [i for i in rows if agent in (i.selected_agents or [])]
    if department:
        rows = [i for i in rows if any(r.department == department for r in i.recommendations)]
    return rows


def recommendation_row(r: Recommendation) -> dict:
    last = max(r.approvals, key=lambda a: a.id, default=None)
    return {"recommendation_id": r.recommendation_id, "investigation_id": r.investigation_id, "title": r.title, "detail": r.detail, "priority": r.priority, "department": r.department, "agent": r.agent, "status": r.status,
            "reviewer": last.reviewer if last else None, "comments": last.comments if last else None, "decided_at": last.created_at.isoformat() if last else None, "simulated_result": r.simulated_result,
            "created_at": r.created_at.isoformat(), "evidence_ids": r.evidence_ids, "policy_refs": r.policy_refs}


def investigation_row(i: Investigation) -> dict:
    return {"investigation_id": i.investigation_id, "question": i.question, "intent": i.intent, "intent_label": INTENT_LABELS.get(i.intent, "Not classified"), "status": i.status, "agents": i.selected_agents or [], "engine": i.engine,
            "requested_by": i.requested_by, "created_at": i.created_at.isoformat(), "completed_at": i.completed_at.isoformat() if i.completed_at else None, "data_as_of": i.data_as_of.isoformat() if i.data_as_of else None,
            "summary": (i.result or {}).get("summary"), "recommendation_count": len(i.recommendations), "parent_investigation_id": i.parent_investigation_id}


def audit_rows(session: Session, date_from=None, date_to=None, limit: int = 500) -> list[dict]:
    q = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    if date_from:
        q = q.where(AuditLog.created_at >= datetime.combine(date_from, time.min))
    if date_to:
        q = q.where(AuditLog.created_at <= datetime.combine(date_to, time.max))
    return [{"id": a.id, "actor": a.actor, "action": a.action, "entity_type": a.entity_type, "entity_id": a.entity_id, "detail": a.detail, "created_at": a.created_at.isoformat()} for a in session.scalars(q)]


def build_report(session: Session, **filters) -> dict:
    found = find_investigations(session, **filters)
    recs = [recommendation_row(r) for i in found for r in i.recommendations if not filters.get("department") or r.department == filters["department"]]
    departments = sorted({d for d in session.scalars(select(Recommendation.department).distinct()) if d})
    return {"investigations": [investigation_row(i) for i in found], "recommendations": recs, "audit": audit_rows(session, filters.get("date_from"), filters.get("date_to")),
            "counts": {s: sum(r["status"] == s for r in recs) for s in ("Pending", "Approved", "Rejected", "Revision Requested", "Blocked")},
            "filter_options": {"intents": INTENT_LABELS, "agents": {k: v for k, v in AGENT_LABELS.items() if k.endswith("_agent")}, "departments": departments,
                               "statuses": ["Awaiting Approval", "Needs Review", "Completed", "Failed", "Running"]}}


def _safe(value) -> str:
    """Flatten lists, and stop spreadsheets from running text as a formula."""
    text = "; ".join(map(str, value)) if isinstance(value, list) else "" if value is None else str(value)
    return "'" + text if text[:1] in "=+-@\t\r" and text else text


def to_csv(rows: list[dict], kind: str) -> tuple[str, str]:
    """Return (file name, CSV text). A copy is kept in the reports folder."""
    out = io.StringIO()
    if rows:
        w = csv.DictWriter(out, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows({k: _safe(v) for k, v in r.items()} for r in rows)
    name = f"{kind}_{datetime.now():%Y%m%d_%H%M%S}.csv"
    folder = get_settings().reports_dir
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(out.getvalue(), encoding="utf-8-sig", newline="")
    return name, out.getvalue()
