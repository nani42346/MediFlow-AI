"""Every alert carries the question that "Fix this" hands to the agents."""
import pytest


@pytest.fixture
def alerts(client):
    return client.get("/api/dashboard/overview").json()["alerts"]


def test_every_alert_has_its_own_question(alerts):
    assert alerts and all(a["question"].endswith("?") for a in alerts)
    keys = [(a["question"], a["hospital_id"]) for a in alerts]
    assert len(set(keys)) == len(keys)


def test_a_staff_shortage_leads_to_cover_for_that_ward_only(alerts, ask):
    for a in [a for a in alerts if a["category"] == "Staffing"]:
        recs = ask(a["question"], a["hospital_id"])["recommendations"]
        ward = a["title"].split(" is short")[0]
        assert [r["action_type"] for r in recs] == ["request_cover"] and ward in recs[0]["title"]


def test_a_full_ward_is_checked_on_its_own(alerts, ask):
    a = next(a for a in alerts if a["title"].startswith("General Medicine B"))
    d = ask(a["question"], a["hospital_id"])
    assert d["recommendations"] and "General Medicine A" not in str(d["result"]["findings"])


@pytest.mark.parametrize("category, action", [("Emergency", "escalate_boarding"), ("Discharge", "escalate_discharges"), ("Theatre", "theatre_review"), ("Policy", "policy_review")])
def test_other_alerts_lead_to_the_right_action(alerts, ask, category, action):
    a = next(a for a in alerts if a["category"] == category)
    assert action in [r["action_type"] for r in ask(a["question"], a["hospital_id"])["recommendations"]]


def test_only_a_version_conflict_opens_the_version_choice(alerts):
    assert [a["policy_id"] for a in alerts if a["policy_id"]] == ["POL-TRANSFER"]
