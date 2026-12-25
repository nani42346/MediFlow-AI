"""Staffing tools: roster and skill checks, safe cover candidates and cost estimates."""
import math
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Literal

from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import ShiftRoster, Staff, StaffingBudget, StaffSkill, Unit
from app.services.policy_service import get_rules
from app.tools.base import ScopeArgs, ToolInputError, ToolOutput, business_tool, plural, scoped_units, unit_label
from app.tools.bed_tools import bed_snapshot

NURSE_TITLES = ("Registered Nurse", "Senior Nurse")
NOT_WORKING = ("Sick Leave", "On Leave", "Cancelled", "Requested")
NURSING_SKILLS = ("ICU Nursing", "Emergency Nursing", "General Nursing", "Surgical Nursing", "Isolation Care")


class ShiftArgs(ScopeArgs):
    shift: Literal["next", "current"] = Field("next", description="Which shift to check")


def shift_window(session: Session, clock: datetime, shift: str) -> tuple[datetime, datetime, str]:
    q = select(ShiftRoster.start_time, ShiftRoster.end_time, ShiftRoster.shift_type)
    if shift == "next":
        q = q.where(ShiftRoster.start_time > clock).order_by(ShiftRoster.start_time)
    else:
        q = q.where(ShiftRoster.start_time <= clock, ShiftRoster.end_time > clock).order_by(ShiftRoster.start_time.desc())
    row = session.execute(q.limit(1)).first()
    if not row:
        raise ToolInputError(f"There is no roster for the {shift} shift. Reset the simulation or load newer data.")
    return row[0], row[1], row[2]


def money(amount: float) -> str:
    return f"{get_settings().currency} {amount:,.0f}"


class RosterBook:
    """Rosters, skills and staff loaded once, with the working-hours checks on top."""

    def __init__(self, session: Session, clock: datetime, start: datetime, end: datetime):
        self.start, self.end = start, end
        self.staffing_rules, self.staffing_ref = get_rules(session, "POL-STAFF")
        self.hours_rules, self.hours_ref = get_rules(session, "POL-HOURS")
        self.staff = {s.staff_id: s for s in session.scalars(select(Staff))}
        self.skills = defaultdict(dict)
        for k in session.scalars(select(StaffSkill)):
            self.skills[k.staff_id][k.clinical_skill] = k
        self.on_shift, self.worked = defaultdict(list), defaultdict(list)
        window = select(ShiftRoster).where(ShiftRoster.start_time > start - timedelta(days=8), ShiftRoster.start_time < end + timedelta(days=2))
        for r in session.scalars(window):
            if r.start_time == start:
                self.on_shift[r.unit_id].append(r)
            if r.roster_status not in NOT_WORKING:
                self.worked[r.staff_id].append(r)
        # Anyone currently marked sick or on leave may not be contacted for cover.
        self.unavailable = set(session.scalars(select(ShiftRoster.staff_id).where(
            ShiftRoster.roster_status.in_(("Sick Leave", "On Leave")), ShiftRoster.start_time >= clock - timedelta(hours=24), ShiftRoster.start_time <= end)))

    def required_skill(self, unit: Unit) -> str | None:
        return self.staffing_rules["required_skill"].get(unit.bed_type)

    def is_qualified(self, staff_id: str, unit: Unit) -> bool:
        needed, valid = self.required_skill(unit), self.staffing_rules["valid_certification"]
        held = [n for n, k in self.skills[staff_id].items() if k.certification_status == valid]
        return needed in held if needed else any(n in NURSING_SKILLS for n in held)

    def weekly_hours(self, staff_id: str) -> float:
        """Hours already rostered in the 7 days that end when this shift ends."""
        since = self.end - timedelta(days=7)
        return sum((r.end_time - r.start_time).total_seconds() / 3600 for r in self.worked[staff_id] if since < r.end_time <= self.end)

    def check_cover(self, staff_id: str, unit: Unit) -> str | None:
        """None when this person may be asked to cover the shift, otherwise the reason they may not."""
        person = self.staff.get(staff_id)
        if not person or person.designation not in NURSE_TITLES:
            return "Not a nurse"
        if person.employment_status != "Active":
            return "Not active"
        if not self.is_qualified(staff_id, unit):
            return "No valid certification"
        if staff_id in self.unavailable:
            return "Sick or on leave"
        rest = timedelta(hours=self.hours_rules["min_rest_hours"])
        for r in self.worked[staff_id]:
            if r.start_time < self.end and r.end_time > self.start:
                return "Already on this shift"
            if r.end_time <= self.start and self.start - r.end_time < rest or r.start_time >= self.end and r.start_time - self.end < rest:
                return "Not enough rest"
        if self.weekly_hours(staff_id) + (self.end - self.start).total_seconds() / 3600 > self.hours_rules["max_weekly_hours"]:
            return "Weekly hours limit"
        return None

    def candidates(self, unit: Unit) -> tuple[list[dict], dict]:
        """Qualified nurses from the same hospital who may be asked, cheapest first, plus why others were ruled out."""
        ok, excluded = [], Counter()
        for sid, p in self.staff.items():
            if p.hospital_id != unit.hospital_id or p.designation not in NURSE_TITLES or not self.is_qualified(sid, unit):
                continue
            if not self.required_skill(unit) and p.home_unit_id != unit.unit_id:
                continue        # general wards look at their own team first
            reason = self.check_cover(sid, unit)
            if reason:
                excluded[reason] += 1
                continue
            hours, shift = self.weekly_hours(sid), (self.end - self.start).total_seconds() / 3600
            ok.append({"staff_id": sid, "staff_name": p.staff_name, "home_unit": p.home_unit_id, "hourly_rate": p.hourly_rate, "weekly_hours": hours,
                       "overtime": hours + shift > self.hours_rules["overtime_after_weekly_hours"]})
        return sorted(ok, key=lambda c: (c["overtime"], c["hourly_rate"], c["staff_id"])), dict(excluded)


