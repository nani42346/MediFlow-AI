"""Theatre schedule tool: overlaps, short turnarounds and beds needed after surgery."""
from collections import Counter, defaultdict
from datetime import timedelta

from pydantic import Field
from sqlalchemy import select

from app.models import SurgicalSchedule
from app.services.policy_service import get_rules
from app.tools.base import ScopeArgs, ToolOutput, business_tool, plural, scoped_units, unit_label
from app.tools.bed_tools import bed_snapshot, summarise


class TheatreArgs(ScopeArgs):
    hours_ahead: int = Field(48, ge=1, le=120, description="Hours to look ahead")


@business_tool("theatre_schedule_tool", "Check theatre lists for overlaps, short turnarounds and beds needed after surgery.", TheatreArgs)
def theatre_schedule_tool(session, clock, a: TheatreArgs) -> ToolOutput:
    rules, ref = get_rules(session, "POL-THEATRE")
    units = scoped_units(session, a.hospital_id, a.unit_id)
    cases = session.scalars(select(SurgicalSchedule).where(SurgicalSchedule.required_unit.in_(units), SurgicalSchedule.status == "Scheduled", SurgicalSchedule.scheduled_start > clock,
                                                           SurgicalSchedule.scheduled_start <= clock + timedelta(hours=a.hours_ahead)).order_by(SurgicalSchedule.scheduled_start)).all()
    by_theatre, conflicts = defaultdict(list), []
    for c in cases:
        for prev in by_theatre[c.theatre_id]:
            gap = (c.scheduled_start - prev.scheduled_end).total_seconds() / 60
            if gap < rules["turnaround_minutes"]:
                conflicts.append({"theatre_id": c.theatre_id, "first": prev.surgery_id, "second": c.surgery_id, "type": "Overlap" if gap < 0 else "Short turnaround",
                                  "first_time": f"{prev.scheduled_start:%d %b %H:%M}-{prev.scheduled_end:%H:%M}", "second_time": f"{c.scheduled_start:%d %b %H:%M}-{c.scheduled_end:%H:%M}", "gap_minutes": round(gap)})
        by_theatre[c.theatre_id].append(c)
    beds, soon = bed_snapshot(session, clock, a.hospital_id), clock + timedelta(hours=rules["icu_confirm_hours"])
    need = Counter(c.required_unit for c in cases)
    first_day = Counter(c.required_unit for c in cases if c.scheduled_start <= soon)
    demand = [{"unit_id": k, "unit": unit_label(units[k]), "cases": v, "cases_next_24h": first_day[k], "ready_beds": summarise([b for b in beds if b["unit_id"] == k])["ready"]
               + sum(b["block_type"] == "Reserved" for b in beds if b["unit_id"] == k)} for k, v in need.most_common()]
    icu = [d for d in demand if units[d["unit_id"]].bed_type == "ICU" and d["cases_next_24h"] > d["ready_beds"]]
    out = ToolOutput({"hours_ahead": a.hours_ahead, "scheduled_cases": len(cases), "cases": [{"surgery_id": c.surgery_id, "theatre_id": c.theatre_id, "start": c.scheduled_start.isoformat(),
                      "end": c.scheduled_end.isoformat(), "procedure_category": c.procedure_category, "required_unit": c.required_unit} for c in cases], "conflicts": conflicts, "bed_demand": demand,
                      "icu_not_covered": icu, "policy": ref})
    out.add("THR-cases", f"{plural(len(cases), 'operation is', 'operations are')} scheduled in the next {a.hours_ahead} hours", len(cases), "surgical_schedules")
    out.add("THR-conflicts", f"{plural(len(conflicts), 'theatre conflict')} found" + (": " + "; ".join(f"{c['theatre_id']} {c['first_time']} and {c['second_time']}" for c in conflicts[:4]) if conflicts else ""),
            len(conflicts), "surgical_schedules")
    for d in icu:
        out.add(f"THR-{d['unit_id']}", f"{plural(d['cases_next_24h'], 'operation needs', 'operations need')} {d['unit']} within {rules['icu_confirm_hours']} hours, but {plural(d['ready_beds'], 'bed is', 'beds are')} ready",
                {"cases": d["cases_next_24h"], "ready": d["ready_beds"]}, "surgical_schedules, bed_status_logs")
    return out
