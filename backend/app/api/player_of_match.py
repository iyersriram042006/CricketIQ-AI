from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.core.validation import ensure_match_exists
from app.db.database import get_db
from app.models.player_of_match import PlayerOfMatch
from app.schemas.player_of_match import PlayerOfMatchResponse

router = APIRouter()


@router.get("/player-of-match", response_model=list[PlayerOfMatchResponse])
def get_player_of_match(
    skip: int = Query(default=0, ge=0, le=1000000),
    limit: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    return (
        db.query(PlayerOfMatch)
        .order_by(PlayerOfMatch.match_id.asc(), PlayerOfMatch.player_id.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/player-of-match/{match_id}", response_model=list[PlayerOfMatchResponse])
def get_player_of_match_by_match(
    match_id: int = Path(..., ge=1, le=2147483647),
    db: Session = Depends(get_db),
):
    ensure_match_exists(db, match_id)

    return (
        db.query(PlayerOfMatch)
        .filter(PlayerOfMatch.match_id == match_id)
        .order_by(PlayerOfMatch.player_id.asc())
        .all()
    )