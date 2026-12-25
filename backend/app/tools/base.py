"""Shared plumbing for the business tools.

Each tool is a normal Python function that receives a database session, the data clock
and validated arguments. The @business_tool decorator adds input validation, error
handling and a common result format, and registers it as a LangChain tool.
"""
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Hospital, Unit
from app.services.database import DataNotLoaded, get_clock, session_scope
from app.services.policy_service import PolicyRuleUnavailable

log = logging.getLogger(__name__)


class ToolInputError(Exception):
    """The request is well formed but refers to something that does not exist."""


class ScopeArgs(BaseModel):
    """Common filters. Leave both empty to cover every hospital."""
    model_config = ConfigDict(extra="forbid")
    hospital_id: str | None = Field(None, description="Hospital id such as H01. Empty means all hospitals.")
    unit_id: str | None = Field(None, description="Unit id such as H01-ICU. Empty means all units.")


@dataclass
class ToolOutput:
    data: dict[str, Any]
    evidence: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def add(self, key: str, statement: str, value: Any, source: str) -> None:
        """Record one checkable fact. `source` names the database tables it came from."""
        self.evidence.append({"id": key, "statement": statement, "value": value, "source": source})


TOOLS: dict[str, StructuredTool] = {}


def business_tool(name: str, description: str, args: type[BaseModel]):
    def register(fn: Callable[[Session, datetime, BaseModel], ToolOutput]):
        def run(**kwargs) -> dict:
            started = time.perf_counter()
            result = {"tool": name, "ok": False, "params": {k: v for k, v in kwargs.items() if v is not None}, "as_of": None,
                      "data": {}, "evidence": [], "warnings": [], "error": None}
            try:
                params = args(**kwargs)
                with session_scope() as session:
                    clock = get_clock(session)
                    check_scope(session, getattr(params, "hospital_id", None), getattr(params, "unit_id", None))
                    out = fn(session, clock, params)
                result.update(ok=True, as_of=clock.isoformat(), data=out.data, warnings=out.warnings,
                              evidence=[{**e, "tool": name} for e in out.evidence])
            except ValidationError as exc:
                result["error"] = "Invalid input: " + "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
            except (ToolInputError, DataNotLoaded, PolicyRuleUnavailable) as exc:
                result["error"] = str(exc)
            except Exception as exc:
                log.exception("Tool %s failed", name)
                result["error"] = f"{name} failed: {type(exc).__name__}"
            result["duration_ms"] = round((time.perf_counter() - started) * 1000)
            return result

        run.__name__, run.__doc__ = name, description
        # Bad input is reported by run() itself, in the standard result format.
        TOOLS[name] = StructuredTool.from_function(func=run, name=name, description=description, args_schema=args)
        run.compute = fn
        return run
    return register


def check_scope(session: Session, hospital_id: str | None, unit_id: str | None) -> None:
    if hospital_id and not session.get(Hospital, hospital_id):
        raise ToolInputError(f"Unknown hospital '{hospital_id}'.")
    if unit_id:
        unit = session.get(Unit, unit_id)
        if not unit:
            raise ToolInputError(f"Unknown unit '{unit_id}'.")
        if hospital_id and unit.hospital_id != hospital_id:
            raise ToolInputError(f"Unit {unit_id} does not belong to hospital {hospital_id}.")


def scoped_units(session: Session, hospital_id: str | None = None, unit_id: str | None = None) -> dict[str, Unit]:
    q = select(Unit).order_by(Unit.unit_id)
    if hospital_id:
        q = q.where(Unit.hospital_id == hospital_id)
    if unit_id:
        q = q.where(Unit.unit_id == unit_id)
    return {u.unit_id: u for u in session.scalars(q)}


def unit_label(u: Unit) -> str:
    return f"{u.unit_name} ({u.hospital_id})"


def hours_between(a: datetime, b: datetime) -> float:
    return round((b - a).total_seconds() / 3600, 1)


def plural(n: int, word: str, many: str | None = None) -> str:
    return f"{n} {word if n == 1 else many or word + 's'}"


def pct(part: float, whole: float) -> float:
    return round(100 * part / whole, 1) if whole else 0.0
