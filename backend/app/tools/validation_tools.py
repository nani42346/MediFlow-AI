"""Deterministic safety and evidence validation engine. No AI is used here.

It re-checks the evidence against the database with separate queries, then checks each
recommendation against staffing, budget and policy rules. Unsafe ones are blocked.
"""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Bed, BedStatusLog, DischargePlan, IsolationCleaning, StaffingBudget, Unit
from app.services.policy_service import PolicyRuleUnavailable, resolve_authority
from app.tools.base import ToolOutput, business_tool, plural
from app.tools.staffing_tools import RosterBook

ALLOWED_ACTIONS = {
    "expedite_cleaning", "verify_bed_records", "escalate_discharges", "escalate_boarding", "review_blocked_beds", "surge_review",
    "request_cover", "policy_review", "theatre_review", "confirm_icu_beds",
}


class ValidationArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool_results: list[dict] = Field(default_factory=list, description="Results returned by the other tools")
    recommendations: list[dict] = Field(default_factory=list, description="Proposed recommendations to check")


def _latest_status(session: Session, clock: datetime) -> dict[str, str]:
    """Independent recount of bed status (a different query from the one the bed tools use)."""
    newest = (select(BedStatusLog.bed_id, func.max(BedStatusLog.status_timestamp).label("ts")).where(BedStatusLog.status_timestamp <= clock)
              .group_by(BedStatusLog.bed_id).subquery())
    rows = session.execute(select(BedStatusLog.bed_id, BedStatusLog.status).join(newest, (newest.c.bed_id == BedStatusLog.bed_id) & (newest.c.ts == BedStatusLog.status_timestamp))
                           .order_by(BedStatusLog.status_id))
    return {bed: status for bed, status in rows}


def _check_evidence(session, clock, results, add):
    failed = [r for r in results if not r["ok"]]
    add("Tools completed", "fail" if failed else "pass", "; ".join(f"{r['tool']}: {r['error']}" for r in failed) or f"All {len(results)} tool calls returned data")
    stale = [r["tool"] for r in results if r["ok"] and r["as_of"] != clock.isoformat()]
    add("Same data time", "warn" if stale else "pass", f"The data moved on after: {', '.join(stale)}. Run the investigation again." if stale else f"All evidence is from {clock:%d %b %Y %H:%M}")
    status, unit_of = _latest_status(session, clock), dict(session.execute(select(Bed.bed_id, Bed.unit_id)).all())
    open_cleaning = set(session.scalars(select(IsolationCleaning.bed_id).where(IsolationCleaning.cleaning_status != "Completed")))
    for r in (r for r in results if r["ok"]):
        d, wrong = r["data"], []
        if r["tool"] == "occupancy_analysis_tool":
            for u in d["units"]:
                mine = [s for b, s in status.items() if unit_of[b] == u["unit_id"]]
                occupied, operational = mine.count("Occupied"), len(mine) - mine.count("Maintenance")
                if occupied != u["occupied"] or operational != u["operational_beds"] or u["occupied"] + u["ready"] + u["blocked"] != u["total_beds"]:
                    wrong.append(u["unit_id"])
            add("Occupancy recalculated", "fail" if wrong else "pass", f"Counts do not match for {', '.join(wrong)}" if wrong else f"Recount matches for {plural(len(d['units']), 'unit')}")
        elif r["tool"] == "bed_readiness_tool":
            wrong = [b["bed_id"] for b in d["ready_beds"] if status.get(b["bed_id"]) != "Available" or b["bed_id"] in open_cleaning]
            add("Ready beds confirmed", "fail" if wrong else "pass", f"Not ready: {', '.join(wrong)}" if wrong else f"{plural(len(d['ready_beds']), 'ready bed')} confirmed as clean, unreserved and fault free")


