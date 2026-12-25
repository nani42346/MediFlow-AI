"""Agent workflow: routing, the three demonstration scenarios, approvals and failures."""
import pytest
from langgraph.types import Command  # noqa: F401  (confirms the resume API is present)

from app.agents import supervisor
from app.agents.llm import LLMUnavailable, explain_error, unsupported_numbers
from app.tools import TOOLS
from app.workflow import graph
from app.workflow.routing import BED, POLICY, STAFF

UNITS = [{"unit_id": "H01-ICU", "name": "Intensive Care Unit", "bed_type": "ICU"}, {"unit_id": "H01-ED", "name": "Emergency Department", "bed_type": "ED Bay"}]


@pytest.mark.parametrize("question,intent", [
    ("Why are emergency department patients waiting even though some beds appear vacant?", "ed_flow"), ("Which hospital units are currently experiencing the highest occupancy?", "bed_capacity"),
    ("Which beds are vacant but not ready for new admissions?", "bed_capacity"), ("What is causing patient discharge delays?", "discharge_delay"), ("Do we have enough qualified ICU nurses for the next shift?", "staffing"),
    ("Can we manage the expected patient surge with our current staffing?", "surge"), ("Which departments are experiencing staffing shortages?", "staffing"), ("What is the estimated cost of additional staffing?", "cost"),
    ("Which approved hospital policy applies to this situation?", "policy"), ("What operational recommendations can reduce patient waiting time?", "ed_flow"), ("What happens if the hospital experiences a sudden increase in emergency admissions?", "surge"),
    ("Which surge management policy is currently approved?", "policy"), ("Why are ED patients waiting?", "ed_flow"), ("Which beds are currently unavailable?", "bed_capacity"), ("Do we have enough ICU nurses?", "staffing"), ("Which surge policy is approved?", "policy"),
    ("Are there any theatre scheduling conflicts?", "scheduling"), ("What dose of insulin should this patient take?", "out_of_scope"), ("Tell me a joke", "out_of_scope"), ("What happens if emergency admissions rise by 30%?", "surge"),
    ("tommorrow wheather the beds will be avalaibe or not", "forecast"), ("Will ICU be full tomorrow?", "forecast"), ("Will emergency patients get a bed in the next 2 days?", "forecast"),
    ("Do we have enough nurses tomorrow?", "staffing"), ("Which operations are planned in theatre tomorrow?", "scheduling"), ("Can we manage a 30% increase in admissions tomorrow with our beds?", "surge"),
])
def test_rule_classifier(question, intent):
    assert supervisor.classify_with_rules(question, UNITS).intents[0] == intent


def test_scenario_1_emergency_overcrowding(ask):
    d = ask("Why are emergency department patients waiting even though some beds are vacant?")
    tools = [c["tool"] for c in d["result"]["tool_calls"]]
    assert d["selected_agents"] == [BED, POLICY] and d["status"] == "Awaiting Approval"
    assert {"bed_lookup_tool", "occupancy_analysis_tool", "bed_readiness_tool", "ed_boarding_analysis_tool", "discharge_delay_tool"} <= set(tools)
    assert "vacant" in d["result"]["summary"] and "ready" in d["result"]["summary"]
    assert d["result"]["evidence_completeness"] == 100 and d["recommendations"]


def test_beds_tomorrow_gives_a_forecast_and_only_useful_actions(ask):
    d = ask("Tomorrow will the beds be available or not?")
    r, units = d["result"], d["result"]["forecast"]["units"]
    short = sum(u["shortfall"] for u in units)
    assert d["intent"] == "forecast" and d["selected_agents"] == [BED, POLICY] and short > 0
    assert all(u["shortfall"] == max(0, u["demand"] - u["supply"]) for u in units)
    assert f"short by {short} beds in total" in r["summary"] and f"about {sum(u['supply'] for u in units)} beds" in r["summary"]
    assert [x["action_type"] for x in d["recommendations"]] == ["surge_review", "expedite_cleaning", "escalate_discharges", "review_blocked_beds"]
    assert all(x["status"] == "Pending" for x in d["recommendations"])          # a manager must approve each one


@pytest.mark.parametrize("text,hours", [("beds tomorrow", 24), ("beds the day after tomorrow", 48), ("beds in the next 5 days", 72), ("beds tonight", 12), ("beds next week", 72)])
def test_look_ahead_hours(text, hours):
    assert supervisor.look_ahead_hours(text) == hours


