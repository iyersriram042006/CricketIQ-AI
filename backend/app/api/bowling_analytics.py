from typing import Literal

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.bowling_analytics import (
    BowlingBestPerformanceEntry,
    BowlingDisciplineResponse,
    BowlingInningsEntry,
    BowlingInningsType,
    BowlingInningsTypeStatResponse,
    BowlingOpponentStatResponse,
    BowlingOverviewResponse,
    BowlingSeasonStatResponse,
    BowlingVenueStatResponse,
    BowlingWicketTypesResponse,
)
from app.services import bowling_analytics as service

router = APIRouter(tags=["Bowling Analytics"])


@router.get("/players/{player_id}/bowling/overview", response_model=BowlingOverviewResponse)
def get_player_bowling_overview(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    return service.get_bowling_overview(db, player_id)


@router.get("/players/{player_id}/bowling/seasons", response_model=list[BowlingSeasonStatResponse])
def get_player_bowling_seasons(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_bowling_seasons(db, player_id, include_shortened=include_shortened)


@router.get("/players/{player_id}/bowling/opponents", response_model=list[BowlingOpponentStatResponse])
def get_player_bowling_opponents(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_bowling_opponents(db, player_id, include_shortened=include_shortened)


@router.get("/players/{player_id}/bowling/venues", response_model=list[BowlingVenueStatResponse])
def get_player_bowling_venues(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_bowling_venues(db, player_id, include_shortened=include_shortened)


@router.get("/players/{player_id}/bowling/innings-type", response_model=list[BowlingInningsTypeStatResponse])
def get_player_bowling_innings_type(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_bowling_innings_type(db, player_id, include_shortened=include_shortened)


@router.get("/players/{player_id}/bowling/wicket-types", response_model=BowlingWicketTypesResponse)
def get_player_bowling_wicket_types(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_bowling_wicket_types(db, player_id, include_shortened=include_shortened)


@router.get("/players/{player_id}/bowling/discipline", response_model=BowlingDisciplineResponse)
def get_player_bowling_discipline(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_bowling_discipline(db, player_id, include_shortened=include_shortened)


@router.get(
    "/players/{player_id}/bowling/best-performances",
    response_model=list[BowlingBestPerformanceEntry],
)
def get_player_bowling_best_performances(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    limit: int = Query(default=10, ge=1, le=50),
    season: str | None = Query(default=None, min_length=4, max_length=7, pattern=r"^\d{4}(/\d{2})?$"),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_bowling_best_performances(
        db,
        player_id,
        limit=limit,
        season=season,
        include_shortened=include_shortened,
    )


@router.get("/players/{player_id}/bowling/innings", response_model=list[BowlingInningsEntry])
def get_player_bowling_innings(
    response: Response,
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    skip: int = Query(default=0, ge=0, le=1000000),
    limit: int = Query(default=50, ge=1, le=200),
    sort: Literal["asc", "desc"] = Query(default="desc"),
    include_shortened: bool = Query(default=True),
    season: str | None = Query(default=None, min_length=4, max_length=7, pattern=r"^\d{4}(/\d{2})?$"),
    opponent: str | None = Query(default=None, min_length=1, max_length=200, pattern=r"\S"),
    venue: str | None = Query(default=None, min_length=1, max_length=200, pattern=r"\S"),
    innings_type: BowlingInningsType | None = Query(default=None),
    min_wickets: int | None = Query(default=None, ge=0, le=10),
    db: Session = Depends(get_db),
):
    total, rows = service.get_bowling_innings(
        db,
        player_id,
        skip=skip,
        limit=limit,
        sort=sort,
        include_shortened=include_shortened,
        season=season,
        opponent=opponent,
        venue=venue,
        innings_type=innings_type,
        min_wickets=min_wickets,
    )
    response.headers["X-Total-Count"] = str(total)
    return rows
