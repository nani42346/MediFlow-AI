"""Optional LangSmith tracing, tested with a stand-in server on this computer. Nothing is sent to the internet."""
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.config import get_settings, setup_tracing

KEY = "test-langsmith-key"


@pytest.fixture(scope="module")
def server():
    class Handler(BaseHTTPRequestHandler):
        def _reply(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.command != "GET":
                srv.received.append((self.headers.get("x-api-key"), body))
            self.send_response(srv.status if self.command != "GET" else 200)
            self.end_headers()
            self.wfile.write(b"{}")
        do_GET = do_POST = do_PATCH = _reply

        def log_message(self, *_):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    srv.received, srv.status = [], 202
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()


@pytest.fixture
def tracing(client, server, monkeypatch):
    names = [n for n in os.environ if n.startswith(("LANGSMITH_", "LANGCHAIN_"))]
    before = {n: os.environ[n] for n in names}
    os.environ["LANGSMITH_DISABLE_RUN_COMPRESSION"] = "true"
    server.received.clear()

    def use(enabled, key=KEY, status=202):
        server.status = status
        s = get_settings()
        for name, value in dict(langsmith_tracing=enabled, langsmith_api_key=key, langsmith_project="test-project", langsmith_endpoint=f"http://127.0.0.1:{server.server_port}").items():
            monkeypatch.setattr(s, name, value)
        setup_tracing()
    yield use
    monkeypatch.undo()
    for n in [n for n in os.environ if n.startswith(("LANGSMITH_", "LANGCHAIN_"))]:
        del os.environ[n]
    os.environ.update(before)
    setup_tracing()


def _flush():
    from langchain_core.tracers.langchain import wait_for_all_tracers
    wait_for_all_tracers()


@pytest.mark.parametrize("enabled,key", [(False, KEY), (True, ""), (True, "your_langsmith_api_key_here")])
def test_nothing_is_sent_unless_switched_on_with_a_key(client, ask, tracing, server, enabled, key):
    tracing(enabled, key)
    ask("Which surge management policy is currently approved?")
    _flush()
    assert server.received == [] and client.get("/api/health").json()["tracing"]["enabled"] is False


def test_agent_steps_are_traced_when_switched_on(client, ask, tracing, server):
    tracing(True)
    assert ask("Which surge management policy is currently approved?")["status"] == "Completed"
    _flush()
    sent = b"".join(body for _, body in server.received).decode("utf-8", "replace")
    assert {k for k, _ in server.received} == {KEY}
    for text in ("test-project", "supervisor_plan", "policy_agent", "validate_evidence", "Which surge management policy"):
        assert text in sent, text
    health = client.get("/api/health")
    assert health.json()["tracing"] == {"enabled": True, "project": "test-project"} and KEY not in health.text


def test_rejected_langsmith_key_does_not_break_investigations(ask, tracing, server):
    tracing(True, status=401)
    assert ask("Which surge management policy is currently approved?")["status"] == "Completed"
    _flush()
    assert server.received
