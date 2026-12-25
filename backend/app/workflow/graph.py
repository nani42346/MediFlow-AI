"""LangGraph workflow: question -> plan -> agents (parallel) -> validation -> recommendation -> human approval.

    receive_question -> classify_intent -> supervisor_plan -> [selected agents] -> combine_findings
      -> validate_evidence -> generate_recommendation -> store_investigation -> human_approval (pauses here)
      -> simulate_action (approved only) -> record_decision -> human_approval (next one) or END
"""
import sqlite3
from datetime import datetime
from functools import lru_cache

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from sqlalchemy import select

from app.agents.bed_flow_agent import BedFlowAgent
from app.agents.policy_agent import PolicyAgent
from app.agents.staffing_agent import StaffingAgent
from app.agents.supervisor import describe_plan, make_plan, write_narrative
from app.config import get_settings
from app.models import ApprovalRecord, Investigation, Recommendation
from app.services.action_service import simulate
from app.services.database import audit, session_scope
from app.services.events import emit
from app.services.policy_service import resolve_authority
from app.tools import TOOLS
from app.workflow.routing import AGENT_LABELS, INTENT_LABELS, agents_for, route_decision, route_to_agents
from app.workflow.state import InvestigationState

AGENTS = [BedFlowAgent(), StaffingAgent(), PolicyAgent()]
OUT_OF_SCOPE = ("This tool answers questions about hospital operations: beds, patient flow, discharges, staffing, costs, theatre schedules and policies. "
                "It cannot give clinical advice or answer unrelated questions. Please ask the responsible clinician about diagnosis or treatment.")


# ------------------------------------------------------------------ investigation
def receive_question(state):
    return {"execution_trace": [emit(state["investigation_id"], "supervisor", "status", "running", "Question received")]}


def classify_intent(state):
    plan, engine, warning = make_plan(state["user_question"], state.get("reviewer_note", ""), state.get("hospital_id"))
    trace = [emit(state["investigation_id"], "supervisor", "intent", "running", INTENT_LABELS[plan.intents[0]], {"intents": plan.intents, "engine": engine})]
    if warning:
        trace.append(emit(state["investigation_id"], "supervisor", "warning", "running", warning))
    return {"intent": plan.intents[0], "intents": plan.intents, "engine": engine, "llm_available": engine != "deterministic", "investigation_plan": describe_plan(plan),
            "scope": {"unit_ids": plan.unit_ids, "shift": plan.shift, "admission_increase_pct": plan.admission_increase_pct, "horizon_hours": plan.horizon_hours}, "warnings": [warning] if warning else [], "execution_trace": trace}


def supervisor_plan(state):
    selected = agents_for(state["intents"])
    names = " and ".join(AGENT_LABELS[a] for a in selected) or "no specialist agents"
    return {"selected_agents": selected, "execution_trace": [emit(state["investigation_id"], "supervisor", "plan", "running", f"Selected {names}",
                                                                 {"plan": state["investigation_plan"], "selected_agents": selected, "scope": state["scope"]})]}


def combine_findings(state):
    evidence = [e for r in state["tool_results"] if r["ok"] for e in r["evidence"]]
    policies = [h for r in state["tool_results"] if r["ok"] and r["tool"] == "policy_search_tool" for h in r["data"]["results"]]
    trace = [emit(state["investigation_id"], "supervisor", "status", "running", f"Combined {len(state['findings'])} findings and {len(evidence)} pieces of evidence")]
    return {"evidence": evidence, "policy_results": policies, "execution_trace": trace}


def validate_evidence(state):
    inv = state["investigation_id"]
    trace = [emit(inv, "validation_engine", "status", "running", "Checking evidence, rules and recommendations")]
    drafts = state.get("draft_recommendations", [])
    r = TOOLS["evidence_validation_escalation_tool"].func(tool_results=state["tool_results"], recommendations=drafts)
    if r["ok"]:
        result = r["data"]
    else:       # if the checker itself fails, nothing may be approved
        result = {"status": "needs_review", "checks": [{"check": "Validation engine", "status": "fail", "detail": r["error"]}], "escalations": ["Validation could not run. A person must check the evidence."],
                  "recommendations": {d["ref"]: {"status": "blocked", "reasons": ["Validation could not run"]} for d in drafts}, "evidence_completeness": 0, "completeness_method": "Validation did not run"}
    counts = {s: sum(c["status"] == s for c in result["checks"]) for s in ("pass", "warn", "fail")}
    trace.append(emit(inv, "validation_engine", "validation", "needs_review" if result["status"] == "needs_review" else "completed",
                      f"{counts['pass']} checks passed, {counts['warn']} with warnings, {counts['fail']} failed", {"checks": result["checks"], "status": result["status"]}))
    return {"validation_results": result, "execution_trace": trace}


