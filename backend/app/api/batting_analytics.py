from typing import Literal

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.batting_analytics import (
    BattingDismissalsResponse,
    BattingInningsEntry,
    BattingInningsTypeStatResponse,
    BattingOpponentStatResponse,
    BattingOverviewResponse,
    BattingPositionStatResponse,
    BattingSeasonStatResponse,
    BattingVenueStatResponse,
    DismissalType,
    InningsType,
)
from app.services import batting_analytics as service

router = APIRouter(tags=["Batting Analytics"])


@router.get("/players/{player_id}/batting/overview", response_model=BattingOverviewResponse)
def get_player_batting_overview(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    return service.get_batting_overview(db, player_id)


@router.get("/players/{player_id}/batting/seasons", response_model=list[BattingSeasonStatResponse])
def get_player_batting_seasons(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_batting_seasons(db, player_id, include_shortened=include_shortened)


@router.get("/players/{player_id}/batting/positions", response_model=list[BattingPositionStatResponse])
def get_player_batting_positions(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_batting_positions(db, player_id, include_shortened=include_shortened)


@router.get("/players/{player_id}/batting/dismissals", response_model=BattingDismissalsResponse)
def get_player_batting_dismissals(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_batting_dismissals(db, player_id, include_shortened=include_shortened)


@router.get("/players/{player_id}/batting/innings-type", response_model=list[BattingInningsTypeStatResponse])
def get_player_batting_innings_type(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_batting_innings_type(db, player_id, include_shortened=include_shortened)


@router.get("/players/{player_id}/batting/opponents", response_model=list[BattingOpponentStatResponse])
def get_player_batting_opponents(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_batting_opponents(db, player_id, include_shortened=include_shortened)


@router.get("/players/{player_id}/batting/venues", response_model=list[BattingVenueStatResponse])
def get_player_batting_venues(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_batting_venues(db, player_id, include_shortened=include_shortened)


@router.get("/players/{player_id}/batting/innings", response_model=list[BattingInningsEntry])
def get_player_batting_innings(
    response: Response,
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    skip: int = Query(default=0, ge=0, le=1000000),
    limit: int = Query(default=50, ge=1, le=200),
    sort: Literal["asc", "desc"] = Query(default="desc"),
    include_shortened: bool = Query(default=True),
    season: str | None = Query(default=None, min_length=4, max_length=7, pattern=r"^\d{4}(/\d{2})?$"),
    opponent: str | None = Query(default=None, min_length=1, max_length=200, pattern=r"\S"),
    venue: str | None = Query(default=None, min_length=1, max_length=200, pattern=r"\S"),
    innings_type: InningsType | None = Query(default=None),
    not_out: bool | None = Query(default=None),
    dismissal_type: DismissalType | None = Query(default=None),
    min_runs: int | None = Query(default=None, ge=0, le=500),
    db: Session = Depends(get_db),
):
    total, rows = service.get_batting_innings(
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
        not_out=not_out,
        dismissal_type=dismissal_type,
        min_runs=min_runs,
    )
    response.headers["X-Total-Count"] = str(total)
    return rows
