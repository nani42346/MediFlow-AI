"""Hospitals, beds, patient flow and staffing endpoints."""
from datetime import date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BedStatusLog, Hospital, ShiftRoster, Staff, StaffSkill, Unit
from app.services import dashboard_service as d
from app.services.database import get_clock, get_db
from app.tools.base import check_scope, unit_label
from app.tools.bed_tools import bed_snapshot, summarise

router = APIRouter(prefix="/api")


@router.get("/hospitals", tags=["Hospitals"])
def hospitals(db: Session = Depends(get_db)):
    units = db.scalars(select(Unit).order_by(Unit.unit_id)).all()
    return [{"hospital_id": h.hospital_id, "hospital_name": h.hospital_name, "units": [{"unit_id": u.unit_id, "unit_name": u.unit_name, "ward_type": u.ward_type} for u in units if u.hospital_id == h.hospital_id]}
            for h in db.scalars(select(Hospital).order_by(Hospital.hospital_id))]


# ---------------------------------------------------------------- beds
@router.get("/beds", tags=["Beds"])
def beds(hospital_id: str | None = None, unit_id: str | None = None, status: str | None = None, readiness: Literal["Ready", "Blocked", "Occupied"] | None = None, as_of: date | None = None, db: Session = Depends(get_db)):
    """Current beds, or the state at the end of an earlier day when `as_of` is given."""
    check_scope(db, hospital_id, unit_id)
    clock = get_clock(db)
    historic = as_of is not None and as_of < clock.date()
    if historic and as_of < clock.date() - timedelta(days=13):
        raise HTTPException(422, "Bed history is kept for 14 days.")
    rows = bed_snapshot(db, datetime.combine(as_of, time(23, 59)) if historic else clock, hospital_id, unit_id)
    if historic:        # open cleaning records describe now, not that day, so use the status log alone
        for b in rows:
            if b["status"] == "Unknown":
                b.update(readiness="No history", block_type=None)
                continue
            b["readiness"] = "Occupied" if b["status"] == "Occupied" else "Ready" if b["status"] == "Available" else "Blocked"
            b["block_type"] = b["status"] if b["readiness"] == "Blocked" else None
            b.update(cleaning_status="Pending" if b["status"] == "Cleaning" else "Not required", estimated_ready_time=None, vacated_hours=None)
    known = [b for b in rows if b["readiness"] != "No history"]
    summary = summarise(known)
    summary["no_history"] = len(rows) - len(known)
    summary["isolation_beds"] = sum(b["ward_type"] == "Isolation" for b in rows)
    summary["isolation_capable"] = sum(b["isolation_capable"] for b in rows)
    rows = [b for b in rows if (not status or b["status"] == status) and (not readiness or b["readiness"] == readiness)]
    return {"as_of": (as_of.isoformat() if historic else clock.isoformat()), "historic": historic, "summary": summary, "count": len(rows), "beds": rows}


@router.get("/beds/readiness", tags=["Beds"])
def readiness(hospital_id: str | None = None, unit_id: str | None = None, db: Session = Depends(get_db)):
    return d.tool_data("bed_readiness_tool", hospital_id=hospital_id, unit_id=unit_id) | {"turnaround": d.turnaround(db, hospital_id, unit_id)}


@router.get("/beds/occupancy", tags=["Beds"])
def bed_occupancy(hospital_id: str | None = None, unit_id: str | None = None):
    return d.tool_data("occupancy_analysis_tool", hospital_id=hospital_id, unit_id=unit_id)


@router.get("/beds/{bed_id}", tags=["Beds"])
def bed_detail(bed_id: str, db: Session = Depends(get_db)):
    clock = get_clock(db)
    bed = next((b for b in bed_snapshot(db, clock) if b["bed_id"] == bed_id), None)
    if not bed:
        raise HTTPException(404, f"Bed {bed_id} was not found.")
    logs = db.scalars(select(BedStatusLog).where(BedStatusLog.bed_id == bed_id, BedStatusLog.status_timestamp <= clock).order_by(BedStatusLog.status_timestamp.desc(), BedStatusLog.status_id.desc()).limit(15))
    return bed | {"history": [{"status": x.status, "at": x.status_timestamp.isoformat(), "reason": x.blocked_reason, "source": x.source} for x in logs]}


