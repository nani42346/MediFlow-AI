"""Executive overview endpoints."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.services import dashboard_service as d
from app.services.database import get_db

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/overview")
def overview(hospital_id: str | None = None, unit_id: str | None = None, db: Session = Depends(get_db)):
    return d.overview(db, hospital_id, unit_id)


@router.get("/occupancy")
def occupancy(hospital_id: str | None = None, unit_id: str | None = None, days: int = Query(14, ge=2, le=60), db: Session = Depends(get_db)):
    return d.occupancy(db, days, hospital_id, unit_id)


@router.get("/patient-flow")
def patient_flow(hospital_id: str | None = None, unit_id: str | None = None, days: int = Query(14, ge=2, le=60), db: Session = Depends(get_db)):
    return d.patient_flow(db, days, hospital_id, unit_id)


@router.get("/staffing")
def staffing(hospital_id: str | None = None, unit_id: str | None = None, db: Session = Depends(get_db)):
    return d.staffing(db, hospital_id, unit_id)
