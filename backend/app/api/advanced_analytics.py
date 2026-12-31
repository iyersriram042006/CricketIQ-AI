from typing import Literal

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.advanced_analytics import (
    BattingConsistencyResponse,
    BattingFormEntry,
    BattingMatchupSort,
    BattingPhasesResponse,
    BowlingConsistencyResponse,
    BowlingFormEntry,
    BowlingMatchupSort,
    BowlingPhasesResponse,
    MatchupEntry,
)
from app.services import advanced_analytics as service

router = APIRouter(tags=["Advanced Player Analytics"])


@router.get("/players/{player_id}/batting/matchups", response_model=list[MatchupEntry])
def get_player_batting_matchups(
    response: Response,
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    skip: int = Query(default=0, ge=0, le=1000000),
    limit: int = Query(default=50, ge=1, le=200),
    min_balls: int = Query(default=0, ge=0, le=1000),
    season: str | None = Query(default=None, min_length=4, max_length=7, pattern=r"^\d{4}(/\d{2})?$"),
    opponent_id: str | None = Query(default=None, min_length=1, max_length=64, pattern=r"\S"),
    sort: BattingMatchupSort = Query(default="runs"),
    order: Literal["asc", "desc"] = Query(default="desc"),
    db: Session = Depends(get_db),
):
    total, rows = service.get_batting_matchups(
        db,
        player_id,
        skip=skip,
        limit=limit,
        min_balls=min_balls,
        season=season,
        opponent_id=opponent_id,
        sort=sort,
        order=order,
    )
    response.headers["X-Total-Count"] = str(total)
    return rows


@router.get("/players/{player_id}/bowling/matchups", response_model=list[MatchupEntry])
def get_player_bowling_matchups(
    response: Response,
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    skip: int = Query(default=0, ge=0, le=1000000),
    limit: int = Query(default=50, ge=1, le=200),
    min_balls: int = Query(default=0, ge=0, le=1000),
    season: str | None = Query(default=None, min_length=4, max_length=7, pattern=r"^\d{4}(/\d{2})?$"),
    opponent_id: str | None = Query(default=None, min_length=1, max_length=64, pattern=r"\S"),
    sort: BowlingMatchupSort = Query(default="wickets"),
    order: Literal["asc", "desc"] = Query(default="desc"),
    db: Session = Depends(get_db),
):
    total, rows = service.get_bowling_matchups(
        db,
        player_id,
        skip=skip,
        limit=limit,
        min_balls=min_balls,
        season=season,
        opponent_id=opponent_id,
        sort=sort,
        order=order,
    )
    response.headers["X-Total-Count"] = str(total)
    return rows


@router.get("/players/{player_id}/batting/phases", response_model=BattingPhasesResponse)
def get_player_batting_phases(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    season: str | None = Query(default=None, min_length=4, max_length=7, pattern=r"^\d{4}(/\d{2})?$"),
    db: Session = Depends(get_db),
):
    return service.get_batting_phases(db, player_id, season=season)


@router.get("/players/{player_id}/bowling/phases", response_model=BowlingPhasesResponse)
def get_player_bowling_phases(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    season: str | None = Query(default=None, min_length=4, max_length=7, pattern=r"^\d{4}(/\d{2})?$"),
    db: Session = Depends(get_db),
):
    return service.get_bowling_phases(db, player_id, season=season)


@router.get("/players/{player_id}/batting/form", response_model=list[BattingFormEntry])
def get_player_batting_form(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    limit: int = Query(default=10, ge=1, le=50),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_batting_form(
        db,
        player_id,
        limit=limit,
        include_shortened=include_shortened,
    )


@router.get("/players/{player_id}/bowling/form", response_model=list[BowlingFormEntry])
def get_player_bowling_form(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    limit: int = Query(default=10, ge=1, le=50),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_bowling_form(
        db,
        player_id,
        limit=limit,
        include_shortened=include_shortened,
    )


@router.get("/players/{player_id}/batting/consistency", response_model=BattingConsistencyResponse)
def get_player_batting_consistency(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    recent_innings: int | None = Query(default=None, ge=1, le=200),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_batting_consistency(
        db,
        player_id,
        recent_innings=recent_innings,
        include_shortened=include_shortened,
    )


@router.get("/players/{player_id}/bowling/consistency", response_model=BowlingConsistencyResponse)
def get_player_bowling_consistency(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    recent_innings: int | None = Query(default=None, ge=1, le=200),
    include_shortened: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return service.get_bowling_consistency(
        db,
        player_id,
        recent_innings=recent_innings,
        include_shortened=include_shortened,
    )
