from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.venue import Venue
from app.schemas.venue import VenueResponse

router = APIRouter()


@router.get("/venues", response_model=list[VenueResponse])
def get_venues(
    skip: int = Query(default=0, ge=0, le=1000000),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    return (
        db.query(Venue)
        .order_by(Venue.venue_id.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/venues/{venue_id}", response_model=VenueResponse)
def get_venue(
    venue_id: int = Path(..., ge=1, le=2147483647),
    db: Session = Depends(get_db),
):
    venue = db.query(Venue).filter(Venue.venue_id == venue_id).first()

    if venue is None:
        raise HTTPException(
            status_code=404,
            detail="Venue not found",
        )

    return venue