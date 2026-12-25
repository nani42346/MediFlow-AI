"""REST endpoints, exports and simulation."""
import csv
import io
import time

import pytest

GETS = ["/api/health", "/api/hospitals", "/api/dashboard/overview", "/api/dashboard/occupancy", "/api/dashboard/patient-flow", "/api/dashboard/staffing", "/api/beds", "/api/beds/H01-ICU-B01", "/api/beds/readiness",
        "/api/beds/occupancy", "/api/patient-flow/ed", "/api/patient-flow/discharges", "/api/patient-flow/admissions", "/api/staff", "/api/staff/duty", "/api/staff/rosters", "/api/staff/shortages", "/api/staff/budget", "/api/policies",
        "/api/policies/POL-SURGE", "/api/policies/POL-SURGE/compare?old=1.0&new=2.0", "/api/investigations", "/api/approvals", "/api/approvals/roles", "/api/inbox", "/api/reports", "/api/simulation"]


@pytest.mark.parametrize("path", GETS)
def test_get_endpoints(client, path):
    assert client.get(path).status_code == 200


@pytest.mark.parametrize("path", ["/api/dashboard/overview", "/api/dashboard/occupancy", "/api/dashboard/patient-flow", "/api/dashboard/staffing", "/api/beds", "/api/staff/budget", "/api/patient-flow/ed", "/api/beds/readiness"])
@pytest.mark.parametrize("unit", ["H01-ED", "H02-ICU", "H01-ISO"])
def test_every_unit_can_be_selected(client, path, unit):
    assert client.get(path, params={"hospital_id": unit[:3], "unit_id": unit}).status_code == 200


@pytest.mark.parametrize("path", ["/api/beds/NOPE", "/api/policies/NOPE", "/api/investigations/NOPE", "/api/investigations/NOPE/events", "/api/dashboard/overview?hospital_id=X", "/api/beds?unit_id=X"])
def test_unknown_items_return_404(client, path):
    assert client.get(path).status_code == 404


def test_dashboard_agrees_with_the_tools(client):
    kpi = {k["key"]: k["value"] for k in client.get("/api/dashboard/overview").json()["kpis"]}
    occ = client.get("/api/beds/occupancy").json()["overall"]
    assert (kpi["occupied"], kpi["available"], kpi["occupancy"]) == (occ["occupied"], occ["ready"], occ["occupancy_pct"])
    assert kpi["staff_gap"] == client.get("/api/staff/shortages").json()["total_gap"]


def test_bed_filters_and_history(client):
    rows = client.get("/api/beds?status=Cleaning&hospital_id=H01").json()["beds"]
    assert rows and all(b["status"] == "Cleaning" and b["hospital_id"] == "H01" for b in rows)
    old = client.get("/api/beds?as_of=2026-12-20").json()
    assert old["historic"] and old["summary"]["occupied"] > 100
    assert client.get("/api/beds?as_of=2026-11-01").status_code == 422


@pytest.mark.parametrize("question", ["", "   ", "x" * 501])
def test_bad_questions_are_refused(client, question):
    assert client.post("/api/investigations", json={"question": question}).status_code == 422


def test_investigation_over_http_with_live_events(client):
    r = client.post("/api/investigations", json={"question": "Which beds are currently unavailable?"})
    assert r.status_code == 202
    inv = r.json()["investigation_id"]
    with client.stream("GET", f"/api/investigations/{inv}/events") as s:
        assert s.headers["content-type"].startswith("text/event-stream")
        body = "".join(s.iter_text())
    assert '"event": "tool_finished"' in body and '"event": "finished"' in body
    assert client.get(f"/api/investigations/{inv}").json()["status"] in ("Awaiting Approval", "Needs Review", "Completed")


def test_api_key_is_never_returned(client, monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "gemini_api_key", "SECRET-TEST-VALUE")
    for path in GETS:
        assert "SECRET-TEST-VALUE" not in client.get(path).text
    assert client.get("/api/health").json()["llm"]["configured"] is True


def test_report_filters_and_csv(client, ask):
    ask("=1+1 which beds are vacant?")
    d = client.get("/api/reports?intent=bed_capacity").json()
    assert d["investigations"] and all(i["intent"] == "bed_capacity" for i in d["investigations"])
    assert client.get("/api/reports?date_to=2020-01-01").json()["investigations"] == []
    for kind in ("investigations", "recommendations", "audit"):
        r = client.get(f"/api/reports/export?kind={kind}")
        rows = list(csv.DictReader(io.StringIO(r.text.lstrip("\ufeff"))))
        assert r.headers["content-type"].startswith("text/csv") and rows
    questions = [i["question"] for i in csv.DictReader(io.StringIO(client.get("/api/reports/export?kind=investigations").text.lstrip("\ufeff")))]
    assert "'=1+1 which beds are vacant?" in questions          # cannot run as a spreadsheet formula


def test_simulation_moves_and_resets(client):
    start = client.get("/api/beds").json()
    out = client.post("/api/simulation/advance", json={"hours": 12}).json()
    assert out["active"] and out["ticks"] == 12 and out["data_clock"] > out["dataset_as_of"]
    s = client.get("/api/beds").json()["summary"]
    assert s["occupied"] + s["ready"] + s["blocked"] == s["total_beds"] == 242
    assert client.get("/api/dashboard/overview").status_code == 200
    client.post("/api/simulation/reset", json={})
    assert client.get("/api/beds").json() == start


def test_simulation_stops_where_the_roster_ends(client):
    t = time.time()
    codes = [client.post("/api/simulation/advance", json={"hours": 12}).status_code for _ in range(6)]
    assert codes == [200] * 5 + [409], time.time() - t
    assert client.get("/api/staff/shortages").status_code == 200


def test_empty_database_gives_a_clear_message(client):
    from app.models import AppState
    from app.services.database import session_scope
    with session_scope() as s:
        saved = s.get(AppState, "clock").value
        s.delete(s.get(AppState, "clock"))
    try:
        r = client.get("/api/beds")
        assert r.status_code == 503 and "load_data.py" in r.json()["detail"]
        assert client.get("/api/health").json()["status"] == "degraded"
    finally:
        with session_scope() as s:
            s.add(AppState(key="clock", value=saved))


@pytest.mark.parametrize("scope", ["", "?hospital_id=H01", "?hospital_id=H02"])
def test_staff_duty_list_agrees_with_the_dashboard(client, scope):
    d, totals = client.get("/api/staff/duty" + scope).json(), client.get("/api/dashboard/staffing" + scope).json()["totals"]
    count = lambda status: sum(s["status"] == status for s in d["staff"])
    assert (len(d["staff"]), count("On duty"), count("Off duty")) == (totals["staff"], totals["on_duty"], totals["available"])
    assert count("Absent") == totals["absent"] and sum(h["total"] for h in d["hospitals"]) == totals["staff"]
    assert [s["now"] for s in d["shifts"]] == [True, False, False]
    assert all(s["duty"] for s in d["staff"] if s["status"] == "On duty")
