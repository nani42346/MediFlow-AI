"""Health check and simulation controls."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Bed, Policy
from app.schemas.request import SimulationRequest
from app.schemas.response import HealthResponse
from app.services import simulation_service as sim
from app.services.database import get_db
from app.services.startup import index_state

router = APIRouter(prefix="/api", tags=["System"])


@router.get("/health", response_model=HealthResponse)
def health(db: Session = Depends(get_db)):
    s, beds = get_settings(), db.scalar(select(func.count()).select_from(Bed))
    state = sim.status(db)
    llm = {"configured": s.llm_configured, "model": s.gemini_model,
           "message": "Gemini key found" if s.llm_configured else "No Gemini API key. Dashboards work and investigations use built-in rules. Add GEMINI_API_KEY to .env and restart the backend."}
    tracing = {"enabled": s.tracing_enabled, "project": s.langsmith_project if s.tracing_enabled else None}
    return {"status": "ok" if beds and state["loaded"] else "degraded", "environment": s.app_env, "llm": llm, "tracing": tracing, "simulation": state, "policy_index": dict(index_state),
            "database": {"loaded": bool(beds), "beds": beds, "policy_versions": db.scalar(select(func.count()).select_from(Policy)), "message": None if beds else "The database is empty. Run: python scripts/load_data.py"}}


@router.get("/simulation")
def simulation_status(db: Session = Depends(get_db)):
    return sim.status(db)


@router.post("/simulation/advance")
def simulation_advance(body: SimulationRequest):
    try:
        return sim.advance(body.hours, body.actor)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/simulation/reset")
def simulation_reset(body: SimulationRequest):
    return sim.reset(body.actor)
