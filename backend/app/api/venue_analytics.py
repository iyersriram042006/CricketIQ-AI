from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.analytics import TopVenueResponse

router = APIRouter(prefix="/venue-analytics", tags=["Venue Analytics"])


@router.get("/top-venues", response_model=list[TopVenueResponse])
def top_venues(db: Session = Depends(get_db)):
    query = text("""
        SELECT
            COALESCE(va.canonical_name, m.venue) AS venue,
            COUNT(*) AS matches
        FROM matches m
        LEFT JOIN venue_aliases va ON va.original_name = m.venue
        GROUP BY COALESCE(va.canonical_name, m.venue)
        ORDER BY matches DESC, venue ASC
        LIMIT 10
    """)

    result = db.execute(query)

    return [dict(row._mapping) for row in result]