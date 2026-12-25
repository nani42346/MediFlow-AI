"""Shared state that moves through the LangGraph workflow."""
from operator import add
from typing import Annotated, Any, TypedDict


class InvestigationState(TypedDict, total=False):
    investigation_id: str
    user_question: str
    reviewer_note: str                      # comment from a requested revision
    hospital_id: str | None                 # chosen in the page header
    intent: str                             # main category
    intents: list[str]                      # main category plus any others
    scope: dict[str, Any]                   # units, shift, admission increase
    investigation_plan: list[str]
    selected_agents: list[str]
    engine: str                             # "gemini:<model>" or "deterministic"
    llm_available: bool
    # Agents run in parallel, so these lists are appended to rather than replaced.
    tool_results: Annotated[list[dict], add]
    findings: Annotated[list[dict], add]
    draft_recommendations: Annotated[list[dict], add]
    warnings: Annotated[list[str], add]
    execution_trace: Annotated[list[dict], add]
    evidence: list[dict]
    policy_results: list[dict]
    validation_results: dict[str, Any]
    recommendations: list[dict]
    approval_status: str
    decision: dict[str, Any] | None
    simulated_result: str | None
    final_response: dict[str, Any]
