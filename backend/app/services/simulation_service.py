"""Optional simulation mode: moves the data clock forward and plays out simple hospital activity.

The CSV files are never changed. `reset` reloads them and undoes every simulated change.
"""
import random
import threading
from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (AdtEvent, Admission, AppState, BedStatusLog, DischargePlan, EdVisit, IsolationCleaning, Patient, ShiftRoster, SurgicalSchedule, Unit, WardCensus)
from app.services.action_service import finish_cleaning, next_id
from app.services.data_service import load_operational_data
from app.services.database import audit, get_clock, session_scope, set_state
from app.tools.bed_tools import bed_snapshot, summarise

SOURCE = "simulation"
REASONS = [("Awaiting transport", "Book patient transport"), ("Medication not ready", "Dispense take-home medication"), ("Awaiting specialist review", "Complete consultant review")]
ARRIVALS_PER_HOUR = {"H01": (1.6, 4.6), "H02": (0.7, 2.0)}      # night, day
MAX_HOURS = 60                                                  # the roster covers three days ahead
_lock = threading.Lock()


def status(session: Session) -> dict:
    clock = session.get(AppState, "clock")
    if not clock:
        return {"loaded": False, "ticks": 0, "data_clock": None, "dataset_as_of": None, "active": False}
    ticks = session.get(AppState, "simulation").value["ticks"]
    return {"loaded": True, "ticks": ticks, "active": ticks > 0, "data_clock": clock.value["now"], "dataset_as_of": clock.value["dataset_as_of"], "max_hours": MAX_HOURS}


def _set_bed(s: Session, bed_id: str, state: str, when: datetime, reason: str | None = None) -> None:
    s.add(BedStatusLog(status_id=next_id(s, "BST"), bed_id=bed_id, status=state, status_timestamp=when, blocked_reason=reason, cleaning_required=state == "Cleaning", maintenance_required=state == "Maintenance", source=SOURCE))


def _discharge(s, plan, when):
    adm = s.get(Admission, plan.admission_id)
    bed, plan.discharge_status, plan.estimated_discharge_time = adm.current_bed_id, "Completed", when
    adm.discharged_at, adm.current_bed_id = when, None
    s.add(AdtEvent(event_id=next_id(s, "ADT"), patient_id=adm.patient_id, admission_id=adm.admission_id, event_type="Discharge", from_unit=adm.current_unit_id, to_unit="DISCHARGED", bed_id=bed, event_timestamp=when, source=SOURCE))
    if bed:
        terminal = "-ISO-" in bed
        _set_bed(s, bed, "Cleaning", when, "Awaiting cleaning")
        s.add(IsolationCleaning(cleaning_id=next_id(s, "CLN"), bed_id=bed, cleaning_status="Pending", isolation_status="Terminal clean" if terminal else "Standard clean", cleaning_requested=when, estimated_ready_time=when + timedelta(hours=4 if terminal else 2), source=SOURCE))


def _admit(s, rng, patient_id, unit_id, bed_id, when, origin):
    adm = next_id(s, "ADM")
    s.add(Admission(admission_id=adm, patient_id=patient_id, source="Emergency" if origin.endswith("-ED") else "Elective", admitting_unit_id=unit_id, current_unit_id=unit_id, current_bed_id=bed_id, admitted_at=when))
    s.flush()
    s.add(AdtEvent(event_id=next_id(s, "ADT"), patient_id=patient_id, admission_id=adm, event_type="Admission", from_unit=origin, to_unit=unit_id, bed_id=bed_id, event_timestamp=when, source=SOURCE))
    s.add(DischargePlan(discharge_plan_id=next_id(s, "DPL"), patient_id=patient_id, admission_id=adm, unit_id=unit_id, expected_discharge_date=(when + timedelta(days=rng.randint(2, 6))).replace(hour=rng.randint(9, 16), minute=0), discharge_status="In Assessment"))
    _set_bed(s, bed_id, "Occupied", when)


def _advance_one_hour(s: Session, rng: random.Random) -> None:
    now = get_clock(s) + timedelta(hours=1)
    set_state(s, "clock", {**s.get(AppState, "clock").value, "now": now.isoformat()})
    s.flush()
    # Beds: finish cleaning, sometimes finish repairs and isolation holds.
    before = {b["bed_id"]: b for b in bed_snapshot(s, now)}
    for c in s.scalars(select(IsolationCleaning).where(IsolationCleaning.cleaning_status != "Completed")).all():
        if c.estimated_ready_time <= now:
            finish_cleaning(s, c.bed_id, now, SOURCE)
        elif c.cleaning_status == "Pending" and rng.random() < .6:
            c.cleaning_status, c.cleaning_start = "In Progress", now
    for b in before.values():
        if b["status"] == "Maintenance" and rng.random() < .03 or b["status"] == "Isolation Hold" and rng.random() < .12:
            _set_bed(s, b["bed_id"], "Available", now)
    # Discharges that are due either leave or become delayed. Escalated ones move faster.
    for p in s.scalars(select(DischargePlan).where(DischargePlan.discharge_status != "Completed", DischargePlan.expected_discharge_date <= now)).all():
        if p.discharge_status == "Delayed":
            if rng.random() < (.35 if p.escalated else .12):
                _discharge(s, p, now)
        elif rng.random() < .75:
            _discharge(s, p, now)
        else:
            p.discharge_status = "Delayed"
            p.delay_reason, p.pending_task = rng.choice(REASONS)
    s.flush()
    # Longest-waiting emergency patients take beds that are ready in the unit they need.
    ready = defaultdict(list)
    for b in bed_snapshot(s, now):
        if b["readiness"] == "Ready" and b["ward_type"] != "Emergency":
            ready[b["unit_id"]].append(b["bed_id"])
    for v in s.scalars(select(EdVisit).where(EdVisit.disposition == "Boarding").order_by(EdVisit.boarding_start)).all():
        if ready[v.target_unit]:
            _admit(s, rng, v.patient_id, v.target_unit, ready[v.target_unit].pop(), now, f"{v.hospital_id}-ED")
            v.disposition, v.boarding_end, v.departure_time = "Admitted", now, now
    _emergency_department(s, rng, now)
    _theatres_and_rosters(s, rng, now, ready)
    s.flush()
    _census(s, now)


