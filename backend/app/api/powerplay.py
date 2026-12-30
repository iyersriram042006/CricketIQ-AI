from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.core.validation import ensure_match_exists
from app.db.database import get_db
from app.models.powerplay import Powerplay
from app.schemas.powerplay import PowerplayResponse

router = APIRouter()


@router.get("/powerplays", response_model=list[PowerplayResponse])
def get_powerplays(
    skip: int = Query(default=0, ge=0, le=1000000),
    limit: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    return (
        db.query(Powerplay)
        .order_by(
            Powerplay.match_id.asc(),
            Powerplay.innings_number.asc(),
            Powerplay.from_over.asc(),
            Powerplay.powerplay_id.asc(),
        )
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/powerplays/{match_id}", response_model=list[PowerplayResponse])
def get_match_powerplays(
    match_id: int = Path(..., ge=1, le=2147483647),
    db: Session = Depends(get_db),
):
    ensure_match_exists(db, match_id)

    return (
        db.query(Powerplay)
        .filter(Powerplay.match_id == match_id)
        .order_by(
            Powerplay.innings_number.asc(),
            Powerplay.from_over.asc(),
            Powerplay.powerplay_id.asc(),
        )
        .all()
    )