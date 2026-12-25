"""Tests run on a temporary copy of the data, so they never touch your real database."""
import os
import shutil
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="hcp_tests_"))
os.environ.update(DATABASE_URL=f"sqlite:///{(_TMP / 'test.db').as_posix()}", CHECKPOINT_DB=str(_TMP / "checkpoints.db"), CHROMA_DIR=str(_TMP / "chroma"),
                  REPORTS_DIR=str(_TMP / "reports"), PROCESSED_DATA_DIR=str(_TMP / "processed"), GEMINI_API_KEY="", LANGSMITH_TRACING="false", LOG_LEVEL="WARNING")


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def fresh_data(client):
    """Undo simulated changes made by the previous test."""
    from app.services import simulation_service
    from app.services.database import session_scope
    from app.models import AppState
    yield
    with session_scope() as s:
        changed = s.get(AppState, "sim_ids") is not None or simulation_service.status(s)["active"]
        if changed:
            s.delete(s.get(AppState, "sim_ids")) if s.get(AppState, "sim_ids") else None
    if changed:
        simulation_service.reset("test")


@pytest.fixture
def db(client):
    from app.services.database import session_scope
    with session_scope() as s:
        yield s


@pytest.fixture
def ask(client):
    """Run one investigation to the end and return its stored detail."""
    from app.services.investigation_service import create_investigation, run_investigation

    def run(question, hospital_id=None):
        inv = create_investigation(question, "Tester", hospital_id)
        run_investigation(inv)
        return client.get(f"/api/investigations/{inv}").json()
    return run


REVIEWER = {"reviewer": "Tester", "reviewer_role": "Operations Manager"}


@pytest.fixture
def decide(client):
    def run(rec_id, action, comments="", **extra):
        return client.post(f"/api/approvals/{rec_id}/{action}", json={**REVIEWER, "comments": comments, **extra})
    return run


def pytest_unconfigure(config):
    shutil.rmtree(_TMP, ignore_errors=True)      # Windows may keep the vector store open until exit
