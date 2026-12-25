"""A manager confirms which of two approved policy versions applies."""
import pytest

URL = "/api/policies/POL-TRANSFER"
MANAGER = {"actor": "Tester", "actor_role": "Operations Manager"}


@pytest.fixture(autouse=True)
def conflict_again(client):
    yield
    client.post(f"{URL}/undo", json=MANAGER)


def confirm(client, version="2.1", url=URL, **extra):
    return client.post(f"{url}/confirm", json=MANAGER | {"version": version} | extra)


def policy_alerts(client):
    return [a for a in client.get("/api/dashboard/overview").json()["alerts"] if a["category"] == "Policy"]


def test_confirming_a_version_settles_the_conflict_everywhere(client, ask):
    question = "Which patient transfer policy version applies?"
    assert policy_alerts(client) and ask(question)["status"] == "Needs Review"
    assert confirm(client, note="Newest rules").status_code == 200
    d = client.get(URL).json()
    assert d["authority"]["state"] == "clear" and d["authority"]["authoritative"]["version"] == "2.1"
    assert d["confirmation"]["confirmed_by"] == "Tester" and d["confirmation"]["note"] == "Newest rules"
    assert not client.get("/api/policies").json()["conflicts"] and not policy_alerts(client)
    answer = ask(question)
    assert answer["status"] == "Completed" and "2.1" in answer["result"]["summary"]
    assert [p["version"] for p in answer["result"]["policy_references"] if p["policy_id"] == "POL-TRANSFER"] == ["2.1"]


def test_the_older_version_can_be_confirmed_and_undone(client):
    assert confirm(client, "2.0").json()["authority"]["authoritative"]["version"] == "2.0"
    assert confirm(client).status_code == 409                      # already settled
    assert client.post(f"{URL}/undo", json=MANAGER).json()["authority"]["state"] == "conflict"
    assert client.post(f"{URL}/undo", json=MANAGER).status_code == 409
    actions = [a["action"] for a in client.get("/api/reports").json()["audit"] if a["entity_id"] == "POL-TRANSFER"]
    assert {"policy_version_confirmed", "policy_confirmation_undone"} <= set(actions)


def test_what_is_refused(client):
    assert confirm(client, actor_role="Operations Analyst").status_code == 403
    assert confirm(client, "9.9").status_code == 422
    assert confirm(client, "2.0", url="/api/policies/POL-SURGE").status_code == 409      # no conflict there
    assert confirm(client, url="/api/policies/POL-NONE").status_code == 404
    assert client.get(URL).json()["authority"]["state"] == "conflict"