def staffing_position(session: Session, clock: datetime, hospital_id=None, unit_id=None, shift="next") -> tuple[list[dict], RosterBook]:
    start, end, label = shift_window(session, clock, shift)
    book, rows = RosterBook(session, clock, start, end), []
    occupied = Counter(b["unit_id"] for b in bed_snapshot(session, clock, hospital_id, unit_id) if b["status"] == "Occupied")
    for uid, unit in scoped_units(session, hospital_id, unit_id).items():
        ratio = book.staffing_rules["patients_per_nurse"][unit.bed_type]
        nurses = [r for r in book.on_shift[uid] if book.staff[r.staff_id].designation in NURSE_TITLES and r.roster_status != "Requested"]
        working = [r for r in nurses if r.roster_status not in NOT_WORKING]
        qualified = [r for r in working if book.is_qualified(r.staff_id, unit)]
        required = math.ceil(occupied[uid] / ratio)
        rows.append({"unit_id": uid, "unit": unit_label(unit), "hospital_id": unit.hospital_id, "bed_type": unit.bed_type, "shift": label, "shift_start": start.isoformat(),
                     "patients": occupied[uid], "patients_per_nurse": ratio, "required": required, "rostered": len(nurses), "absent": len(nurses) - len(working),
                     "not_qualified": [{"staff_id": r.staff_id, "staff_name": book.staff[r.staff_id].staff_name} for r in working if r not in qualified],
                     "available_qualified": len(qualified), "gap": max(0, required - len(qualified)), "required_skill": book.required_skill(unit)})
    return rows, book


@business_tool("staff_roster_skill_tool", "Check rostered nurses, absences, valid qualifications, staffing gaps and who could safely cover.", ShiftArgs)
def staff_roster_skill_tool(session, clock, a: ShiftArgs) -> ToolOutput:
    rows, book = staffing_position(session, clock, a.hospital_id, a.unit_id, a.shift)
    units = scoped_units(session, a.hospital_id, a.unit_id)
    for r in rows:
        r["cover_candidates"], r["excluded_candidates"] = book.candidates(units[r["unit_id"]]) if r["gap"] else ([], {})
    short = sorted([r for r in rows if r["gap"]], key=lambda r: -r["gap"])
    first = rows[0]
    out = ToolOutput({"shift": first["shift"], "shift_start": first["shift_start"], "units": rows, "total_required": sum(r["required"] for r in rows),
                      "total_available_qualified": sum(r["available_qualified"] for r in rows), "total_gap": sum(r["gap"] for r in rows),
                      "units_short": [r["unit_id"] for r in short], "policies": [book.staffing_ref, book.hours_ref]})
    when = f"{first['shift']} shift starting {datetime.fromisoformat(first['shift_start']):%d %b %H:%M}"
    if len(rows) > 2:
        out.add("STF-total", f"For the {when}, {out.data['total_required']} nurses are required and {out.data['total_available_qualified']} qualified nurses are available",
                {"required": out.data["total_required"], "available": out.data["total_available_qualified"]}, "shift_rosters, staff_skills, bed_status_logs")
    for r in (short[:6] if len(rows) > 2 else rows):
        skill = "ICU-qualified nurses" if r["required_skill"] == "ICU Nursing" else "qualified nurses"
        gap = f"a gap of {r['gap']}" if r["gap"] else "no gap"
        out.add(f"STF-{r['unit_id']}", f"{r['unit']}, {when}: {r['patients']} patients need {r['required']} {skill}; {r['available_qualified']} available, {gap}",
                {"required": r["required"], "available": r["available_qualified"], "gap": r["gap"]}, "shift_rosters, staff_skills, bed_status_logs")
        if r["absent"] or r["not_qualified"]:
            out.add(f"STF-absent-{r['unit_id']}", f"{r['unit']}: {r['rostered']} nurses rostered, {r['absent']} absent, {len(r['not_qualified'])} without a valid certification",
                    {"absent": r["absent"], "not_qualified": len(r["not_qualified"])}, "shift_rosters, staff_skills")
        if r["gap"]:
            why = ", ".join(f"{k.lower()} ({v})" for k, v in r["excluded_candidates"].items()) or "none"
            out.add(f"STF-cover-{r['unit_id']}", f"{r['unit']}: {plural(len(r['cover_candidates']), 'qualified nurse')} may be asked to cover. Ruled out: {why}",
                    len(r["cover_candidates"]), "staff, staff_skills, shift_rosters")
    for r in rows:
        if r["not_qualified"]:
            out.warnings.append(f"{r['unit']}: {', '.join(n['staff_name'] for n in r['not_qualified'])} rostered without a valid certification and not counted.")
    if not short:
        out.add("STF-none", f"No nurse staffing gap was found for the {when}", 0, "shift_rosters, staff_skills")
    return out


