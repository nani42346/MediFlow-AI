"""Human approval gate."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Recommendation
from app.schemas.request import DecisionRequest
from app.schemas.response import DecisionResponse, RecommendationOut
from app.services.database import get_db
from app.services.investigation_service import REVIEWER_ROLES, DecisionError, decide

router = APIRouter(prefix="/api/approvals", tags=["Approvals"])


@router.get("", response_model=list[RecommendationOut])
def approvals(status: str | None = None, db: Session = Depends(get_db)):
    q = select(Recommendation).options(selectinload(Recommendation.approvals)).order_by(Recommendation.created_at.desc(), Recommendation.recommendation_id)
    return db.scalars(q.where(Recommendation.status == status) if status else q).all()


@router.get("/roles")
def roles():
    return {"can_decide": sorted(REVIEWER_ROLES), "view_only": ["Operations Analyst"], "note": "Demonstration roles. The sign-in page has no password."}


def _decide(recommendation_id: str, decision: str, body: DecisionRequest) -> dict:
    try:
        return decide(recommendation_id, decision, body.reviewer, body.reviewer_role, body.comments)
    except DecisionError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


@router.post("/{recommendation_id}/approve", response_model=DecisionResponse)
def approve(recommendation_id: str, body: DecisionRequest):
    return _decide(recommendation_id, "Approved", body)


@router.post("/{recommendation_id}/reject", response_model=DecisionResponse)
def reject(recommendation_id: str, body: DecisionRequest):
    return _decide(recommendation_id, "Rejected", body)


@router.post("/{recommendation_id}/revise", response_model=DecisionResponse)
def revise(recommendation_id: str, body: DecisionRequest):
    """Record the request and start a follow-up investigation that uses the reviewer's comment."""
    return _decide(recommendation_id, "Revision Requested", body)
