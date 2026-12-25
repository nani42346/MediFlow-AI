"""Investigation progress events. Stored in the database, so the live view and the history are the same."""
from datetime import datetime

from app.models import AgentExecutionLog
from app.services.database import session_scope


def emit(investigation_id: str, agent: str, event: str, status: str, message: str, payload: dict | None = None) -> dict:
    now = datetime.now()
    with session_scope() as s:
        s.add(AgentExecutionLog(investigation_id=investigation_id, agent=agent, event=event, status=status, message=message, payload=payload or {}, created_at=now))
    return {"agent": agent, "event": event, "status": status, "message": message, "at": now.isoformat()}