class CostArgs(ShiftArgs):
    extra_nurses: int | None = Field(None, ge=1, le=20, description="Nurses to add. Empty uses the calculated staffing gap.")


@business_tool("staffing_cost_estimator_tool", "Estimate the cost of covering staffing gaps and check it against the unit budgets.", CostArgs)
def staffing_cost_estimator_tool(session, clock, a: CostArgs) -> ToolOutput:
    if a.extra_nurses and not a.unit_id:
        raise ToolInputError("Choose a unit when you specify a number of extra nurses.")
    rules, ref = get_rules(session, "POL-BUDGET")
    rows, book = staffing_position(session, clock, a.hospital_id, a.unit_id, a.shift)
    units, month = scoped_units(session, a.hospital_id, a.unit_id), clock.strftime("%Y-%m")
    budgets = {b.unit_id: b for b in session.scalars(select(StaffingBudget).where(StaffingBudget.month == month))}
    hours, plans, out = (book.end - book.start).total_seconds() / 3600, [], ToolOutput({})
    taken = set()       # one nurse can only cover one unit; units that need a special skill choose first
    for r in sorted(rows, key=lambda r: r["required_skill"] is None):
        need, unit = a.extra_nurses or r["gap"], units[r["unit_id"]]
        if not need:
            continue
        chosen = [c for c in book.candidates(unit)[0] if c["staff_id"] not in taken][:need]
        taken |= {c["staff_id"] for c in chosen}
        agency = need - len(chosen)
        nurse_rate = session.scalar(select(func.avg(Staff.hourly_rate)).where(Staff.home_unit_id == unit.unit_id, Staff.designation.in_(NURSE_TITLES)))
        overtime = sum(c["hourly_rate"] * hours * rules["overtime_multiplier"] for c in chosen if c["overtime"])
        normal = sum(c["hourly_rate"] * hours for c in chosen if not c["overtime"])
        agency_cost, b = agency * nurse_rate * hours * rules["agency_multiplier"], budgets.get(unit.unit_id)
        total = round(normal + overtime + agency_cost)
        plan = {"unit_id": unit.unit_id, "unit": r["unit"], "nurses_needed": need, "internal": chosen, "agency_nurses": agency, "normal_cost": round(normal), "overtime_cost": round(overtime),
                "agency_cost": round(agency_cost), "total_cost": total, "needs_finance_approval": total > rules["finance_approval_above"]}
        if b:
            left_ot = b.overtime_budget - b.overtime_spent
            plan.update(remaining_budget=b.remaining_budget, remaining_overtime_budget=left_ot, within_budget=normal + agency_cost <= b.remaining_budget and overtime <= left_ot)
            plan["needs_finance_approval"] |= not plan["within_budget"]
            out.add(f"COST-budget-{unit.unit_id}", f"{r['unit']} has {money(b.remaining_budget)} of its {month} staffing budget and {money(left_ot)} of its overtime budget left",
                    {"remaining": b.remaining_budget, "overtime_remaining": left_ot}, "staffing_budgets")
        else:
            plan.update(remaining_budget=None, remaining_overtime_budget=None, within_budget=None, needs_finance_approval=True)
            out.warnings.append(f"No {month} budget record was found for {r['unit']}.")
        out.add(f"COST-{unit.unit_id}", f"Covering {plural(need, 'nurse')} in {r['unit']} is estimated at {money(total)}: {len(chosen)} internal and {agency} agency, "
                + ("within budget" if plan["within_budget"] else "over the remaining budget" if b else "budget unknown"), total, "staff, staffing_budgets, policies")
        plans.append(plan)
    total = sum(p["total_cost"] for p in plans)
    out.data = {"currency": get_settings().currency, "month": month, "shift": rows[0]["shift"], "hours_per_shift": hours, "plans": plans, "total_cost": total,
                "over_budget_units": [p["unit_id"] for p in plans if p["within_budget"] is False], "rates": rules, "policy": ref}
    if len(plans) > 1:
        out.add("COST-total", f"Covering all gaps on this shift is estimated at {money(total)}", total, "staff, staffing_budgets")
    if not plans:
        out.add("COST-none", "No extra staffing is needed for this shift, so there is no added cost", 0, "shift_rosters")
    return out
