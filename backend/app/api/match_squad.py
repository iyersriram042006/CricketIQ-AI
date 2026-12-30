from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.core.validation import ensure_match_exists
from app.db.database import get_db
from app.models.match_squad import MatchSquad
from app.schemas.match_squad import MatchSquadResponse

router = APIRouter()


@router.get("/match-squads", response_model=list[MatchSquadResponse])
def get_match_squads(
    skip: int = Query(default=0, ge=0, le=1000000),
    limit: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    return (
        db.query(MatchSquad)
        .order_by(MatchSquad.match_id, MatchSquad.player_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/match-squads/{match_id}", response_model=list[MatchSquadResponse])
def get_match_squad(
    match_id: int = Path(..., ge=1, le=2147483647),
    db: Session = Depends(get_db),
):
    ensure_match_exists(db, match_id)

    return (
        db.query(MatchSquad)
        .filter(MatchSquad.match_id == match_id)
        .order_by(MatchSquad.team_name.asc(), MatchSquad.player_id.asc())
        .all()
    )