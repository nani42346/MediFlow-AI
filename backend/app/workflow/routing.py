"""Routing rules: which agents and tools each kind of question needs."""

BED, STAFF, POLICY = "bed_flow_agent", "staffing_agent", "policy_agent"
AGENT_LABELS = {"supervisor": "Supervisor", BED: "Bed and Flow Agent", STAFF: "Staffing and Cost Agent", POLICY: "Policy and Scheduling Agent", "validation_engine": "Validation Engine"}

INTENT_LABELS = {
    "ed_flow": "Emergency flow and boarding", "bed_capacity": "Bed capacity and readiness", "discharge_delay": "Discharge delays", "staffing": "Staffing and skills",
    "cost": "Staffing cost and budget", "surge": "Surge planning", "forecast": "Bed availability forecast", "scheduling": "Theatre scheduling", "policy": "Policy and compliance", "overview": "Hospital overview",
    "out_of_scope": "Outside this tool's scope",
}

# intent -> agent -> tools that must run. Agents not listed are not called.
INTENT_PLAN: dict[str, dict[str, list[str]]] = {
    "ed_flow": {BED: ["bed_lookup_tool", "occupancy_analysis_tool", "bed_readiness_tool", "ed_boarding_analysis_tool", "discharge_delay_tool"], POLICY: ["policy_search_tool"]},
    "bed_capacity": {BED: ["bed_lookup_tool", "occupancy_analysis_tool", "bed_readiness_tool"]},
    "discharge_delay": {BED: ["discharge_delay_tool", "patient_movement_tool", "occupancy_analysis_tool"], POLICY: ["policy_search_tool"]},
    "staffing": {STAFF: ["staff_roster_skill_tool", "staffing_cost_estimator_tool"], POLICY: ["policy_search_tool"]},
    "cost": {STAFF: ["staff_roster_skill_tool", "staffing_cost_estimator_tool"], POLICY: ["policy_search_tool"]},
    "surge": {BED: ["occupancy_analysis_tool", "bed_readiness_tool", "ed_boarding_analysis_tool", "surge_projection_tool"], STAFF: ["staff_roster_skill_tool", "staffing_cost_estimator_tool"],
              POLICY: ["policy_search_tool", "theatre_schedule_tool"]},
    "forecast": {BED: ["surge_projection_tool", "bed_readiness_tool", "discharge_delay_tool"], POLICY: ["policy_search_tool"]},
    "scheduling": {POLICY: ["theatre_schedule_tool", "policy_search_tool"]},
    "policy": {POLICY: ["policy_search_tool"]},
    "overview": {BED: ["occupancy_analysis_tool", "bed_readiness_tool", "ed_boarding_analysis_tool", "discharge_delay_tool"], STAFF: ["staff_roster_skill_tool"]},
}
# Policies that always apply to an intent, so their version is checked even if search ranks them low.
INTENT_POLICIES = {"ed_flow": ["POL-BED", "POL-CLEAN", "POL-ESC"], "discharge_delay": ["POL-DISCH"], "staffing": ["POL-STAFF", "POL-HOURS", "POL-BUDGET"],
                   "cost": ["POL-BUDGET", "POL-STAFF"], "surge": ["POL-SURGE"], "forecast": ["POL-SURGE", "POL-CLEAN", "POL-DISCH"], "scheduling": ["POL-THEATRE"]}


def agents_for(intents: list[str]) -> list[str]:
    return [a for a in (BED, STAFF, POLICY) if any(a in INTENT_PLAN.get(i, {}) for i in intents)]


def tools_for(agent: str, intents: list[str]) -> list[str]:
    return list(dict.fromkeys(t for i in intents for t in INTENT_PLAN.get(i, {}).get(agent, [])))


def policies_for(intents: list[str]) -> list[str]:
    return list(dict.fromkeys(p for i in intents for p in INTENT_POLICIES.get(i, [])))


def route_to_agents(state) -> list[str]:
    """Conditional edge: returning several names makes LangGraph run them in parallel."""
    return state["selected_agents"] or ["generate_recommendation"]


def route_decision(state) -> str:
    return "simulate_action" if state["decision"]["decision"] == "Approved" else "record_decision"
