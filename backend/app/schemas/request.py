"""Request bodies."""
from pydantic import BaseModel, ConfigDict, Field, field_validator


class InvestigationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(max_length=500)
    hospital_id: str | None = None
    requested_by: str = Field("Operations Manager", min_length=1, max_length=80)

    @field_validator("question")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if len(value.strip()) < 3:
            raise ValueError("Type a question of at least 3 characters.")
        return value.strip()


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reviewer: str = Field(min_length=1, max_length=80)
    reviewer_role: str = Field(min_length=1, max_length=60)
    comments: str = Field("", max_length=1000)


class TaskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actor: str = Field(min_length=1, max_length=80)
    actor_role: str = Field(min_length=1, max_length=60)
    note: str = Field("", max_length=1000)


class PolicyUndoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actor: str = Field(min_length=1, max_length=80)
    actor_role: str = Field(min_length=1, max_length=60)


class PolicyConfirmRequest(PolicyUndoRequest):
    version: str = Field(min_length=1, max_length=10)
    note: str = Field("", max_length=1000)


class PolicySearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=3, max_length=500)
    k: int = Field(6, ge=1, le=12)


class SimulationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    hours: int = Field(1, ge=1, le=12)
    actor: str = Field("Operations Manager", max_length=80)
