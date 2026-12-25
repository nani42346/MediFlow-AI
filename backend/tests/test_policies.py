"""Policy documents, authority rules and RAG search."""
import pytest

from app.config import PROJECT_ROOT
from app.rag import retriever
from app.services.policy_service import PolicyRuleUnavailable, get_rules, resolve_authority

NAMES = "bed_management surge_management staffing_policy isolation_policy discharge_policy cleaning_policy escalation_policy working_hours_policy theatre_policy transfer_policy budget_policy".split()


def test_eleven_policy_files_with_all_sections():
    for n in NAMES:
        text = (PROJECT_ROOT / "policies" / f"{n}.md").read_text(encoding="utf-8")
        for part in ("## Objective", "## Rules", "## Operational Constraints", "## Escalation Conditions", "## Examples", "Policy owner", "Synthetic"):
            assert part in text, (n, part)


def test_authority_states(db):
    surge = resolve_authority(db, "POL-SURGE")
    assert surge["authoritative"]["version"] == "2.0"
    assert {(v["version"], v["effective_status"]) for v in surge["excluded_versions"]} == {("1.0", "Superseded"), ("3.0", "Draft")}
    assert resolve_authority(db, "POL-CLEAN")["excluded_versions"][0]["effective_status"] == "Expired"
    assert resolve_authority(db, "POL-TRANSFER")["state"] == "conflict"
    with pytest.raises(PolicyRuleUnavailable):
        get_rules(db, "POL-TRANSFER")


@pytest.mark.parametrize("query,policy", [("which surge policy applies", "POL-SURGE"), ("rest hours between shifts", "POL-HOURS"), ("how fast must a bed be cleaned", "POL-CLEAN"), ("nurse to patient ratio in intensive care", "POL-STAFF"), ("operations overlapping in one theatre", "POL-THEATRE")])
def test_search_finds_the_right_policy_and_only_versions_in_force(db, query, policy):
    r = retriever.search_policies(db, query)
    assert r["mode"] == "semantic" and r["results"][0]["policy_id"] == policy
    assert all(h["effective_status"] == "Approved" for h in r["results"])
    assert all(h["effective_status"] != "Approved" for h in r["rejected"])


def test_unrelated_query_returns_nothing(db):
    assert retriever.search_policies(db, "best pizza in town")["results"] == []


def test_keyword_search_when_vector_store_fails(db, monkeypatch):
    monkeypatch.setattr(retriever, "get_store", lambda: (_ for _ in ()).throw(RuntimeError("down")))
    r = retriever.search_policies(db, "surge management occupancy")
    assert r["mode"] == "keyword" and r["warnings"]
    assert r["results"] and all(h["effective_status"] == "Approved" for h in r["results"])