def test_gemini_cannot_turn_a_forecast_into_todays_count(fake_gemini, monkeypatch):
    monkeypatch.setattr(supervisor, "ask_structured", lambda schema, *_: schema(intents=["bed_capacity"], plan=["x"]))
    assert supervisor.make_plan("Will beds be available tomorrow?", "", None)[0].intents == ["forecast"]


def test_scenario_2_staffing_shortage(ask):
    d = ask("Do we have enough qualified ICU nurses for the next shift?")
    assert STAFF in d["selected_agents"] and BED not in d["selected_agents"]
    assert {"POL-STAFF", "POL-HOURS", "POL-BUDGET"} <= {p["policy_id"] for p in d["result"]["policy_references"]}
    assert d["result"]["summary"].startswith("No") and [r["action_type"] for r in d["recommendations"]] == ["request_cover"]


def test_scenario_3_policy_versions(ask):
    d = ask("Which surge management policy is currently approved?")
    assert d["selected_agents"] == [POLICY] and d["status"] == "Completed" and not d["recommendations"]
    assert "version 2.0 is the approved version" in d["result"]["summary"] and "draft" in d["result"]["summary"]


def test_conflicting_policy_asks_for_human_review(ask):
    d = ask("Which patient transfer policy version applies?")
    assert d["status"] == "Needs Review" and d["recommendations"][0]["action_type"] == "policy_review"


def test_out_of_scope_calls_no_agents(ask):
    d = ask("What medication should this patient take?")
    assert d["intent"] == "out_of_scope" and not d["selected_agents"] and not d["result"]["evidence"]


def test_agents_run_in_parallel(ask):
    events = ask("What happens if emergency admissions rise by 30%?")["events"]
    starts = [i for i, e in enumerate(events) if e["agent"].endswith("_agent") and e["message"].endswith("started")]
    first_end = next(i for i, e in enumerate(events) if e["agent"].endswith("_agent") and e["event"] == "status" and e["status"] != "running")
    assert len(starts) == 3 and max(starts) < first_end


def test_approve_changes_the_simulated_data_once(ask, decide, client):
    d = ask("Why are emergency department patients waiting even though some beds are vacant?")
    rec = next(r for r in d["recommendations"] if r["action_type"] == "expedite_cleaning")
    before = client.get("/api/beds").json()["summary"]["ready"]
    out = decide(rec["recommendation_id"], "approve", "Go ahead").json()
    assert out["status"] == "Approved" and "marked clean" in out["simulated_result"]
    assert client.get("/api/beds").json()["summary"]["ready"] > before
    assert decide(rec["recommendation_id"], "approve").status_code == 409
    saved = next(r for r in client.get("/api/approvals").json() if r["recommendation_id"] == rec["recommendation_id"])
    assert saved["approvals"][0]["comments"] == "Go ahead"
    actions = {a["action"] for a in client.get("/api/reports").json()["audit"] if a["entity_id"] == rec["recommendation_id"]}
    assert actions == {"recommendation_approved", "simulated_action"}


def test_reject_and_roles(ask, decide, client):
    rec = ask("Do we have enough qualified ICU nurses for the next shift?")["recommendations"][0]["recommendation_id"]
    assert decide(rec, "reject").status_code == 422
    assert decide(rec, "approve", reviewer_role="Operations Analyst").status_code == 403
    out = decide(rec, "reject", "Use the bank team").json()
    assert out["status"] == "Rejected" and out["simulated_result"] is None
    assert decide("REC-NONE", "approve").status_code == 404


def test_cover_request_never_assigns_staff(ask, decide, client):
    rec = ask("Do we have enough qualified ICU nurses for the next shift?")["recommendations"][0]["recommendation_id"]
    gap = client.get("/api/staff/shortages?unit_id=H01-ICU").json()["total_gap"]
    assert "nobody was assigned" in decide(rec, "approve").json()["simulated_result"]
    assert client.get("/api/staff/shortages?unit_id=H01-ICU").json()["total_gap"] == gap


def test_revision_starts_a_linked_follow_up(ask, decide, client):
    import time
    d = ask("Which beds are vacant but not ready for new admissions?")
    out = decide(d["recommendations"][0]["recommendation_id"], "revise", "Also check the nurse staffing and cost").json()
    for _ in range(100):
        new = client.get(f"/api/investigations/{out['follow_up_investigation_id']}").json()
        if new["status"] != "Running":
            break
        time.sleep(.1)
    assert new["parent_investigation_id"] == d["investigation_id"] and STAFF in new["selected_agents"]
    assert new["intent"] == d["intent"]                       # the original question still leads


