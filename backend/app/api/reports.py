"""Report view and CSV export."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.services.database import get_db
from app.services.report_service import build_report, to_csv

router = APIRouter(prefix="/api/reports", tags=["Reports"])


def filters(date_from: date | None = None, date_to: date | None = None, intent: str | None = None, agent: str | None = None, status: str | None = None, department: str | None = None) -> dict:
    return {"date_from": date_from, "date_to": date_to, "intent": intent, "agent": agent, "status": status, "department": department}


@router.get("")
def report(f: dict = Depends(filters), db: Session = Depends(get_db)):
    return build_report(db, **f)


@router.get("/export")
def export(kind: Literal["investigations", "recommendations", "audit"] = "recommendations", f: dict = Depends(filters), db: Session = Depends(get_db)):
    name, text = to_csv(build_report(db, **f)[kind], kind)
    return Response("\ufeff" + text, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}"'})
