"""Department inbox: approved actions become tasks that a department accepts and finishes."""
import pytest

WAITING = "Why are emergency department patients waiting even though some beds are vacant?"


@pytest.fixture
def move(client):
    def run(rec_id, step, note="", role="Operations Manager"):
        return client.post(f"/api/inbox/{rec_id}/{step}", json={"actor": "Tester", "actor_role": role, "note": note})
    return run


def find(client, rec_id):
    return next((t for t in client.get("/api/inbox").json()["tasks"] if t["recommendation_id"] == rec_id), None)


def test_only_approved_actions_reach_the_department(ask, decide, client, move):
    first, second = ask(WAITING)["recommendations"][:2]
    assert find(client, first["recommendation_id"]) is None
    assert move(first["recommendation_id"], "accept").status_code == 409
    decide(first["recommendation_id"], "approve")
    decide(second["recommendation_id"], "reject", "Not needed")
    task = find(client, first["recommendation_id"])
    assert task["status"] == "New" and task["department"] == first["department"] and task["approved_by"] == "Tester"
    assert find(client, second["recommendation_id"]) is None


def test_a_task_moves_from_new_to_accepted_to_done(ask, decide, client, move):
    rec = ask(WAITING)["recommendations"][0]["recommendation_id"]
    decide(rec, "approve")
    assert move(rec, "done").status_code == 409                                    # not accepted yet
    assert move(rec, "accept", role="Operations Analyst").status_code == 403       # view only
    assert move(rec, "accept").json()["status"] == "Accepted"
    assert move(rec, "accept").status_code == 409
    done = move(rec, "done", "All finished").json()
    assert done["status"] == "Done" and done["note"] == "All finished" and done["done_by"] == "Tester"
    assert move(rec, "done").status_code == 409
    counts = next(d for d in client.get("/api/inbox").json()["departments"] if d["department"] == done["department"])
    assert counts["done"] >= 1
    actions = [a["action"] for a in client.get("/api/reports").json()["audit"] if a["entity_id"] == rec]
    assert {"recommendation_approved", "task_accepted", "task_done"} <= set(actions)


def test_unknown_task(client, move):
    assert move("REC-NONE", "accept").status_code == 404


def test_finishing_a_cover_request_closes_the_gap(ask, decide, client, move, db):
    from app.models import Recommendation
    recs = [r for r in ask("Do we have enough qualified ICU nurses for the next shift?")["recommendations"] if r["action_type"] == "request_cover"]
    rec = db.get(Recommendation, recs[0]["recommendation_id"])
    unit, nurses = rec.action_payload["unit_id"], len(rec.action_payload["staff_ids"])
    db.commit()
    gap = lambda: next((r["gap"] for r in client.get("/api/staff/shortages").json()["units"] if r["unit_id"] == unit), 0)
    before = gap()
    decide(rec.recommendation_id, "approve")
    move(rec.recommendation_id, "accept")
    assert gap() == before                      # asking is not the same as confirming
    result = move(rec.recommendation_id, "done").json()["result"]
    assert nurses > 0 and f"{nurses} nurse" in result and gap() == before - nurses