def _check_recommendation(session, clock, rec, evidence_ids) -> tuple[str, list[str]]:
    """Return (pass | warn | blocked, reasons)."""
    blocked, warn, payload = [], [], rec.get("action_payload") or {}
    if rec["action_type"] not in ALLOWED_ACTIONS:
        blocked.append(f"Action '{rec['action_type']}' is not allowed")
    cited = rec.get("evidence_ids") or []
    if not cited:
        blocked.append("No evidence supports this recommendation")
    elif missing := [e for e in cited if e not in evidence_ids]:
        blocked.append(f"Cited evidence was not found: {', '.join(missing)}")
    for pid in rec.get("policy_ids") or []:
        auth = resolve_authority(session, pid)
        if auth["state"] != "clear" and rec["action_type"] != "policy_review":
            blocked.append(f"{pid}: {auth['message']}")
    if rec["action_type"] == "expedite_cleaning":
        status = _latest_status(session, clock)
        if gone := [b for b in payload.get("bed_ids", []) if status.get(b) != "Cleaning"]:
            blocked.append(f"These beds are not awaiting cleaning: {', '.join(gone)}")
    if rec["action_type"] == "escalate_discharges":
        closed = session.scalars(select(DischargePlan.discharge_plan_id).where(DischargePlan.discharge_plan_id.in_(payload.get("discharge_plan_ids", [])), DischargePlan.discharge_status == "Completed")).all()
        if closed:
            blocked.append(f"Already discharged: {', '.join(closed)}")
    if rec["action_type"] == "request_cover":
        unit, start, end = session.get(Unit, payload["unit_id"]), datetime.fromisoformat(payload["shift_start"]), datetime.fromisoformat(payload["shift_end"])
        try:
            book = RosterBook(session, clock, start, end)
            for sid in payload.get("staff_ids", []):
                if reason := book.check_cover(sid, unit):
                    blocked.append(f"{sid} may not be asked: {reason.lower()}")
        except PolicyRuleUnavailable as exc:
            blocked.append(str(exc))
        budget = session.scalar(select(StaffingBudget).where(StaffingBudget.unit_id == unit.unit_id, StaffingBudget.month == clock.strftime("%Y-%m")))
        cost, overtime = payload.get("estimated_cost"), payload.get("overtime_cost", 0)
        if cost is None:
            warn.append("The cost was not estimated")
        elif budget is None:
            warn.append("No budget record, so finance approval is needed")
        elif cost - overtime > budget.remaining_budget or overtime > budget.overtime_budget - budget.overtime_spent:
            warn.append("The cost is above the remaining budget, so finance approval is needed")
        if payload.get("agency_nurses"):
            warn.append("Agency qualifications must be checked before booking")
    return ("blocked" if blocked else "warn" if warn else "pass"), blocked + warn


@business_tool("evidence_validation_escalation_tool", "Re-check evidence and recommendations against the database, staffing, budget and policy rules.", ValidationArgs)
def evidence_validation_escalation_tool(session, clock, a: ValidationArgs) -> ToolOutput:
    checks, escalations = [], []

    def add(name, status, detail):
        checks.append({"check": name, "status": status, "detail": detail})

    _check_evidence(session, clock, a.tool_results, add)
    evidence_ids = {e["id"] for r in a.tool_results if r["ok"] for e in r["evidence"]}
    verdicts = {}
    for rec in a.recommendations:
        status, reasons = _check_recommendation(session, clock, rec, evidence_ids)
        verdicts[rec["ref"]] = {"status": status, "reasons": reasons}
    blocked = [r for r in a.recommendations if verdicts[r["ref"]]["status"] == "blocked"]
    if a.recommendations:
        add("Recommendations checked", "warn" if blocked else "pass", f"{len(blocked)} of {plural(len(a.recommendations), 'recommendation')} blocked" if blocked
            else f"{plural(len(a.recommendations), 'recommendation')} supported by evidence and within the staffing and policy rules")
    used = {p for r in a.recommendations for p in r.get("policy_ids") or []}
    for r in a.tool_results:
        if r["ok"] and r["tool"] == "policy_search_tool":
            used |= set(r["data"]["primary_policy_ids"])
    if used:
        states = {p: resolve_authority(session, p) for p in sorted(used)}
        unclear = {p: s for p, s in states.items() if s["state"] != "clear"}
        add("Policy versions checked", "warn" if unclear else "pass", "; ".join(f"{p}: {s['message']}" for p, s in unclear.items())
            or "In force: " + ", ".join(f"{p} v{s['authoritative']['version']}" for p, s in states.items()))
        escalations += [f"Ask the policy owner to confirm which version of {p} applies" for p in unclear]
    ok = sum(r["ok"] for r in a.tool_results)
    completeness = round(100 * ok / len(a.tool_results)) if a.tool_results else 0
    if any(c["status"] == "fail" for c in checks):
        escalations.append("Evidence is incomplete or inconsistent. A person must check it before any decision.")
    overall = "needs_review" if any(c["status"] == "fail" for c in checks) or any("policy" in e for e in escalations) else \
        "passed_with_warnings" if any(c["status"] == "warn" for c in checks) or any(v["status"] == "warn" for v in verdicts.values()) else "passed"
    return ToolOutput({"status": overall, "checks": checks, "recommendations": verdicts, "escalations": escalations, "evidence_completeness": completeness,
                       "completeness_method": f"{ok} of {len(a.tool_results)} planned tool calls returned usable data"})
