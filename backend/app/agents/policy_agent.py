"""Policy and Scheduling Agent."""
from app.agents.base import SpecialistAgent, finding, ids, recommendation
from app.tools.base import plural
from app.workflow.routing import POLICY


class PolicyAgent(SpecialistAgent):
    name = POLICY
    role = "You are the policy and theatre scheduling analyst of a hospital operations team."
    tool_names = ["policy_search_tool", "theatre_schedule_tool"]

    def analyse(self, data, state):
        found, recs = [], []
        for r in data.get("policy_search_tool", []):
            self._policies(r, state, found, recs)
        for r in data.get("theatre_schedule_tool", []):
            self._theatre(r, found, recs)
        return found, recs

    def _policies(self, r, state, found, recs):
        d, asked = r["data"], state["intent"] == "policy"
        main = d["primary_policy_ids"]
        if not main:
            found.append(finding("No approved policy matched this question, so a person needs to decide which rule applies."))
            return
        order = {h["policy_id"]: -h["similarity"] for h in reversed(d["results"])}
        if asked:       # answer about the best match only; the others stay visible as evidence
            main = sorted(main, key=lambda p: order.get(p, 0))[:1]
        for a in (a for a in d["authority"] if a["policy_id"] in main):
            versions = a["active_versions"] + a["excluded_versions"]
            name = versions[0]["policy_name"]
            if a["state"] == "clear":
                p = a["authoritative"]
                text = f"{name} version {p['version']} is the approved version in force. It took effect on {p['effective_date']} and is due for review by {p['expiry_date']}."
                if asked and a["excluded_versions"]:
                    text += " Do not use " + " or ".join(f"version {v['version']} ({v['effective_status'].lower()})" for v in a["excluded_versions"]) + "."
                found.append(finding(text, a["policy_id"], *[v["policy_version_id"] for v in a["excluded_versions"]]))
            else:
                found.append(finding(f"{name}: {a['message']}", a["policy_id"]))
                recs.append(recommendation(f"Ask the owner of the {name} which version applies", f"{a['message']} Until then, do not act on rules that differ between the versions.", "Removes doubt about which rule staff should follow.",
                                           "High", versions[0]["department"], "policy_review", {"policy_id": a["policy_id"], "versions": [v["version"] for v in a["active_versions"]]}, [a["policy_id"]], [a["policy_id"]]))
        rule = next((h for h in d["results"] if h["policy_id"] in main and h["section"] == "Rules" and not h["in_conflict"]), None)
        if asked and rule:
            lines = [x.split(". ", 1)[-1].strip() for x in rule["excerpt"].splitlines() if x[:1].isdigit()]
            if lines:
                found.append(finding("Key rules: " + " ".join(lines[:3]), rule["policy_id"]))

    def _theatre(self, r, found, recs):
        d = r["data"]
        n = len(d["conflicts"])
        found.append(finding(f"{plural(d['scheduled_cases'], 'operation is', 'operations are')} scheduled in the next {d['hours_ahead']} hours, with {plural(n, 'theatre conflict')}.", *ids([r], "THR-cases"), *ids([r], "THR-conflicts")))
        if n:
            recs.append(recommendation(f"Ask the theatre coordinator to resolve {plural(n, 'schedule conflict')}", "; ".join(f"{c['theatre_id']}: {c['first']} ({c['first_time']}) and {c['second']} ({c['second_time']})" for c in d["conflicts"][:5])
                                       + ". Only the coordinator and the consultant can move a case.", "Avoids same-day delays in theatre.", "High", "Operating theatres", "theatre_review", {"conflicts": d["conflicts"]}, ids([r], "THR-conflicts"), ["POL-THEATRE"]))
        for u in d["icu_not_covered"]:
            found.append(finding(f"{plural(u['cases_next_24h'], 'operation needs', 'operations need')} a bed in {u['unit']} within 24 hours, but {plural(u['ready_beds'], 'bed is', 'beds are')} ready.", f"THR-{u['unit_id']}"))
            recs.append(recommendation(f"Confirm beds in {u['unit']} before tomorrow's surgery", f"{plural(u['cases_next_24h'], 'case needs', 'cases need')} intensive care afterwards and {plural(u['ready_beds'], 'bed is', 'beds are')} ready. The theatre policy needs the bed confirmed 24 hours ahead.",
                                       "Avoids starting surgery without a bed to recover in.", "High", u["unit"], "confirm_icu_beds", {"unit_id": u["unit_id"]}, [f"THR-{u['unit_id']}"], ["POL-THEATRE"]))
