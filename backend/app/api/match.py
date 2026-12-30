from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.match import Match
from app.schemas.match import MatchResponse

router = APIRouter()


@router.get("/matches", response_model=list[MatchResponse])
def get_matches(
    response: Response,
    skip: int = Query(default=0, ge=0, le=1000000),
    # Temporary backward-compatible default for Stage 2 deployment: omit LIMIT
    # when unspecified so the existing production frontend receives the full set.
    limit: int | None = Query(default=None, ge=1, le=200),
    q: str | None = Query(default=None, min_length=1, max_length=100, pattern=r"\S"),
    season: str | None = Query(default=None, min_length=4, max_length=7, pattern=r"^\d{4}(/\d{2})?$"),
    team: str | None = Query(default=None, min_length=1, max_length=100, pattern=r"\S"),
    venue: str | None = Query(default=None, min_length=1, max_length=200, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    query = db.query(Match)

    if q is not None:
        escaped_q = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped_q}%"
        query = query.filter(
            or_(
                Match.team_1.ilike(pattern, escape="\\"),
                Match.team_2.ilike(pattern, escape="\\"),
                func.coalesce(Match.venue, "").ilike(pattern, escape="\\"),
                func.coalesce(Match.season, "").ilike(pattern, escape="\\"),
            )
        )
    if season is not None:
        query = query.filter(Match.season == season)
    if team is not None:
        query = query.filter(or_(Match.team_1 == team, Match.team_2 == team))
    if venue is not None:
        query = query.filter(Match.venue == venue)

    total = query.count()
    response.headers["X-Total-Count"] = str(total)

    ordered = query.order_by(Match.match_id.asc()).offset(skip)
    if limit is not None:
        ordered = ordered.limit(limit)
    return ordered.all()


@router.get("/matches/{match_id}", response_model=MatchResponse)
def get_match(
    match_id: int = Path(..., ge=1, le=2147483647),
    db: Session = Depends(get_db),
):
    match = db.query(Match).filter(Match.match_id == match_id).first()

    if match is None:
        raise HTTPException(
            status_code=404,
            detail="Match not found",
        )

    return match