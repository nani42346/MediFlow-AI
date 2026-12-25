"""Database engine, sessions and small shared helpers."""
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.models import AppState, AuditLog, Base

engine = create_engine(get_settings().resolved_database_url, connect_args={"check_same_thread": False, "timeout": 30})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


@event.listens_for(engine, "connect")
def _sqlite_pragmas(connection, _record):
    cur = connection.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA journal_mode=WAL")      # lets agents write logs in parallel while pages read
    cur.execute("PRAGMA synchronous=NORMAL")
    cur.close()


def init_db() -> None:
    if engine.url.database:
        Path(engine.url.database).parent.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(engine)


@contextmanager
def session_scope():
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db():
    """FastAPI dependency."""
    with session_scope() as session:
        yield session


class DataNotLoaded(Exception):
    """Raised when the operational tables are empty."""

    def __init__(self):
        super().__init__("The hospital database is empty. Run: python scripts/load_data.py")


def get_clock(session: Session) -> datetime:
    """The 'now' of the synthetic data. Every tool uses this instead of the computer clock."""
    state = session.get(AppState, "clock")
    if not state:
        raise DataNotLoaded()
    return datetime.fromisoformat(state.value["now"])


def set_state(session: Session, key: str, value: dict) -> None:
    session.merge(AppState(key=key, value=value))


def audit(session: Session, actor: str, action: str, entity_type: str, entity_id: str, detail: str = "") -> None:
    session.add(AuditLog(actor=actor, action=action, entity_type=entity_type, entity_id=entity_id, detail=detail, created_at=datetime.now()))
