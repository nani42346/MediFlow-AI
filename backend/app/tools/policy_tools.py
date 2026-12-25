"""Policy search tool, backed by ChromaDB and the policy authority rules."""
from pydantic import BaseModel, ConfigDict, Field

from app.rag.retriever import search_policies
from app.services.policy_service import resolve_authority
from app.tools.base import ToolInputError, ToolOutput, business_tool


class PolicySearchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=3, max_length=500, description="What to look for in the hospital policies")
    policy_ids: list[str] | None = Field(None, description="Limit the search to these policy ids, for example POL-SURGE")
    k: int = Field(5, ge=1, le=12, description="Maximum passages to return")


@business_tool("policy_search_tool", "Search hospital policies and report which version is approved and in force.", PolicySearchArgs)
def policy_search_tool(session, clock, a: PolicySearchArgs) -> ToolOutput:
    r = search_policies(session, a.query, a.k, a.policy_ids)
    if a.policy_ids:  # always report on policies that were named, even if no passage matched
        known = {x["policy_id"] for x in r["authority"]}
        for pid in a.policy_ids:
            if pid not in known:
                auth = resolve_authority(session, pid)
                if not auth["active_versions"] and not auth["excluded_versions"]:
                    raise ToolInputError(f"Unknown policy '{pid}'.")
                r["authority"].append(auth)
    out = ToolOutput(r, warnings=list(r["warnings"]))
    top = r["results"][0]["similarity"] if r["results"] else 0
    main = {h["policy_id"] for h in r["results"] if h["similarity"] >= top - 0.12} | set(a.policy_ids or [])
    r["primary_policy_ids"] = sorted(main)
    for auth in r["authority"]:
        pid = auth["policy_id"]
        if pid not in main:
            continue
        name = (auth["active_versions"] or auth["excluded_versions"])[0]["policy_name"]
        if auth["state"] == "clear":
            p = auth["authoritative"]
            out.add(pid, f"{p['policy_name']} version {p['version']} is approved and in force from {p['effective_date']} to {p['expiry_date']}", p["policy_version_id"], "policies, policy documents")
        else:
            out.add(pid, f"{name}: {auth['message']}", auth["state"], "policies")
            out.warnings.append(f"{name}: {auth['message']}")
        for v in auth["excluded_versions"]:
            out.add(v["policy_version_id"], f"{v['policy_name']} version {v['version']} was not used: {v['effective_status'].lower()}", v["effective_status"], "policies")
    if not r["results"]:
        out.warnings.append("No approved policy passage matched this question. Human review is needed.")
    return out