def generate_recommendation(state):
    inv = state["investigation_id"]
    if state["intent"] == "out_of_scope":
        response = {"summary": OUT_OF_SCOPE, "impact": "", "reasoning": [], "written_by": "rules", "findings": [], "evidence": [], "recommendations": [], "policy_references": [], "warnings": [],
                    "validation": {"status": "not_applicable", "checks": [], "escalations": []}, "evidence_completeness": None}
        return {"recommendations": [], "final_response": response, "approval_status": "Not required", "execution_trace": [emit(inv, "supervisor", "status", "completed", "Question is outside this tool's scope")]}
    rank, validation = {"High": 0, "Medium": 1, "Low": 2}, state["validation_results"]
    recs = [d | {"recommendation_id": f"REC-{inv.removeprefix('INV-')}-{i}", "validation": validation["recommendations"][d["ref"]]}
            for i, d in enumerate(sorted(state["draft_recommendations"], key=lambda d: rank[d["priority"]]), 1)]
    for r in recs:
        r["status"] = "Blocked" if r["validation"]["status"] == "blocked" else "Pending"
    warnings = list(dict.fromkeys(state["warnings"]))
    # The main intent's agent leads the answer.
    lead = agents_for([state["intent"]])
    findings = sorted(state["findings"], key=lambda f: lead.index(f["agent"]) if f["agent"] in lead else 9)
    narrative, notes = write_narrative(state["user_question"], findings, state["evidence"], recs, state["policy_results"], warnings, state["llm_available"])
    used = {p for r in recs for p in r["policy_ids"]} | {p for r in state["tool_results"] if r["ok"] and r["tool"] == "policy_search_tool" for p in r["data"]["primary_policy_ids"]}
    refs = []
    with session_scope() as s:
        for pid in sorted(used):
            a = resolve_authority(s, pid)
            refs += [v | {"conflict": a["state"] == "conflict"} for v in a["active_versions"]]
    response = narrative | {"findings": findings, "evidence": state["evidence"], "recommendations": recs, "policy_references": refs, "policy_passages": state["policy_results"], "warnings": list(dict.fromkeys(warnings + notes)),
                            "validation": validation, "evidence_completeness": validation["evidence_completeness"]}
    projections = [r["data"] for r in state["tool_results"] if r["ok"] and r["tool"] == "surge_projection_tool"]
    if projections and state["intent"] in ("forecast", "surge"):        # the table shown under the answer
        response["forecast"] = {"until": projections[0]["until"], "units": [{k: u[k] for k in ("unit_id", "unit", "demand", "supply", "shortfall")} for p in projections for u in p["units"]]}
    status = "needs_review" if validation["status"] == "needs_review" else "completed"
    pending = sum(r["status"] == "Pending" for r in recs)
    return {"recommendations": recs, "final_response": response, "approval_status": "Pending" if pending else "Not required",
            "execution_trace": [emit(inv, "supervisor", "status", status, f"Answer ready with {len(recs)} recommendation{'' if len(recs) == 1 else 's'}")]}


def store_investigation(state):
    now, response = datetime.now(), state["final_response"]
    with session_scope() as s:
        inv = s.get(Investigation, state["investigation_id"])
        pending = 0
        for r in state["recommendations"]:
            pending += r["status"] == "Pending"
            s.add(Recommendation(investigation_id=inv.investigation_id, policy_refs=r["policy_ids"], created_at=now,
                                 **{k: r[k] for k in ("recommendation_id", "title", "detail", "impact", "priority", "department", "agent", "action_type", "action_payload", "evidence_ids", "validation", "status")}))
        inv.intent, inv.selected_agents, inv.engine = state["intent"], state.get("selected_agents", []), state["engine"]
        inv.result = response | {"plan": state["investigation_plan"], "intents": state["intents"], "scope": state["scope"],
                                 "tool_calls": [{k: r[k] for k in ("tool", "params", "ok", "error", "duration_ms", "as_of")} for r in state.get("tool_results", [])]}
        inv.status = "Needs Review" if response["validation"]["status"] == "needs_review" else "Awaiting Approval" if pending else "Completed"
        inv.completed_at = now
        audit(s, inv.requested_by, "investigation_completed", "investigation", inv.investigation_id, f"{INTENT_LABELS[inv.intent]}: {len(state['recommendations'])} recommendations, status {inv.status}")
    emit(state["investigation_id"], "supervisor", "finished", "completed", "Investigation saved")
    return {}


