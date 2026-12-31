from typing import Literal

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.fielding_analytics import (
    FieldingAttribution,
    FieldingDismissalTypesResponse,
    FieldingMatchEntry,
    FieldingOpponentStatResponse,
    FieldingOverviewResponse,
    FieldingSeasonStatResponse,
    FieldingVenueStatResponse,
)
from app.services import fielding_analytics as service

router = APIRouter(tags=["Fielding Analytics"])


@router.get("/players/{player_id}/fielding/overview", response_model=FieldingOverviewResponse)
def get_player_fielding_overview(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    return service.get_fielding_overview(db, player_id)


@router.get("/players/{player_id}/fielding/seasons", response_model=list[FieldingSeasonStatResponse])
def get_player_fielding_seasons(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_fielding_seasons(db, player_id, include_shortened=include_shortened)


@router.get("/players/{player_id}/fielding/opponents", response_model=list[FieldingOpponentStatResponse])
def get_player_fielding_opponents(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_fielding_opponents(db, player_id, include_shortened=include_shortened)


@router.get("/players/{player_id}/fielding/venues", response_model=list[FieldingVenueStatResponse])
def get_player_fielding_venues(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_fielding_venues(db, player_id, include_shortened=include_shortened)


@router.get(
    "/players/{player_id}/fielding/dismissal-types",
    response_model=FieldingDismissalTypesResponse,
)
def get_player_fielding_dismissal_types(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_fielding_dismissal_types(db, player_id, include_shortened=include_shortened)


@router.get("/players/{player_id}/fielding/matches", response_model=list[FieldingMatchEntry])
def get_player_fielding_matches(
    response: Response,
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    skip: int = Query(default=0, ge=0, le=1000000),
    limit: int = Query(default=50, ge=1, le=200),
    sort: Literal["asc", "desc"] = Query(default="desc"),
    include_shortened: bool = Query(default=True),
    season: str | None = Query(default=None, min_length=4, max_length=7, pattern=r"^\d{4}(/\d{2})?$"),
    opponent: str | None = Query(default=None, min_length=1, max_length=200, pattern=r"\S"),
    venue: str | None = Query(default=None, min_length=1, max_length=200, pattern=r"\S"),
    attribution: FieldingAttribution | None = Query(default=None),
    min_involvements: int | None = Query(default=None, ge=1, le=20),
    db: Session = Depends(get_db),
):
    total, rows = service.get_fielding_matches(
        db,
        player_id,
        skip=skip,
        limit=limit,
        sort=sort,
        include_shortened=include_shortened,
        season=season,
        opponent=opponent,
        venue=venue,
        attribution=attribution,
        min_involvements=min_involvements,
    )
    response.headers["X-Total-Count"] = str(total)
    return rows
