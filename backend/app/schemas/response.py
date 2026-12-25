"""Response models for the main resources."""
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class HealthResponse(BaseModel):
    status: str
    environment: str
    database: dict[str, Any]
    policy_index: dict[str, Any]
    llm: dict[str, Any]
    tracing: dict[str, Any]
    simulation: dict[str, Any]
    synthetic_data: bool = True


class InvestigationCreated(BaseModel):
    investigation_id: str
    status: str


class ApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    reviewer: str
    reviewer_role: str
    decision: str
    comments: str
    created_at: datetime


class RecommendationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    recommendation_id: str
    investigation_id: str
    title: str
    detail: str
    impact: str
    priority: str
    department: str
    agent: str
    action_type: str
    evidence_ids: list[str]
    policy_refs: list[str]
    validation: dict[str, Any]
    status: str
    simulated_result: str | None
    created_at: datetime
    approvals: list[ApprovalOut] = []


class InvestigationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    investigation_id: str
    parent_investigation_id: str | None
    question: str
    hospital_id: str | None
    requested_by: str
    intent: str | None
    selected_agents: list[str]
    status: str
    engine: str
    data_as_of: datetime | None
    created_at: datetime
    completed_at: datetime | None


class InvestigationDetail(InvestigationSummary):
    result: dict[str, Any]
    recommendations: list[RecommendationOut]
    events: list[dict[str, Any]]


class DecisionResponse(BaseModel):
    recommendation_id: str
    investigation_id: str
    status: str
    simulated_result: str | None
    follow_up_investigation_id: str | None