def _emergency_department(s, rng, now):
    wards = defaultdict(list)
    for u in s.scalars(select(Unit).where(Unit.ward_type != "Emergency")):
        wards[u.hospital_id].append(u.unit_id)
    for v in s.scalars(select(EdVisit).where(EdVisit.disposition.in_(("Waiting", "In Treatment")))).all():
        if v.disposition == "Waiting":
            v.wait_duration_minutes = int((now - v.arrival_time).total_seconds() // 60)
            if rng.random() < .7:
                v.disposition = "In Treatment"
        elif rng.random() < .3:
            if rng.random() < .27:
                v.disposition, v.target_unit, v.boarding_start = "Boarding", rng.choice(wards[v.hospital_id]), now
            else:
                v.disposition, v.departure_time = "Discharged", now
    for hosp, (night, day) in ARRIVALS_PER_HOUR.items():
        rate = day if 8 <= now.hour <= 22 else night
        for _ in range(int(rate) + (rng.random() < rate % 1)):
            pid = next_id(s, "PAT")
            s.add(Patient(patient_id=pid, first_seen=now))
            s.flush()
            s.add(EdVisit(ed_visit_id=next_id(s, "EDV"), patient_id=pid, hospital_id=hosp, arrival_time=now - timedelta(minutes=rng.randint(0, 50)), triage_category=rng.choices([1, 2, 3, 4, 5], [2, 12, 38, 36, 12])[0], disposition="Waiting", wait_duration_minutes=0))
    s.flush()
    # ED bays follow the number of patients in treatment or boarding.
    snapshot = bed_snapshot(s, now)
    for hosp in wards:
        bays = [b for b in snapshot if b["unit_id"] == f"{hosp}-ED"]
        here = len(s.scalars(select(EdVisit.ed_visit_id).where(EdVisit.hospital_id == hosp, EdVisit.disposition.in_(("In Treatment", "Boarding")))).all())
        used, free = [b for b in bays if b["status"] == "Occupied"], [b for b in bays if b["readiness"] == "Ready"]
        for b in free[: max(0, here - len(used))]:
            _set_bed(s, b["bed_id"], "Occupied", now)
        for b in used[: max(0, len(used) - here)]:
            _set_bed(s, b["bed_id"], "Available", now)


def _theatres_and_rosters(s, rng, now, ready):
    reserved = defaultdict(list)
    for b in bed_snapshot(s, now):
        if b["status"] == "Reserved":
            reserved[b["unit_id"]].append(b["bed_id"])
    for c in s.scalars(select(SurgicalSchedule).where(SurgicalSchedule.status.in_(("Scheduled", "In Progress")), SurgicalSchedule.scheduled_start <= now)).all():
        if c.scheduled_end > now:
            c.status = "In Progress"
            continue
        c.status = "Completed"
        beds = reserved[c.required_unit] or ready[c.required_unit]
        if beds:
            _admit(s, rng, c.patient_id, c.required_unit, beds.pop(), now, "ELECTIVE")
    for r in s.scalars(select(ShiftRoster).where(ShiftRoster.roster_status.in_(("Scheduled", "On Duty")), ShiftRoster.start_time <= now)).all():
        r.roster_status = "Completed" if r.end_time <= now else "On Duty"
    for r in s.scalars(select(ShiftRoster).where(ShiftRoster.roster_status == "Scheduled", ShiftRoster.start_time > now, ShiftRoster.start_time <= now + timedelta(hours=9))).all():
        if rng.random() < .003:
            r.roster_status = "Sick Leave"


def _census(s, now):
    beds, by_unit = bed_snapshot(s, now), defaultdict(list)
    for b in beds:
        by_unit[b["unit_id"]].append(b)
    for uid, mine in by_unit.items():
        c = summarise(mine)
        row = s.scalar(select(WardCensus).where(WardCensus.unit_id == uid, WardCensus.census_date == now.date()))
        if not row:
            row = WardCensus(census_id=next_id(s, "CEN"), unit_id=uid, census_date=now.date())
            s.add(row)
        row.occupied_beds, row.total_operational_beds, row.available_beds, row.occupancy_rate = c["occupied"], c["operational_beds"], c["operational_beds"] - c["occupied"], c["occupancy_pct"]


def advance(hours: int, actor: str) -> dict:
    with _lock, session_scope() as s:
        ticks = status(s)["ticks"]
        if ticks + hours > MAX_HOURS:
            raise ValueError(f"The simulation can run {MAX_HOURS} hours past the dataset because the staff roster ends there. Reset it to continue.")
        for i in range(hours):
            _advance_one_hour(s, random.Random(1000 + ticks + i))       # the same steps give the same result after a reset
        set_state(s, "simulation", {"ticks": ticks + hours})
        audit(s, actor, "simulation_advanced", "simulation", "clock", f"Moved forward {hours} hour(s) to {get_clock(s):%d %b %Y %H:%M}")
        s.flush()
        return status(s)


def reset(actor: str) -> dict:
    with _lock, session_scope() as s:
        load_operational_data(s)
        audit(s, actor, "simulation_reset", "simulation", "clock", "Reloaded the original dataset")
        s.flush()
        return status(s)
