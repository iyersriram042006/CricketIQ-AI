from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.wicket import Wicket
from app.schemas.wicket import WicketResponse

router = APIRouter()


@router.get("/wickets", response_model=list[WicketResponse])
def get_wickets(
    skip: int = Query(default=0, ge=0, le=1000000),
    limit: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    return (
        db.query(Wicket)
        .order_by(Wicket.wicket_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/wickets/{wicket_id}", response_model=WicketResponse)
def get_wicket(
    wicket_id: int = Path(..., ge=1, le=2147483647),
    db: Session = Depends(get_db),
):
    wicket = (
        db.query(Wicket)
        .filter(Wicket.wicket_id == wicket_id)
        .first()
    )

    if wicket is None:
        raise HTTPException(
            status_code=404,
            detail="Wicket not found",
        )

    return wicket