def test_decision_works_without_saved_checkpoint(ask, decide):
    from app.workflow.graph import get_graph
    d = ask("Do we have enough qualified ICU nurses for the next shift?")
    get_graph().checkpointer.delete_thread(d["investigation_id"])
    assert decide(d["recommendations"][0]["recommendation_id"], "approve").json()["status"] == "Approved"


def test_failed_tool_is_reported_not_hidden(ask, monkeypatch):
    broken = lambda **_: {"tool": "bed_readiness_tool", "ok": False, "params": {}, "as_of": None, "data": {}, "evidence": [], "warnings": [], "error": "Database is locked", "duration_ms": 1}
    monkeypatch.setattr(TOOLS["bed_readiness_tool"], "func", broken)
    d = ask("Why are ED patients waiting?")
    assert d["status"] == "Needs Review" and d["result"]["evidence_completeness"] < 100
    assert any("Database is locked" in w for w in d["result"]["warnings"])


def test_crash_marks_the_investigation_failed(ask, monkeypatch):
    monkeypatch.setattr(graph.TOOLS["evidence_validation_escalation_tool"], "func", lambda **_: 1 / 0)
    d = ask("Why are ED patients waiting?")
    assert d["status"] == "Failed" and "No result was produced" in d["result"]["error"] and d["events"][-1]["event"] == "finished"


# ---------------------------------------------------------------- Gemini path, with a stand-in model
@pytest.fixture
def fake_gemini(monkeypatch):
    from app.agents import base
    answer = {"summary": "Emergency patients are waiting because vacant beds are not ready.", "impact": "Waits will continue.", "reasoning": ["Blocked beds need cleaning."]}

    def structured(schema, system, user):
        if schema is supervisor.SupervisorPlan:
            return schema(intents=["ed_flow"], unit_ids=["H09-FAKE"], plan=["Check beds", "Check boarding"])
        return schema(**answer)
    monkeypatch.setattr(supervisor, "ask_structured", structured)
    monkeypatch.setattr(base, "choose_tool_calls", lambda tools, *_: [{"name": "patient_movement_tool", "args": {"days": 3, "hospital_id": "H02"}}, {"name": "made_up_tool", "args": {}}] if any(t.name == "patient_movement_tool" for t in tools) else [])
    return answer


def test_gemini_cannot_switch_to_a_shift_that_already_started(fake_gemini, monkeypatch):
    monkeypatch.setattr(supervisor, "ask_structured", lambda schema, *_: schema(intents=["surge"], plan=["x"], shift="current"))
    assert supervisor.make_plan("What happens if admissions rise by 30%?", "", None)[0].shift == "next"
    assert supervisor.make_plan("Do we have enough nurses on the current shift?", "", None)[0].shift == "current"


def test_greeting_starts_no_agents(ask, fake_gemini):
    d = ask("hii")
    assert d["status"] == "Completed" and not d["selected_agents"] and not d["recommendations"]


def test_gemini_plan_is_used_but_kept_within_limits(ask, fake_gemini):
    d = ask("Why are ED patients waiting?", "H01")
    calls = {c["tool"]: c["params"] for c in d["result"]["tool_calls"]}
    assert d["engine"].startswith("gemini:") and d["result"]["plan"] == ["Check beds", "Check boarding"]
    assert d["result"]["scope"]["unit_ids"] == [] and "made_up_tool" not in calls
    assert calls["patient_movement_tool"] == {"days": 3, "hospital_id": "H01"}      # the model cannot change the hospital
    assert d["result"]["written_by"] != "rules" and d["result"]["summary"] == fake_gemini["summary"]


def test_ai_text_with_invented_numbers_is_rejected(ask, fake_gemini):
    fake_gemini["summary"] = "There are 987 patients waiting."
    d = ask("Why are ED patients waiting?")
    assert d["result"]["written_by"] == "rules" and any("987" in w for w in d["result"]["warnings"])


def test_gemini_outage_falls_back_with_a_warning(ask, monkeypatch):
    def down(*_):
        raise LLMUnavailable("Gemini could not be reached (Timeout).")
    monkeypatch.setattr(supervisor, "ask_structured", down)
    d = ask("Why are ED patients waiting?")
    assert d["engine"] == "deterministic" and d["recommendations"] and any("could not be reached" in w for w in d["result"]["warnings"])


def test_helper_functions():
    assert unsupported_numbers("12 beds at 87.8% and INR 1,200", "12 87.8 1200") == set()
    assert "usage limit" in explain_error(Exception("429 RESOURCE_EXHAUSTED")) and "API key" in explain_error(Exception("API key not valid")) and "GEMINI_MODEL" in explain_error(Exception("404 model not found"))
