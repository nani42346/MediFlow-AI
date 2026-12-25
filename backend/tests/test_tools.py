"""Business tools: correct numbers, input checks and safety rules."""
from collections import Counter
from datetime import datetime

import pytest
from sqlalchemy import select

from app.models import DischargePlan, EdVisit, Policy, ShiftRoster, StaffSkill
from app.services.database import get_clock
from app.tools import TOOLS
from app.tools.validation_tools import _latest_status

run = lambda name, **p: TOOLS[name].func(**p)


def test_at_least_ten_tools_and_common_format(client):
    assert len(TOOLS) >= 10
    for name in TOOLS:
        r = run(name, query="bed cleaning") if name == "policy_search_tool" else run(name)
        assert r["ok"], (name, r["error"])
        assert TOOLS[name].description and {"data", "evidence", "warnings", "as_of"} <= r.keys()
        assert len({e["id"] for e in r["evidence"]}) == len(r["evidence"])


@pytest.mark.parametrize("name,params,text", [
    ("bed_lookup_tool", {"unit_id": "NOPE"}, "Unknown unit"), ("bed_lookup_tool", {"hospital_id": "H02", "unit_id": "H01-ICU"}, "does not belong"),
    ("bed_lookup_tool", {"status": "Broken"}, "Invalid input"), ("surge_projection_tool", {"admission_increase_pct": 999}, "Invalid input"),
    ("policy_search_tool", {"query": "a"}, "Invalid input"), ("staffing_cost_estimator_tool", {"extra_nurses": 2}, "Choose a unit"), ("policy_search_tool", {"query": "surge", "policy_ids": ["POL-NONE"]}, "Unknown policy"),
])
def test_bad_input_is_reported_not_raised(client, name, params, text):
    r = run(name, **params)
    assert not r["ok"] and text in r["error"]


def test_occupancy_matches_independent_count(db):
    status = Counter(_latest_status(db, get_clock(db)).values())
    d = run("occupancy_analysis_tool")["data"]["overall"]
    assert d["occupied"] == status["Occupied"]
    assert d["operational_beds"] == 242 - status["Maintenance"]
    assert d["occupied"] + d["ready"] + d["blocked"] == d["total_beds"]


def test_beds_with_open_cleaning_are_never_ready(client):
    r = run("bed_readiness_tool")
    conflicts = [b for b in r["data"]["blocked_beds"] if b["block_type"] == "Record conflict"]
    assert len(conflicts) == 2 and any("Records disagree" in w for w in r["warnings"])
    assert not {b["bed_id"] for b in conflicts} & {b["bed_id"] for b in r["data"]["ready_beds"]}


def test_boarding_and_discharge_counts(db):
    assert run("ed_boarding_analysis_tool")["data"]["boarding_count"] == len(db.scalars(select(EdVisit).where(EdVisit.disposition == "Boarding")).all())
    assert run("discharge_delay_tool")["data"]["delayed_count"] == len(db.scalars(select(DischargePlan).where(DischargePlan.discharge_status == "Delayed")).all())


def test_one_emergency_department_shows_only_its_own_queue(client):
    total = run("ed_boarding_analysis_tool")["data"]["boarding_count"]
    each = {u: run("ed_boarding_analysis_tool", unit_id=u)["data"] for u in ("H01-ED", "H02-ED")}
    assert sum(d["boarding_count"] for d in each.values()) == total
    assert all(r["hospital_id"] == u[:3] for u, d in each.items() for r in d["boarders"])


