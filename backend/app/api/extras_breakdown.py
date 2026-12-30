from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.core.validation import ensure_match_exists
from app.db.database import get_db
from app.models.extras_breakdown import ExtrasBreakdown
from app.schemas.extras_breakdown import ExtrasBreakdownResponse

router = APIRouter()


@router.get("/extras-breakdown", response_model=list[ExtrasBreakdownResponse])
def get_extras(
    skip: int = Query(default=0, ge=0, le=1000000),
    limit: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    return (
        db.query(ExtrasBreakdown)
        .order_by(ExtrasBreakdown.extra_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/extras-breakdown/{match_id}", response_model=list[ExtrasBreakdownResponse])
def get_match_extras(
    match_id: int = Path(..., ge=1, le=2147483647),
    db: Session = Depends(get_db),
):
    ensure_match_exists(db, match_id)

    return (
        db.query(ExtrasBreakdown)
        .filter(ExtrasBreakdown.match_id == match_id)
        .order_by(ExtrasBreakdown.extra_id.asc())
        .all()
    )