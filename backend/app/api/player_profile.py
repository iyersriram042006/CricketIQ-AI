from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.cricket import BOWLER_WICKETS, REGULAR_INNINGS
from app.db.database import get_db
from app.schemas.player import PlayerResponse
from app.schemas.player_profile import (
    CareerProgressionEntry,
    PlayerCareerResponse,
    PlayerOpponentStatResponse,
    PlayerSeasonStatResponse,
    PlayerStatsProfileResponse,
    PlayerVenueStatResponse,
    RecentInningResponse,
    VsBowlerResponse,
)

router = APIRouter(tags=["Player Profile"])


def _ensure_player_exists(db: Session, player_id: str) -> None:
    player_exists = db.execute(
        text("SELECT 1 FROM players WHERE player_id = :player_id"),
        {"player_id": player_id},
    ).first()
    if player_exists is None:
        raise HTTPException(status_code=404, detail="Player not found")


@router.get("/players/{player_id}/profile", response_model=PlayerStatsProfileResponse)
def get_player(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    query = text("""
    SELECT
        p.player_id,
        p.player_name,
        ps.runs,
        ps.balls_faced,
        ps.fours,
        ps.sixes,
        ps.strike_rate
    FROM players p
    LEFT JOIN player_stats ps
        ON p.player_id = ps.player_id
    WHERE p.player_id = :player_id
""")

    result = db.execute(query, {"player_id": player_id}).first()

    if result is None:
        raise HTTPException(status_code=404, detail="Player not found")

    return dict(result._mapping)

@router.get("/player-comparison", response_model=list[PlayerStatsProfileResponse])
def compare_players(
    player1: str = Query(..., min_length=1, max_length=64, pattern=r"\S"),
    player2: str = Query(..., min_length=1, max_length=64, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    _ensure_player_exists(db, player1)
    if player2 != player1:
        _ensure_player_exists(db, player2)

    query = text("""
        SELECT
            p.player_id,
            p.player_name,
            ps.runs,
            ps.balls_faced,
            ps.fours,
            ps.sixes,
            ps.strike_rate
        FROM players p
        LEFT JOIN player_stats ps
            ON p.player_id = ps.player_id
        WHERE p.player_id = :player1
        OR p.player_id = :player2
        ORDER BY CASE WHEN p.player_id = :player1 THEN 0 ELSE 1 END, p.player_id ASC
    """)

    result = db.execute(
        query,
        {
            "player1": player1,
            "player2": player2,
        },
    )

    return [dict(row._mapping) for row in result]

@router.get("/player/{player_id}", response_model=PlayerResponse)
def get_player_by_id(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    query = text("""
        SELECT
            player_id,
            player_name
        FROM players
        WHERE player_id = :player_id
    """)

    result = db.execute(query, {"player_id": player_id}).first()

    if result is None:
        raise HTTPException(status_code=404, detail="Player not found")

    return dict(result._mapping)

@router.get("/players/{player_id}/career", response_model=PlayerCareerResponse)
def get_player_career(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    query = text("""
        SELECT
            player_id,
            player_name,

            matches,
            innings,
            not_outs,

            runs,
            balls_faced,
            highest_score,

            average,
            strike_rate,

            hundreds,
            fifties,
            thirties,
            ducks,

            fours,
            sixes,

            dot_balls,
            singles,
            doubles,
            triples,

            boundary_percentage,
            balls_per_boundary

        FROM player_career_stats
        WHERE player_id = :player_id
    """)

    result = db.execute(
        query,
        {
            "player_id": player_id,
        }
    ).mappings().first()

    if result is None:
        raise HTTPException(status_code=404, detail="No statistics for this player")

    return result

@router.get("/players/{player_id}/recent-innings", response_model=list[RecentInningResponse])
def get_recent_innings(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    _ensure_player_exists(db, player_id)

    query = text("""
        SELECT
            pms.season,
            COALESCE(ta.canonical_name, pms.opponent) AS opponent,
            pms.runs,
            pms.balls_faced,
            pms.strike_rate,
            pms.out
        FROM player_match_stats pms
        JOIN matches m ON m.match_id = pms.match_id
        LEFT JOIN team_aliases ta ON pms.opponent = ta.original_name
        WHERE pms.player_id = :player_id
        ORDER BY m.match_date DESC, pms.match_id DESC
        LIMIT 10
    """)

    result = db.execute(
        query,
        {
            "player_id": player_id,
        },
    ).mappings().all()

    return result

@router.get("/players/{player_id}/career-progression", response_model=list[CareerProgressionEntry])
def get_career_progression(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    _ensure_player_exists(db, player_id)

    query = text("""
        SELECT
            pms.match_id,
            pms.season,
            pms.runs
        FROM player_match_stats pms
        JOIN matches m ON m.match_id = pms.match_id
        WHERE pms.player_id = :player_id
        ORDER BY m.match_date, pms.match_id
    """)

    result = db.execute(
        query,
        {
            "player_id": player_id,
        }
    ).mappings().all()

    return result

@router.get("/players/{player_id}/opponents", response_model=list[PlayerOpponentStatResponse])
def get_opponent_stats(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    _ensure_player_exists(db, player_id)

    query = text("""
        SELECT
            COALESCE(
                ta.canonical_name,
                pms.opponent
            ) AS opponent,
            COUNT(*) AS innings,
            SUM(pms.runs) AS runs,

            ROUND(
                SUM(pms.runs)::numeric /
                NULLIF(COUNT(*) FILTER (WHERE pms.out), 0),
                2
            ) AS average,

            ROUND(
                (
                    100.0 * SUM(pms.runs)::numeric
                ) /
                NULLIF(
                    SUM(pms.balls_faced),
                    0
                ),
                2
            ) AS strike_rate

        FROM player_match_stats pms

        LEFT JOIN team_aliases ta
            ON pms.opponent = ta.original_name

        WHERE pms.player_id = :player_id

        GROUP BY
        COALESCE(
            ta.canonical_name,
            pms.opponent
        )

        ORDER BY runs DESC, opponent ASC;
    """)

    result = db.execute(
        query,
        {
            "player_id": player_id,
        }
    ).mappings().all()

    return result

@router.get("/players/{player_id}/season-stats", response_model=list[PlayerSeasonStatResponse])
def get_season_stats(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    _ensure_player_exists(db, player_id)

    query = text("""
        SELECT

            season,

            COUNT(*) AS innings,

            SUM(runs) AS runs,

            MAX(runs) AS highest_score,

            ROUND(
                SUM(runs)::numeric /
                NULLIF(COUNT(*) FILTER (WHERE "out"), 0),
                2
            ) AS average,

            ROUND(
                (
                    100.0 * SUM(runs)::numeric
                )
                /
                NULLIF(
                    SUM(balls_faced),
                    0
                ),
                2
            ) AS strike_rate,

            COUNT(*) FILTER (
                WHERE runs >= 100
            ) AS hundreds,

            COUNT(*) FILTER (
                WHERE runs BETWEEN 50 AND 99
            ) AS fifties

        FROM player_match_stats

        WHERE player_id = :player_id

        GROUP BY season

        ORDER BY season DESC;
    """)

    result = db.execute(
        query,
        {
            "player_id": player_id,
        }
    ).mappings().all()

    return result

@router.get("/players/{player_id}/venues", response_model=list[PlayerVenueStatResponse])
def get_venue_stats(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    _ensure_player_exists(db, player_id)

    query = text("""
        SELECT

            COALESCE(
                va.canonical_name,
                player_match_stats.venue
            ) AS venue,

            COUNT(*) AS innings,

            SUM(runs) AS runs,

            MAX(runs) AS highest_score,

            ROUND(
                SUM(runs)::numeric /
                NULLIF(COUNT(*) FILTER (WHERE "out"), 0),
                2
            ) AS average,

            ROUND(
                (
                    100.0 * SUM(runs)::numeric
                )
                /
                NULLIF(
                    SUM(balls_faced),
                    0
                ),
                2
            ) AS strike_rate

        FROM player_match_stats
            LEFT JOIN venue_aliases va
                ON player_match_stats.venue = va.original_name

        WHERE player_id = :player_id

        GROUP BY
        COALESCE(
            va.canonical_name,
            player_match_stats.venue
        )

        ORDER BY runs DESC, venue ASC;
    """)

    result = db.execute(
        query,
        {
            "player_id": player_id,
        }
    ).mappings().all()

    return result

@router.get("/players/{player_id}/vs-bowler", response_model=VsBowlerResponse)
def get_vs_bowler(
    player_id: str = Path(..., min_length=1, max_length=64, pattern=r"\S"),
    bowler: str = Query(..., min_length=1, max_length=100, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    _ensure_player_exists(db, player_id)

    # Spellings differ between seasons and two people can share a name,
    # so resolve the bowler to one player ID first.
    bowler_ids = db.execute(
        text("""
            SELECT DISTINCT player_id FROM match_squads
            WHERE player_id = :bowler OR player_name = :bowler
        """),
        {"bowler": bowler},
    ).scalars().all()
    if not bowler_ids:
        raise HTTPException(status_code=404, detail="Bowler not found")
    if len(bowler_ids) > 1:
        raise HTTPException(
            status_code=409,
            detail={"message": "Several players have this name; pass a player ID",
                    "player_ids": sorted(bowler_ids)},
        )

    canonical_bowler = db.execute(
        text("SELECT player_name FROM players WHERE player_id = :bowler_id"),
        {"bowler_id": bowler_ids[0]},
    ).scalar_one()

    query = text(f"""
        WITH faced AS (
            SELECT
                COUNT(*) FILTER (WHERE d.wides = 0) AS balls,
                COALESCE(SUM(d.batter_runs), 0) AS runs,
                COUNT(*) FILTER (WHERE d.batter_runs = 4 AND NOT d.non_boundary) AS fours,
                COUNT(*) FILTER (WHERE d.batter_runs = 6 AND NOT d.non_boundary) AS sixes
            FROM deliveries d
            JOIN match_squads ms
              ON d.match_id = ms.match_id AND d.batter = ms.player_name
            JOIN match_squads bw
              ON d.match_id = bw.match_id AND d.bowler = bw.player_name
            WHERE ms.player_id = :player_id
              AND bw.player_id = :bowler_id
              AND d.innings_number <= {REGULAR_INNINGS}
        ),
        dismissed AS (
            SELECT COUNT(*) AS dismissals
            FROM wickets w
            JOIN match_squads ms
              ON w.match_id = ms.match_id AND w.batter_out = ms.player_name
            JOIN match_squads bw
              ON w.match_id = bw.match_id AND w.bowler = bw.player_name
            WHERE ms.player_id = :player_id
              AND bw.player_id = :bowler_id
              AND w.innings_number <= {REGULAR_INNINGS}
              AND w.kind_of_wicket IN {BOWLER_WICKETS}
        )
        SELECT
            :bowler_id AS bowler_id,
            :bowler_name AS bowler,
            balls, runs, fours, sixes, dismissals,
            ROUND(runs::numeric / NULLIF(dismissals, 0), 2) AS average,
            ROUND(100.0 * runs / NULLIF(balls, 0), 2) AS strike_rate
        FROM faced CROSS JOIN dismissed
    """)

    return db.execute(
        query,
        {"player_id": player_id, "bowler_name": canonical_bowler, "bowler_id": bowler_ids[0]},
    ).mappings().first()
