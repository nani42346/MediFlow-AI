"""Bed and Patient Flow Agent."""
from datetime import datetime

from app.agents.base import SpecialistAgent, finding, ids, recommendation
from app.tools.base import plural
from app.workflow.routing import BED


class BedFlowAgent(SpecialistAgent):
    name = BED
    role = "You are the bed and patient flow analyst of a hospital operations team."
    tool_names = ["bed_lookup_tool", "occupancy_analysis_tool", "bed_readiness_tool", "ed_boarding_analysis_tool", "discharge_delay_tool", "patient_movement_tool", "surge_projection_tool", "equipment_status_tool"]

    def analyse(self, data, state):
        found, recs = [], []
        ready, ed, dis = data.get("bed_readiness_tool", []), data.get("ed_boarding_analysis_tool", []), data.get("discharge_delay_tool", [])
        if state["intent"] == "forecast" and data.get("surge_projection_tool"):
            self._forecast(data["surge_projection_tool"], ready, dis, found, recs)
            return found, recs
        demand = {d["unit_id"]: d for r in ed for d in r["data"]["demand_by_unit"]}
        blocked = [b for r in ready for b in r["data"]["blocked_beds"]]
        self._emergency(ed, ready, demand, blocked, found, recs)
        self._beds(data, ready, demand, blocked, found, recs)
        self._discharges(dis, demand, found, recs)
        self._surge(data.get("surge_projection_tool", []), found, recs)
        for r in data.get("patient_movement_tool", []) + data.get("equipment_status_tool", []):
            found += [finding(e["statement"] + ".", e["id"]) for e in r["evidence"][:1]]
        return found, recs

    def _forecast(self, projections, ready, dis, found, recs):
        """Will beds be available? Answer by unit, then suggest only the actions that change tomorrow."""
        units = [u for r in projections for u in r["data"]["units"]]
        first, until = projections[0]["data"], datetime.fromisoformat(projections[0]["data"]["until"])
        total = lambda key: sum(u[key] for u in units)
        short = sorted((u for u in units if u["shortfall"]), key=lambda u: -u["shortfall"])
        short_ids, missing, when = {u["unit_id"] for u in short}, total("shortfall"), f"{until:%H:%M on %d %b}"
        evidence = ids(projections, "SUR-demand") + ids(projections, "SUR-short")
        numbers = f"By {when}, about {plural(total('supply'), 'bed')} should be available for {plural(total('demand'), 'patient')}."
        if short:
            enough = len(units) - len(short)
            found.append(finding(f"{'Only in some units' if enough else 'No'}. {numbers} {plural(enough, 'unit') + ' should have enough, but ' if enough else ''}{plural(len(short), 'unit is', 'units are')} short by {plural(missing, 'bed')} in total: "
                                 + ", ".join(f"{u['unit']} {u['shortfall']}" for u in short) + ". A free bed in one unit cannot always be used for another.", *evidence))
        else:
            found.append(finding(f"Yes. {numbers} Every unit checked should have enough.", *evidence))
        found.append(finding(f"This depends on {plural(total('returning_beds'), 'blocked bed') + ' coming back into use and ' if total('returning_beds') else ''}{plural(total('expected_discharges'), 'patient')} leaving on time. {'Only ' + plural(total('ready_now'), 'bed is', 'beds are') if total('ready_now') else 'No bed is'} ready now.", *ids(projections, "SUR-supply")))

        # Beds and patients in the short units come first.
        blocked = sorted((b for r in ready for b in r["data"]["blocked_beds"]), key=lambda b: b["unit_id"] not in short_ids)
        counted = lambda beds: sum(bool(b["estimated_ready_time"]) and datetime.fromisoformat(b["estimated_ready_time"]) <= until for b in beds)
        in_short = lambda rows: sum(x["unit_id"] in short_ids for x in rows)
        names = lambda beds: ", ".join(b["bed_id"] for b in beds[:8]) + (" and others" if len(beds) > 8 else "")
        def where(rows):
            n = in_short(rows)
            if not short or not n:
                return ""
            return " All are in units that will be short." if n == len(rows) > 1 else " It is in a unit that will be short." if len(rows) == 1 else f" {n} of them {'is' if n == 1 else 'are'} in units that will be short."

        def relied_on(n, total_rows):
            """These beds are already part of the forecast, so say what is at risk and do not promise extra beds."""
            if not n:
                return "Adds beds that are not in the forecast yet."
            amount = f"{n} of these beds" if n < total_rows else "this bed" if n == 1 else f"these {n} beds"
            return f"The forecast already counts on {amount}, so a delay would leave fewer beds."

        if short:
            level = max(first["current_surge_level"], 1)
            recs.append(recommendation(f"Ask the Chief Operating Officer to approve a plan for the {missing}-bed shortage",
                                       f"The forecast is {plural(missing, 'bed')} short even if cleaning and discharges finish on time. The surge policy needs a person to confirm the level before extra measures start.",
                                       f"Prepares for a shortage of {plural(missing, 'bed')} in {plural(len(short), 'unit')}.", "High", "Hospital-wide", "surge_review", {"level": level, "units": sorted(short_ids)}, ids(projections, "SUR-"), ["POL-SURGE"]))
        cleaning = [b for b in blocked if b["block_type"] == "Cleaning"]
        if cleaning:
            found.append(finding(f"{plural(len(cleaning), 'vacant bed is', 'vacant beds are')} waiting for cleaning.{where(cleaning)}", *ids(ready, "RDY-reasons")))
            recs.append(recommendation(f"Clean {plural(len(cleaning), 'bed')} before {when}", f"Ask housekeeping to clean in this order: {names(cleaning)}.{where(cleaning)}",
                                       relied_on(counted(cleaning), len(cleaning)), "High", "Housekeeping", "expedite_cleaning",
                                       {"bed_ids": [b["bed_id"] for b in cleaning]}, ids(ready, "RDY-reasons") + ids(ready, "RDY-late"), ["POL-CLEAN", "POL-BED"]))
        late = [x for r in dis for x in r["data"]["delayed"]]
        if late:
            tasks = "; ".join(dict.fromkeys(x["pending_task"] for x in late[:6]))
            found.append(finding(f"{plural(len(late), 'patient is', 'patients are')} past the planned discharge time.{where(late)}", *ids(dis, "DIS-count")))
            recs.append(recommendation(f"Assign an owner to {plural(len(late), 'late discharge')}", f"Open tasks: {tasks}.{where(late)} The clinical team still decides when each patient leaves.",
                                       relied_on(len(late), len(late)), "High", "Patient Services", "escalate_discharges",
                                       {"discharge_plan_ids": [x["discharge_plan_id"] for x in late]}, ids(dis, "DIS-"), ["POL-DISCH"]))
        held = [b for b in blocked if b["block_type"] in ("Maintenance", "Isolation Hold")]
        if held:
            extra = len(held) - counted(held)
            recs.append(recommendation(f"Get release times for {plural(len(held), 'bed')} under repair or on isolation hold", f"Ask Facilities and Infection Prevention for a release time for {names(held)}.{where(held)}",
                                       f"{plural(extra, 'bed is', 'beds are')} not in the forecast yet, so an earlier release would add capacity." if extra else "Confirms beds that the forecast already counts on.", "Medium", "Facilities", "review_blocked_beds",
                                       {"bed_ids": [b["bed_id"] for b in held]}, ids(ready, "RDY-reasons"), ["POL-BED", "POL-ISO"]))

    def _emergency(self, ed, ready, demand, blocked, found, recs):
        for r in ed:
            d = r["data"]
            if not d["boarding_count"]:
                found.append(finding("No emergency patients are waiting for an inpatient bed.", *ids([r], "ED-boarding")))
                continue
            text = f"{plural(d['boarding_count'], 'emergency patient is', 'emergency patients are')} waiting for an inpatient bed, for {d['average_boarding_hours']} hours on average."
            if ready:
                s = ready[0]["data"]["summary"]
                usable = sum(min(x["boarding"], x["ready_beds"]) for x in demand.values())
                text += (f" {s['vacant']} beds are vacant but only {s['ready']} are ready, and " + (f"those match the unit needed by {usable} of the waiting patients." if usable else "none of those are in a unit these patients need."))
            found.append(finding(text, *ids([r], "ED-boarding"), *ids(ready, "RDY-gap"), *ids(ready, "RDY-where")))
            top = d["demand_by_unit"][0]
            found.append(finding(f"The biggest queue is for {top['unit']}: {top['boarding']} waiting, {top['vacant_beds']} vacant, {top['ready_beds']} ready.", f"ED-{top['unit_id']}"))
            if d["boarding_count"] >= d["limits"]["alert_count"] or d["over_critical_limit"]:
                recs.append(recommendation(
                    "Escalate emergency boarding to the duty operations manager",
                    f"{d['boarding_count']} patients are boarding and {d['over_critical_limit']} have waited more than {d['limits']['critical_hours']} hours. The escalation policy requires a named owner and a time for each escalation.",
                    f"Gives {d['boarding_count']} waiting patients a named owner.", "High", "Emergency Department", "escalate_boarding",
                    {"ed_visit_ids": [b["ed_visit_id"] for b in d["boarders"]]}, ids([r], "ED-boarding") + ids([r], "ED-alert"), ["POL-ESC"]))

    def _beds(self, data, ready, demand, blocked, found, recs):
        for r in data.get("occupancy_analysis_tool", []):
            busy = [u for u in r["data"]["units"] if u["level"] == "Critical"]
            scope = r["evidence"][0]
            tail = f" {plural(len(busy), 'unit is', 'units are')} at a critical level: {', '.join(u['unit_name'] + ' (' + u['hospital_id'] + ')' for u in busy)}." if busy and len(r["data"]["units"]) > 1 else ""
            found.append(finding(scope["statement"] + "." + tail, scope["id"], *[f"OCC-{u['unit_id']}" for u in busy if f"OCC-{u['unit_id']}" in {e['id'] for e in r['evidence']}]))
        if not blocked:
            return
        if not demand:
            for r in ready:
                found.append(finding("; ".join(e["statement"] for e in r["evidence"][:2]) + ".", *[e["id"] for e in r["evidence"][:2]]))
        cleaning = [b for b in blocked if b["block_type"] == "Cleaning"]
        # Beds in units that patients are waiting for come first, then the beds that have waited longest.
        wanted = [b for b in cleaning if b["unit_id"] in demand] if demand else [b for b in cleaning if b["past_target"]] or cleaning
        wanted.sort(key=lambda b: (-demand.get(b["unit_id"], {}).get("boarding", 0), -(b["vacated_hours"] or 0)))
        if wanted:
            helped = sum(min(d["boarding"], sum(b["unit_id"] == u for b in wanted)) for u, d in demand.items())
            late = sum(b["past_target"] for b in wanted)
            recs.append(recommendation(
                f"Clean {plural(len(wanted), 'blocked bed')} first" + (" in the units patients are waiting for" if demand else ""),
                f"Ask housekeeping to start with {', '.join(b['bed_id'] for b in wanted[:8])}{' and others' if len(wanted) > 8 else ''}. {late} of them {'is' if late == 1 else 'are'} already past the cleaning target.",
                f"Returns up to {plural(len(wanted), 'bed')}" + (f", enough for {helped} of the waiting patients." if demand else " to use."), "High", "Housekeeping", "expedite_cleaning",
                {"bed_ids": [b["bed_id"] for b in wanted]}, ids(ready, "RDY-reasons") + ids(ready, "RDY-late") + [f"ED-{b['unit_id']}" for b in wanted if f"ED-{b['unit_id']}" in ids(data.get("ed_boarding_analysis_tool", []), "ED-")],
                ["POL-CLEAN", "POL-BED"]))
        conflict = [b["bed_id"] for b in blocked if b["block_type"] == "Record conflict"]
        if conflict:
            recs.append(recommendation(f"Check {plural(len(conflict), 'bed')} with records that disagree", f"{', '.join(conflict)} {'is' if len(conflict) == 1 else 'are'} marked Available but cleaning is still open. Ask a bed manager to confirm the real state.",
                                       f"May return {plural(len(conflict), 'bed')} without extra cleaning.", "Medium", "Bed Management", "verify_bed_records", {"bed_ids": conflict}, ids(ready, "RDY-reasons"), ["POL-BED"]))
        held = [b for b in blocked if b["block_type"] in ("Maintenance", "Isolation Hold") and (not demand or b["unit_id"] in demand)]
        if held:
            recs.append(recommendation(f"Get release times for {plural(len(held), 'bed')} under repair or on isolation hold", f"Ask Facilities and Infection Prevention for a release time for {', '.join(b['bed_id'] for b in held[:8])}.",
                                       "Shows how much capacity will return and when.", "Low", "Facilities", "review_blocked_beds", {"bed_ids": [b["bed_id"] for b in held]}, ids(ready, "RDY-reasons"), ["POL-BED", "POL-ISO"]))

    def _discharges(self, dis, demand, found, recs):
        for r in dis:
            d = r["data"]
            if not d["delayed_count"]:
                found.append(finding("No discharges are currently delayed.", *ids([r], "DIS-count")))
                continue
            top = d["by_reason"][0]
            found.append(finding(f"{plural(d['delayed_count'], 'discharge is', 'discharges are')} delayed, by {d['average_delay_hours']} hours on average. The most common recorded reason is {top['reason'].lower()} ({top['count']}).",
                                 *ids([r], "DIS-count"), *ids([r], "DIS-reasons")))
            useful = sum(x["unit_id"] in demand for x in d["delayed"])
            tasks = "; ".join(dict.fromkeys(x["pending_task"] for x in d["delayed"][:6]))
            recs.append(recommendation(
                f"Assign an owner to {plural(d['delayed_count'], 'delayed discharge')}", f"Open tasks: {tasks}. {d['over_escalation_limit']} of the delays {'is' if d['over_escalation_limit'] == 1 else 'are'} past the escalation limit. The clinical team still decides when each patient leaves.",
                f"Could free up to {plural(d['delayed_count'], 'bed')}" + (f", {useful} of them in units with waiting emergency patients." if demand else "."), "High" if d["over_escalation_limit"] else "Medium", "Patient Services",
                "escalate_discharges", {"discharge_plan_ids": [x["discharge_plan_id"] for x in d["delayed"]]}, ids([r], "DIS-"), ["POL-DISCH"]))

    def _surge(self, surge, found, recs):
        for r in surge:
            d = r["data"]
            found.insert(0, finding(f"With {d['admission_increase_pct']:g}% more emergency admissions, {d['total_demand']} patients will need a bed in the next {d['horizon_hours']} hours and about {d['total_supply']} beds will be available. "
                                    + (f"Because beds are not interchangeable between units, the shortfall is {plural(d['total_shortfall'], 'bed')}." if d["total_shortfall"] else "No unit is projected to run short."),
                                    *ids([r], "SUR-demand"), *ids([r], "SUR-short")))
            found.insert(1, finding(f"Conditions now ({d['level_reason']}) " + (f"meet Surge Level {d['current_surge_level']}." if d["current_surge_level"] else "are below Surge Level 1."), *ids([r], "SUR-level"), *ids([r], "SUR-reason")))
            if d["current_surge_level"] or d["total_shortfall"]:
                level = max(d["current_surge_level"], 1)
                recs.insert(0, recommendation(
                    f"Ask the Chief Operating Officer to confirm Surge Level {level}", "Under the surge policy, clean blocked beds first, review discharges every four hours and confirm the next shift's staffing."
                    + (" Level 2 also needs a review of non-urgent elective admissions by the theatre coordinator and consultants." if level == 2 else ""),
                    f"Prepares for a projected shortfall of {plural(d['total_shortfall'], 'bed')}.", "High", "Hospital-wide", "surge_review", {"level": level, "units": [u["unit_id"] for u in d["units"] if u["shortfall"]]},
                    ids([r], "SUR-"), ["POL-SURGE"]))
