from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.cricket import BOWLER_WICKETS, NOT_A_DISMISSAL, REGULAR_INNINGS
from app.db.database import get_db
from app.schemas.analytics import (
    DashboardResponse,
    OrangeCapResponse,
    PurpleCapResponse,
    TopBatterResponse,
    TopBowlerResponse,
    TopTeamResponse,
)

router = APIRouter(prefix="/analytics", tags=["Analytics"])

@router.get("/top-batters", response_model=list[TopBatterResponse])
def top_batters(
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db)
):
    query = text("""
        SELECT
            player_id,
            batter,
            runs,
            balls_faced,
            fours,
            sixes,
            strike_rate
        FROM player_stats
        ORDER BY runs DESC, player_id
        LIMIT :limit
    """)

    result = db.execute(query, {"limit": limit})

    return [dict(row._mapping) for row in result]

def _bowler_table(db: Session, limit: int = 10):
    query = text(f"""
        WITH bowled AS (
            SELECT s.player_id, COUNT(*) AS matches
            FROM (SELECT DISTINCT match_id, bowler FROM deliveries
                  WHERE innings_number <= {REGULAR_INNINGS}) d
            JOIN match_squads s ON s.match_id = d.match_id AND s.player_name = d.bowler
            GROUP BY s.player_id
        ),
        taken AS (
            SELECT s.player_id, COUNT(*) AS wickets
            FROM wickets w
            JOIN match_squads s ON s.match_id = w.match_id AND s.player_name = w.bowler
            WHERE w.innings_number <= {REGULAR_INNINGS}
              AND w.kind_of_wicket IN {BOWLER_WICKETS}
            GROUP BY s.player_id
        )
        SELECT p.player_id, p.player_name AS bowler, t.wickets, b.matches
        FROM taken t
        JOIN bowled b ON b.player_id = t.player_id
        JOIN players p ON p.player_id = t.player_id
        ORDER BY t.wickets DESC, p.player_name ASC, p.player_id ASC
        LIMIT :limit
    """)

    return [dict(row._mapping) for row in db.execute(query, {"limit": limit})]


@router.get("/top-bowlers", response_model=list[TopBowlerResponse])
def top_bowlers(db: Session = Depends(get_db)):
    return _bowler_table(db)


@router.get("/dashboard", response_model=DashboardResponse)
def dashboard(db: Session = Depends(get_db)):
    query = text(f"""
        SELECT
            (SELECT COUNT(*) FROM matches) AS matches,

            (SELECT COUNT(DISTINCT player_id) FROM match_squads) AS players,

            (
                SELECT COUNT(DISTINCT canonical_name)
                FROM team_aliases
            ) AS teams,

            (
                SELECT COUNT(
                    DISTINCT COALESCE(
                        va.canonical_name,
                        m.venue
                    )
                )
                FROM matches m
                LEFT JOIN venue_aliases va
                    ON m.venue = va.original_name
            ) AS venues,

            (SELECT COUNT(*) FROM deliveries) AS deliveries,

            (
                SELECT COUNT(*) FROM wickets
                WHERE innings_number <= {REGULAR_INNINGS}
                  AND kind_of_wicket NOT IN {NOT_A_DISMISSAL}
            ) AS wickets
    """)

    result = db.execute(query).first()

    return dict(result._mapping)

@router.get("/top-teams", response_model=list[TopTeamResponse])
def top_teams(db: Session = Depends(get_db)):
    query = text("""
        SELECT
            ta.canonical_name AS team,
            COUNT(*) AS wins
        FROM matches m
        JOIN team_aliases ta
            ON m.match_winner = ta.original_name
        WHERE m.match_winner IS NOT NULL
        GROUP BY ta.canonical_name
        ORDER BY wins DESC, ta.canonical_name ASC
        LIMIT 10
    """)

    result = db.execute(query)

    return [dict(row._mapping) for row in result]

@router.get("/orange-cap", response_model=list[OrangeCapResponse])
def orange_cap(db: Session = Depends(get_db)):
    query = text("""
        SELECT
            player_id,
            batter,
            runs
        FROM player_stats
        ORDER BY runs DESC, player_id ASC
        LIMIT 10
    """)

    result = db.execute(query)

    return [dict(row._mapping) for row in result]


@router.get("/purple-cap", response_model=list[PurpleCapResponse])
def purple_cap(db: Session = Depends(get_db)):
    return [
        {"player_id": row["player_id"], "bowler": row["bowler"], "wickets": row["wickets"]}
        for row in _bowler_table(db)
    ]
