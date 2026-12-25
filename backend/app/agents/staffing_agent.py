"""Staffing and Cost Agent."""
from datetime import datetime, timedelta

from app.agents.base import SpecialistAgent, finding, recommendation
from app.tools.base import plural
from app.tools.staffing_tools import money
from app.workflow.routing import STAFF


class StaffingAgent(SpecialistAgent):
    name = STAFF
    role = "You are the staffing and cost analyst of a hospital operations team."
    tool_names = ["staff_roster_skill_tool", "staffing_cost_estimator_tool"]

    def analyse(self, data, state):
        found, recs = [], []
        plans = {p["unit_id"]: p for r in data.get("staffing_cost_estimator_tool", []) for p in r["data"]["plans"]}
        known = {e["id"] for rs in data.values() for r in rs for e in r["evidence"]}
        rows = [u for r in data.get("staff_roster_skill_tool", []) for u in r["data"]["units"]]
        short = sorted((u for u in rows if u["gap"]), key=lambda u: (u["required_skill"] is None, -u["gap"]))
        if rows:
            need, have = sum(u["required"] for u in rows), sum(u["available_qualified"] for u in rows)
            head = rows[0]
            ev = [f"STF-{u['unit_id']}" for u in (short or rows)] + ["STF-total", "STF-none"]
            shift = f"the {head['shift'].lower()} shift starting {datetime.fromisoformat(head['shift_start']):%d %b at %H:%M}"
            if short:
                found.append(finding(f"No, not every unit has enough qualified nurses for {shift}. {plural(len(short), 'unit is', 'units are')} short by {plural(sum(u['gap'] for u in short), 'nurse')} in total.", *[e for e in ev if e in known]))
            else:
                found.append(finding(f"Yes, there are enough qualified nurses for {shift}: {have} available and {need} required.", *[e for e in ev if e in known]))
            for u in short[:4] or (rows if len(rows) <= 3 else []):
                text = f"{u['unit']} has {u['available_qualified']} qualified nurses and needs {u['required']}."
                if u["absent"] or u["not_qualified"]:
                    text += f" Of {u['rostered']} rostered, {u['absent']} {'is' if u['absent'] == 1 else 'are'} absent and {len(u['not_qualified'])} {'has' if len(u['not_qualified']) == 1 else 'have'} no valid certification."
                found.append(finding(text, *[e for e in (f"STF-{u['unit_id']}", f"STF-absent-{u['unit_id']}") if e in known]))
        total = sum(p["total_cost"] for p in plans.values())
        if plans:
            over = [p["unit"] for p in plans.values() if p["within_budget"] is False]
            found.append(finding(f"Covering the gaps would cost about {money(total)} for one shift. " + (f"This is over the remaining budget in {', '.join(over)}." if over else "This is within the remaining unit budgets."),
                                 *[e for e in known if e.startswith("COST-") and "budget" not in e]))
        for u in short:
            recs.append(self._cover(u, plans.get(u["unit_id"]), known))
        return found, recs

    def _cover(self, u, plan, known):
        # Prefer the people the cost plan chose, because it never uses one nurse for two units.
        people = plan["internal"] if plan else u["cover_candidates"][: u["gap"]]
        agency = u["gap"] - len(people)
        steps = []
        if people:
            steps.append("Ask " + ", ".join(f"{c['staff_name']} ({c['staff_id']}{', overtime' if c['overtime'] else ''})" for c in people) + " to cover. They hold valid certification and are within the rest and weekly hours limits.")
        if agency:
            steps.append(f"Request {plural(agency, 'agency nurse')}, because no {'more ' if people else ''}internal nurse is free, qualified and rested.")
        if plan:
            steps.append(f"Estimated cost {money(plan['total_cost'])}" + (", which needs finance approval." if plan["needs_finance_approval"] else ", within budget."))
        steps.append("Each person must agree before the roster changes.")
        start = datetime.fromisoformat(u["shift_start"])
        ev = [e for e in (f"STF-{u['unit_id']}", f"STF-cover-{u['unit_id']}", f"COST-{u['unit_id']}", f"COST-budget-{u['unit_id']}") if e in known]
        return recommendation(
            f"Request cover for {plural(u['gap'], 'nurse')} in {u['unit']}", " ".join(steps), f"Would bring {u['unit']} from {u['available_qualified']} to {u['required']} qualified nurses, the policy minimum.",
            "High" if u["required_skill"] or u["gap"] > 1 else "Medium", u["unit"], "request_cover",
            {"unit_id": u["unit_id"], "shift": u["shift"], "shift_start": u["shift_start"], "shift_end": (start + timedelta(hours=8)).isoformat(), "staff_ids": [c["staff_id"] for c in people], "agency_nurses": agency,
             "estimated_cost": plan["total_cost"] if plan else None, "overtime_cost": plan["overtime_cost"] if plan else 0}, ev, ["POL-STAFF", "POL-HOURS", "POL-BUDGET"])
