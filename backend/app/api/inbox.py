"""Department inbox: approved actions waiting for, or finished by, each department."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.schemas.request import TaskRequest
from app.services.database import get_db
from app.services.inbox_service import inbox, move_task
from app.services.investigation_service import DecisionError

router = APIRouter(prefix="/api/inbox", tags=["Department inbox"])


@router.get("")
def list_inbox(db: Session = Depends(get_db)):
    return inbox(db)


def _move(recommendation_id: str, status: str, body: TaskRequest) -> dict:
    try:
        return move_task(recommendation_id, status, body.actor, body.actor_role, body.note)
    except DecisionError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


@router.post("/{recommendation_id}/accept")
def accept(recommendation_id: str, body: TaskRequest):
    return _move(recommendation_id, "Accepted", body)


@router.post("/{recommendation_id}/done")
def done(recommendation_id: str, body: TaskRequest):
    return _move(recommendation_id, "Done", body)