# ------------------------------------------------------------------ approval
def _pending(investigation_id: str) -> list[str]:
    with session_scope() as s:
        return list(s.scalars(select(Recommendation.recommendation_id).where(Recommendation.investigation_id == investigation_id, Recommendation.status == "Pending")))


def route_pending(state) -> str:
    return "human_approval" if _pending(state["investigation_id"]) else END


def human_approval(state):
    """Pause until a reviewer decides on one recommendation. The API resumes the graph."""
    decision = interrupt({"waiting_for": "human approval", "pending": _pending(state["investigation_id"])})
    return {"decision": decision, "simulated_result": None}


def simulate_action(state):
    with session_scope() as s:
        return {"simulated_result": simulate(s, s.get(Recommendation, state["decision"]["recommendation_id"]))}


def record_decision(state):
    d, now = state["decision"], datetime.now()
    with session_scope() as s:
        rec = s.get(Recommendation, d["recommendation_id"])
        rec.status, rec.simulated_result = d["decision"], state.get("simulated_result")
        s.add(ApprovalRecord(recommendation_id=rec.recommendation_id, investigation_id=rec.investigation_id, reviewer=d["reviewer"], reviewer_role=d["reviewer_role"], decision=d["decision"], comments=d["comments"], created_at=now))
        audit(s, d["reviewer"], f"recommendation_{d['decision'].lower().replace(' ', '_')}", "recommendation", rec.recommendation_id, d["comments"] or rec.title)
        if rec.simulated_result:
            audit(s, "simulation", "simulated_action", "recommendation", rec.recommendation_id, rec.simulated_result)
        s.flush()
        left = s.scalar(select(Recommendation.recommendation_id).where(Recommendation.investigation_id == rec.investigation_id, Recommendation.status == "Pending").limit(1))
        inv = s.get(Investigation, rec.investigation_id)
        if not left and inv.status in ("Awaiting Approval", "Needs Review"):
            inv.status = "Completed"
    return {"approval_status": "Pending" if left else "Decided", "decision": None}


def build_graph(checkpointer=None):
    g = StateGraph(InvestigationState)
    steps = [receive_question, classify_intent, supervisor_plan, combine_findings, validate_evidence, generate_recommendation, store_investigation, human_approval, simulate_action, record_decision]
    for fn in steps:
        g.add_node(fn.__name__, fn)
    for agent in AGENTS:
        g.add_node(agent.name, agent.run)
        g.add_edge(agent.name, "combine_findings")
    g.add_edge(START, "receive_question")
    g.add_edge("receive_question", "classify_intent")
    g.add_edge("classify_intent", "supervisor_plan")
    g.add_conditional_edges("supervisor_plan", route_to_agents, [a.name for a in AGENTS] + ["generate_recommendation"])
    g.add_edge("combine_findings", "validate_evidence")
    g.add_edge("validate_evidence", "generate_recommendation")
    g.add_edge("generate_recommendation", "store_investigation")
    g.add_conditional_edges("store_investigation", route_pending, ["human_approval", END])
    g.add_conditional_edges("human_approval", route_decision, ["simulate_action", "record_decision"])
    g.add_edge("simulate_action", "record_decision")
    g.add_conditional_edges("record_decision", route_pending, ["human_approval", END])
    return g.compile(checkpointer=checkpointer)


@lru_cache
def get_graph():
    """The compiled graph. Checkpoints are on disk, so an approval still works after a restart."""
    path = get_settings().checkpoint_db
    path.parent.mkdir(parents=True, exist_ok=True)
    return build_graph(SqliteSaver(sqlite3.connect(path, check_same_thread=False)))
