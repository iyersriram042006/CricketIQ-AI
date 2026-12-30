from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.core.cricket import BOWLER_WICKETS, REGULAR_INNINGS
from app.db.database import get_db
from app.schemas.team import (
    TeamBatterStatResponse,
    TeamBowlerStatResponse,
    TeamComparisonResponse,
    TeamProfileResponse,
    TeamRecentFormEntry,
    TeamRecordsResponse,
    TeamResponse,
    TeamSearchResponse,
)

router = APIRouter()


def _ensure_team_exists(db: Session, team_name: str) -> None:
    team_exists = db.execute(
        text("SELECT 1 FROM team_aliases WHERE canonical_name = :team_name"),
        {"team_name": team_name},
    ).first()
    if team_exists is None:
        raise HTTPException(status_code=404, detail="Team not found")


@router.get("/teams", response_model=list[TeamResponse])
def get_teams(db: Session = Depends(get_db)):
    query = text("""
        SELECT
            MIN(team_id) AS team_id,
            canonical_name AS team_name
        FROM team_aliases
        JOIN teams
            ON team_aliases.original_name = teams.team_name
        GROUP BY canonical_name
        ORDER BY canonical_name
    """)

    result = db.execute(query).mappings().all()

    return result


@router.get("/teams/search", response_model=list[TeamSearchResponse])
def search_teams(
    q: str = Query(..., min_length=1, max_length=100, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    query = text("""
        SELECT DISTINCT
            canonical_name AS team_name
        FROM team_aliases
        WHERE canonical_name ILIKE :search
        ORDER BY canonical_name
        LIMIT 10
    """)

    result = db.execute(
        query,
        {
            "search": f"%{q}%"
        },
    ).mappings().all()

    return result

# ===========================
# TEAM COMPARISON
# IMPORTANT: Keep this BEFORE /teams/{team_name}
# ===========================

@router.get("/teams/compare", response_model=TeamComparisonResponse)
def compare_teams(
    team1: str = Query(..., min_length=1, max_length=100, pattern=r"\S"),
    team2: str = Query(..., min_length=1, max_length=100, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    query = text("""
        SELECT
            COUNT(*) AS matches,

            COUNT(*) FILTER (WHERE ta3.canonical_name = :team1) AS team1_wins,

            COUNT(*) FILTER (WHERE ta3.canonical_name = :team2) AS team2_wins

        FROM matches m

        JOIN team_aliases ta1
            ON m.team_1 = ta1.original_name

        JOIN team_aliases ta2
            ON m.team_2 = ta2.original_name

        LEFT JOIN team_aliases ta3
            ON m.match_winner = ta3.original_name

        WHERE
        (
            ta1.canonical_name = :team1
            AND ta2.canonical_name = :team2
        )
        OR
        (
            ta1.canonical_name = :team2
            AND ta2.canonical_name = :team1
        )
    """)

    result = db.execute(
        query,
        {
            "team1": team1,
            "team2": team2,
        },
    ).mappings().first()

    return result


# ===========================
# TEAM PROFILE
# ===========================

@router.get("/teams/{team_name}", response_model=TeamProfileResponse)
def get_team(
    team_name: str = Path(..., min_length=1, max_length=100, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    query = text("""
        SELECT
        ta.canonical_name AS team_name,

        COUNT(*) AS matches,

        SUM(
            CASE
                WHEN ta2.canonical_name = ta.canonical_name THEN 1
                ELSE 0
            END
        ) AS wins,

        ROUND(
            100.0 *
            SUM(
                CASE
                    WHEN ta2.canonical_name = ta.canonical_name THEN 1
                    ELSE 0
                END
            ) /
            NULLIF(COUNT(*) FILTER (WHERE t.match_winner <> 'No Result'), 0),
            2
        ) AS win_percentage,
        COUNT(*) FILTER (
            WHERE t.match_winner IS NULL OR t.match_winner = 'No Result'
        ) AS no_results,
        (
            SELECT MAX(team_runs)
            FROM (
                SELECT
                    d.match_id,
                    d.innings_number,
                    SUM(d.total_runs) AS team_runs
                FROM deliveries d

                JOIN team_aliases ta4
                    ON d.batting_team = ta4.original_name

                WHERE ta4.canonical_name = :team_name
                AND d.innings_number <= 2

                GROUP BY
                    d.match_id,
                    d.innings_number
            ) scores
        ) AS highest_score,
        (
            SELECT MIN(team_runs)
            FROM (
                SELECT
                    d.match_id,
                    d.innings_number,
                    SUM(d.total_runs) AS team_runs
                FROM deliveries d

                JOIN team_aliases ta5
                    ON d.batting_team = ta5.original_name

                WHERE ta5.canonical_name = :team_name
                AND d.innings_number <= 2

                GROUP BY
                    d.match_id,
                    d.innings_number
            ) scores
        ) AS lowest_score
        FROM (
            SELECT team_1 AS team_name, match_winner
            FROM matches

            UNION ALL

            SELECT team_2 AS team_name, match_winner
            FROM matches
        ) t

        JOIN team_aliases ta
            ON t.team_name = ta.original_name

        LEFT JOIN team_aliases ta2
            ON t.match_winner = ta2.original_name

        WHERE ta.canonical_name = :team_name

        GROUP BY ta.canonical_name
    """)

    result = db.execute(
        query,
        {"team_name": team_name},
    ).mappings().first()

    if result is None:
        raise HTTPException(status_code=404, detail="Team not found")

    return result


# ===========================
# TEAM TOP BATTERS
# ===========================

@router.get("/teams/{team_name}/stats", response_model=list[TeamBatterStatResponse])
def get_team_stats(
    team_name: str = Path(..., min_length=1, max_length=100, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    _ensure_team_exists(db, team_name)

    query = text(f"""
        SELECT
            p.player_id,
            p.player_name AS batter,
            SUM(d.batter_runs) AS runs
        FROM deliveries d
        JOIN team_aliases ta
            ON d.batting_team = ta.original_name
        JOIN match_squads s
            ON s.match_id = d.match_id AND s.player_name = d.batter
        JOIN players p
            ON p.player_id = s.player_id
        WHERE ta.canonical_name = :team_name
          AND d.innings_number <= {REGULAR_INNINGS}
        GROUP BY p.player_id, p.player_name
        ORDER BY runs DESC, p.player_id ASC
        LIMIT 5
    """)

    return db.execute(query, {"team_name": team_name}).mappings().all()


# ===========================
# TEAM TOP BOWLERS
# ===========================

@router.get("/teams/{team_name}/bowlers", response_model=list[TeamBowlerStatResponse])
def get_team_bowlers(
    team_name: str = Path(..., min_length=1, max_length=100, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    _ensure_team_exists(db, team_name)

    query = text(f"""
        SELECT
            p.player_id,
            p.player_name AS bowler,
            COUNT(*) AS wickets
        FROM wickets w

        JOIN match_squads s
            ON s.match_id = w.match_id AND s.player_name = w.bowler

        JOIN players p
            ON p.player_id = s.player_id

        JOIN matches m
            ON w.match_id = m.match_id

        JOIN team_aliases ta1
            ON m.team_1 = ta1.original_name

        JOIN team_aliases ta2
            ON m.team_2 = ta2.original_name

        JOIN team_aliases ta3
            ON w.batting_team = ta3.original_name

        WHERE
        (
            ta1.canonical_name = :team_name
            OR
            ta2.canonical_name = :team_name
        )

        AND ta3.canonical_name <> :team_name

        AND w.innings_number <= {REGULAR_INNINGS}
        AND w.kind_of_wicket IN {BOWLER_WICKETS}

        GROUP BY p.player_id, p.player_name
        ORDER BY wickets DESC, p.player_id ASC
        LIMIT 5
    """)

    result = db.execute(
        query,
        {"team_name": team_name},
    ).mappings().all()

    return result

# ===========================
# TEAM RECENT FORM
# ===========================

@router.get("/teams/{team_name}/recent-form", response_model=list[TeamRecentFormEntry])
def get_team_recent_form(
    team_name: str = Path(..., min_length=1, max_length=100, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    _ensure_team_exists(db, team_name)

    query = text("""
        SELECT
            m.season,

            CASE
                WHEN ta1.canonical_name = :team_name
                THEN ta2.canonical_name
                ELSE ta1.canonical_name
            END AS opponent,

            CASE
                WHEN taw.canonical_name = :team_name
                THEN 'W'
                WHEN m.match_winner IS NULL OR m.match_winner = 'No Result'
                THEN 'NR'
                ELSE 'L'
            END AS result

        FROM matches m

        JOIN team_aliases ta1
            ON m.team_1 = ta1.original_name

        JOIN team_aliases ta2
            ON m.team_2 = ta2.original_name

        LEFT JOIN team_aliases taw
            ON m.match_winner = taw.original_name

        WHERE
            ta1.canonical_name = :team_name
            OR
            ta2.canonical_name = :team_name

        ORDER BY
            m.match_date DESC,
            m.match_id DESC

        LIMIT 5
    """)

    result = db.execute(
        query,
        {
            "team_name": team_name,
        },
    ).mappings().all()

    return result

# ===========================
# TEAM RECORDS
# ===========================

@router.get("/teams/{team_name}/records", response_model=TeamRecordsResponse)
def get_team_records(
    team_name: str = Path(..., min_length=1, max_length=100, pattern=r"\S"),
    db: Session = Depends(get_db),
):
    _ensure_team_exists(db, team_name)

    query = text("""
        SELECT
            MAX(chase_score) AS highest_successful_chase

        FROM (
            SELECT
                m.match_id,
                SUM(d.total_runs) AS chase_score

            FROM matches m

            JOIN deliveries d
                ON m.match_id = d.match_id

            JOIN team_aliases ta
                ON d.batting_team = ta.original_name

            JOIN team_aliases tw
                ON m.match_winner = tw.original_name

            WHERE
                ta.canonical_name = :team_name
                AND tw.canonical_name = :team_name
                AND d.innings_number = 2

            GROUP BY
                m.match_id
        ) chase_scores
    """)

    result = db.execute(
        query,
        {
            "team_name": team_name,
        },
    ).mappings().first()

    return result