# ---------------------------------------------------------------- patient flow
@router.get("/patient-flow/ed", tags=["Patient Flow"])
def ed(hospital_id: str | None = None, unit_id: str | None = None, db: Session = Depends(get_db)):
    return d.tool_data("ed_boarding_analysis_tool", hospital_id=hospital_id, unit_id=unit_id) | {"bottlenecks": d.bottlenecks(db, hospital_id, unit_id)}


@router.get("/patient-flow/discharges", tags=["Patient Flow"])
def discharges(hospital_id: str | None = None, unit_id: str | None = None):
    return d.tool_data("discharge_delay_tool", hospital_id=hospital_id, unit_id=unit_id)


@router.get("/patient-flow/admissions", tags=["Patient Flow"])
def admissions(hospital_id: str | None = None, unit_id: str | None = None, days: int = Query(14, ge=1, le=60)):
    return d.tool_data("patient_movement_tool", hospital_id=hospital_id, unit_id=unit_id, days=days)


# ---------------------------------------------------------------- staffing
@router.get("/staff", tags=["Staffing"])
def staff(hospital_id: str | None = None, unit_id: str | None = None, designation: str | None = None, db: Session = Depends(get_db)):
    q = select(Staff).order_by(Staff.staff_id)
    for column, value in ((Staff.hospital_id, hospital_id), (Staff.home_unit_id, unit_id), (Staff.designation, designation)):
        if value:
            q = q.where(column == value)
    skills: dict[str, list] = {}
    for k in db.scalars(select(StaffSkill)):
        skills.setdefault(k.staff_id, []).append({"skill": k.clinical_skill, "level": k.qualification_level, "certification": k.certification_status})
    return [{"staff_id": s.staff_id, "staff_name": s.staff_name, "designation": s.designation, "department": s.department, "hospital_id": s.hospital_id, "home_unit_id": s.home_unit_id,
             "employment_status": s.employment_status, "employment_type": s.employment_type, "skills": skills.get(s.staff_id, [])} for s in db.scalars(q)]


@router.get("/staff/duty", tags=["Staffing"])
def staff_duty(hospital_id: str | None = None, unit_id: str | None = None, db: Session = Depends(get_db)):
    """Staff list with each person's current or next duty time."""
    check_scope(db, hospital_id, unit_id)
    return d.duty_list(db, hospital_id, unit_id)


@router.get("/staff/rosters", tags=["Staffing"])
def rosters(hospital_id: str | None = None, unit_id: str | None = None, shift_date: date | None = None, shift_type: Literal["Morning", "Evening", "Night"] | None = None, db: Session = Depends(get_db)):
    clock = get_clock(db)
    units = {u.unit_id: u for u in db.scalars(select(Unit)) if (not hospital_id or u.hospital_id == hospital_id) and (not unit_id or u.unit_id == unit_id)}
    q = select(ShiftRoster, Staff).join(Staff).where(ShiftRoster.shift_date == (shift_date or clock.date()), ShiftRoster.unit_id.in_(units)).order_by(ShiftRoster.start_time, ShiftRoster.unit_id, Staff.staff_name)
    if shift_type:
        q = q.where(ShiftRoster.shift_type == shift_type)
    skills: dict[str, list] = {}
    for k in db.scalars(select(StaffSkill)):
        skills.setdefault(k.staff_id, []).append(f"{k.clinical_skill} ({k.certification_status})")
    return {"date": (shift_date or clock.date()).isoformat(), "rows": [
        {"roster_id": r.roster_id, "staff_id": s.staff_id, "staff_name": s.staff_name, "designation": s.designation, "unit": unit_label(units[r.unit_id]), "shift_type": r.shift_type, "start_time": r.start_time.isoformat(),
         "end_time": r.end_time.isoformat(), "roster_status": r.roster_status, "is_overtime": r.is_overtime, "skills": skills.get(s.staff_id, [])} for r, s in db.execute(q)]}


@router.get("/staff/shortages", tags=["Staffing"])
def shortages(hospital_id: str | None = None, unit_id: str | None = None, shift: Literal["next", "current"] = "next"):
    return d.tool_data("staff_roster_skill_tool", hospital_id=hospital_id, unit_id=unit_id, shift=shift)


@router.get("/staff/budget", tags=["Staffing"])
def budget(hospital_id: str | None = None, unit_id: str | None = None, db: Session = Depends(get_db)):
    return d.budget(db, hospital_id, unit_id)