def test_icu_gap_counts_only_valid_certificates(db):
    u = run("staff_roster_skill_tool", unit_id="H01-ICU")["data"]["units"][0]
    assert u["required"] == -(-u["patients"] // 2)
    assert u["gap"] == u["required"] - u["available_qualified"] > 0
    assert u["not_qualified"] and u["absent"] == 2
    start = datetime.fromisoformat(u["shift_start"])
    for c in u["cover_candidates"]:
        assert db.scalar(select(StaffSkill).where(StaffSkill.staff_id == c["staff_id"], StaffSkill.clinical_skill == "ICU Nursing", StaffSkill.certification_status == "Valid"))
        assert c["weekly_hours"] + 8 <= 48
        for r in db.scalars(select(ShiftRoster).where(ShiftRoster.staff_id == c["staff_id"], ShiftRoster.roster_status.not_in(("Sick Leave", "On Leave")), ShiftRoster.end_time <= start)):
            assert (start - r.end_time).total_seconds() >= 11 * 3600


def test_cost_uses_policy_rates_and_never_shares_a_nurse(client):
    d = run("staffing_cost_estimator_tool")["data"]
    people = [c["staff_id"] for p in d["plans"] for c in p["internal"]]
    assert len(people) == len(set(people))
    for p in d["plans"]:
        expected = sum(c["hourly_rate"] * 8 * (1.5 if c["overtime"] else 1) for c in p["internal"]) + p["agency_cost"]
        assert p["total_cost"] == pytest.approx(expected, abs=1)
    big = run("staffing_cost_estimator_tool", unit_id="H01-ICU", extra_nurses=20)["data"]["plans"][0]
    assert big["within_budget"] is False and big["needs_finance_approval"]


def test_theatre_conflicts_are_real(client):
    d = run("theatre_schedule_tool", hours_ahead=48)["data"]
    assert len(d["conflicts"]) >= 3 and all(c["gap_minutes"] < 20 for c in d["conflicts"])


def test_surge_demand_grows_with_admissions(client):
    low, high = (run("surge_projection_tool", admission_increase_pct=p)["data"] for p in (0, 60))
    assert high["total_demand"] > low["total_demand"] and high["total_supply"] == low["total_supply"]


def test_thresholds_come_from_the_policy(db):
    before = run("occupancy_analysis_tool")["data"]["thresholds"]["target_occupancy_pct"]
    p = db.get(Policy, "POL-BED-v3.0")
    original = p.parameters
    p.parameters = {**original, "target_occupancy_pct": 70}
    db.commit()
    try:
        assert before == 85 and run("occupancy_analysis_tool")["data"]["thresholds"]["target_occupancy_pct"] == 70
    finally:
        p.parameters = original
        db.commit()


def _rec(**kw):
    return {"ref": "r1", "action_type": "expedite_cleaning", "action_payload": {"bed_ids": []}, "evidence_ids": ["X"], "policy_ids": [], **kw}


@pytest.mark.parametrize("rec,reason", [
    (_rec(evidence_ids=[]), "No evidence"), (_rec(evidence_ids=["GHOST"]), "was not found"), (_rec(action_type="transfer_patient"), "is not allowed"),
    (_rec(action_payload={"bed_ids": ["H01-ICU-B01"]}), "not awaiting cleaning"), (_rec(policy_ids=["POL-TRANSFER"]), "both approved"),
])
def test_validator_blocks_unsafe_recommendations(client, rec, reason):
    evidence = [{"tool": "t", "ok": True, "as_of": run("bed_lookup_tool")["as_of"], "data": {}, "evidence": [{"id": "X", "statement": "x"}]}]
    v = run("evidence_validation_escalation_tool", tool_results=evidence, recommendations=[rec])["data"]["recommendations"]["r1"]
    assert v["status"] == "blocked" and reason in " ".join(v["reasons"])


def test_validator_blocks_unqualified_staff(db):
    u = run("staff_roster_skill_tool", unit_id="H01-ICU")["data"]["units"][0]
    rec = _rec(action_type="request_cover", action_payload={"unit_id": "H01-ICU", "shift_start": u["shift_start"], "shift_end": "2026-12-25T07:00:00", "staff_ids": [u["not_qualified"][0]["staff_id"]], "estimated_cost": 1})
    v = run("evidence_validation_escalation_tool", tool_results=[], recommendations=[rec])["data"]["recommendations"]["r1"]
    assert v["status"] == "blocked" and "no valid certification" in " ".join(v["reasons"])
