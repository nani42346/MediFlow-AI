"""Work done once when the server starts."""
import logging
import threading

from sqlalchemy import func, select

from app.models import Bed, Policy
from app.services.data_service import load_operational_data
from app.services.database import init_db, session_scope
from app.services.policy_service import sync_policies

log = logging.getLogger(__name__)
index_state = {"status": "loading", "message": "Preparing the policy search index"}


def prepare_database() -> None:
    """Create tables, and load the CSV files if the database is empty and they exist."""
    init_db()
    with session_scope() as s:
        if not s.scalar(select(func.count()).select_from(Bed)):
            try:
                load_operational_data(s)
            except FileNotFoundError as exc:
                log.error("%s", exc)
        if not s.scalar(select(func.count()).select_from(Policy)):
            sync_policies(s)


def _warm_index() -> None:
    from app.rag.retriever import get_store

    try:
        get_store()
        index_state.update(status="ready", message="Semantic policy search is ready")
    except Exception as exc:
        log.exception("Policy index could not be opened")
        index_state.update(status="unavailable", message=f"Semantic search is unavailable ({type(exc).__name__}). Keyword search is used instead.")


def warm_index_in_background() -> None:
    """The embedding model takes several seconds to load, so it must not delay the dashboard."""
    threading.Thread(target=_warm_index, daemon=True).start()
