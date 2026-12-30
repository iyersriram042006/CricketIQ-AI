from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from sqlalchemy.orm import Session
from sqlalchemy import func, text

from app.db.database import get_db
from app.models.match_squad import MatchSquad
from app.models.player import Player
from app.schemas.player import PlayerResponse

router = APIRouter()


def _players_who_appeared(db: Session):
    """The players table also holds officials; keep only people who played a match."""
    return db.query(Player).filter(
        db.query(MatchSquad).filter(MatchSquad.player_id == Player.player_id).exists()
    )


@router.get("/players", response_model=list[PlayerResponse])
def get_players(
    response: Response,
    skip: int = Query(default=0, ge=0, le=1000000),
    # Temporary backward-compatible default for Stage 2 deployment: omit LIMIT
    # when unspecified so the existing production frontend receives the full set.
    limit: int | None = Query(default=None, ge=1, le=500),
    q: str | None = Query(default=None, min_length=1, max_length=100, pattern=r"\S"),
    sort: Literal["asc", "desc"] = Query(default="asc"),
    db: Session = Depends(get_db),
):
    query = _players_who_appeared(db)
    if q is not None:
        escaped_q = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.filter(Player.player_name.ilike(f"%{escaped_q}%", escape="\\"))

    total = query.count()
    response.headers["X-Total-Count"] = str(total)

    order = (
        (Player.player_name.desc(), Player.player_id.desc())
        if sort == "desc"
        else (Player.player_name.asc(), Player.player_id.asc())
    )
    ordered = query.order_by(*order).offset(skip)
    if limit is not None:
        ordered = ordered.limit(limit)
    return ordered.all()

@router.get("/players/search", response_model=list[PlayerResponse])
def search_players(
    q: str = Query(..., min_length=1, max_length=100, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    query = text("""
        SELECT
            player_id,
            player_name
        FROM players
        WHERE player_name ILIKE :search
          AND EXISTS (SELECT 1 FROM match_squads s WHERE s.player_id = players.player_id)
        ORDER BY player_name ASC, player_id ASC
        LIMIT 10
    """)

    result = db.execute(
        query,
        {"search": f"%{q}%"}
    ).mappings().all()

    return result


@router.get("/players/search/{name}", response_model=list[PlayerResponse])
def search_player(
    name: str = Path(..., min_length=1, max_length=100, pattern=r"\S"),
    skip: int = Query(default=0, ge=0, le=1000000),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    players = (
        _players_who_appeared(db)
        .filter(func.lower(Player.player_name).contains(name.lower()))
        .order_by(Player.player_name.asc(), Player.player_id.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return players


@router.get("/players/{player_id}", response_model=PlayerResponse)
def get_player(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    player = (
        db.query(Player)
        .filter(Player.player_id == player_id)
        .first()
    )

    if player is None:
        raise HTTPException(
            status_code=404,
            detail="Player not found"
        )

    return player