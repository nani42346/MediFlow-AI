"""Start investigations and follow their progress."""
import asyncio
import json
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import AgentExecutionLog, Investigation, Recommendation
from app.schemas.request import InvestigationRequest
from app.schemas.response import InvestigationCreated, InvestigationDetail, InvestigationSummary
from app.services.database import get_db, session_scope
from app.services.investigation_service import start_investigation
from app.tools.base import check_scope

router = APIRouter(prefix="/api/investigations", tags=["Investigations"])
STREAM_LIMIT_SECONDS = 300


def _event(e: AgentExecutionLog) -> dict:
    return {"id": e.id, "agent": e.agent, "event": e.event, "status": e.status, "message": e.message, "payload": e.payload, "at": e.created_at.isoformat()}


@router.post("", status_code=202, response_model=InvestigationCreated)
def create(body: InvestigationRequest, db: Session = Depends(get_db)):
    check_scope(db, body.hospital_id, None)
    return {"investigation_id": start_investigation(body.question, body.requested_by, body.hospital_id), "status": "Running"}


@router.get("", response_model=list[InvestigationSummary])
def history(limit: int = Query(50, ge=1, le=500), status: str | None = None, db: Session = Depends(get_db)):
    q = select(Investigation).order_by(Investigation.created_at.desc()).limit(limit)
    return db.scalars(q.where(Investigation.status == status) if status else q).all()


@router.get("/{investigation_id}", response_model=InvestigationDetail)
def detail(investigation_id: str, db: Session = Depends(get_db)):
    inv = db.scalar(select(Investigation).where(Investigation.investigation_id == investigation_id).options(selectinload(Investigation.recommendations).selectinload(Recommendation.approvals), selectinload(Investigation.logs)))
    if not inv:
        raise HTTPException(404, f"Investigation {investigation_id} was not found.")
    out = {c.key: getattr(inv, c.key) for c in Investigation.__table__.columns}
    return out | {"recommendations": sorted(inv.recommendations, key=lambda r: r.recommendation_id), "events": [_event(e) for e in inv.logs]}


def _new_events(investigation_id: str, after: int) -> list[dict]:
    with session_scope() as s:
        return [_event(e) for e in s.scalars(select(AgentExecutionLog).where(AgentExecutionLog.investigation_id == investigation_id, AgentExecutionLog.id > after).order_by(AgentExecutionLog.id))]


@router.get("/{investigation_id}/events")
async def events(investigation_id: str, format: Literal["stream", "json"] = "stream", after: int = 0):
    """Progress as Server-Sent Events, or as a plain list with ?format=json."""
    def exists():
        with session_scope() as s:
            return s.get(Investigation, investigation_id) is not None

    if not await run_in_threadpool(exists):
        raise HTTPException(404, f"Investigation {investigation_id} was not found.")
    if format == "json":
        return await run_in_threadpool(_new_events, investigation_id, after)

    async def stream():
        last, deadline = after, time.monotonic() + STREAM_LIMIT_SECONDS
        while time.monotonic() < deadline:
            for e in await run_in_threadpool(_new_events, investigation_id, last):
                last = e["id"]
                yield f"id: {last}\ndata: {json.dumps(e)}\n\n"
                if e["event"] == "finished":
                    return
            await asyncio.sleep(0.25)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
