"""Reusable SQL-backed batting analytics service reading verified Phase 3 aggregates."""
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

_AMBIGUOUS_BASES = "('ambiguous_simultaneous', 'dismissed_only')"

_SPLIT_SELECT = """
    COUNT(*)::int AS innings,
    COUNT(*) FILTER (WHERE NOT "out")::int AS not_outs,
    COUNT(*) FILTER (WHERE "out")::int AS dismissals,
    COALESCE(SUM(runs), 0)::int AS runs,
    COALESCE(SUM(balls_faced), 0)::int AS balls_faced,
    MAX(runs)::int AS highest_score,
    BOOL_OR(NOT "out") FILTER (WHERE runs = group_max_runs) AS highest_score_not_out,
    ROUND(SUM(runs)::numeric / NULLIF(COUNT(*) FILTER (WHERE "out"), 0), 2) AS average,
    ROUND(100.0 * SUM(runs)::numeric / NULLIF(SUM(balls_faced), 0), 2) AS strike_rate,
    COUNT(*) FILTER (WHERE runs >= 100)::int AS hundreds,
    COUNT(*) FILTER (WHERE runs BETWEEN 50 AND 99)::int AS fifties,
    COUNT(*) FILTER (WHERE runs BETWEEN 30 AND 49)::int AS thirties,
    COUNT(*) FILTER (WHERE runs = 0 AND "out")::int AS ducks,
    COALESCE(SUM(fours), 0)::int AS fours,
    COALESCE(SUM(sixes), 0)::int AS sixes,
    COALESCE(SUM(dot_balls), 0)::int AS dot_balls,
    ROUND(100.0 * SUM(dot_balls)::numeric / NULLIF(SUM(balls_faced), 0), 2) AS dot_ball_percentage,
    ROUND(100.0 * (SUM(fours) + SUM(sixes))::numeric / NULLIF(SUM(balls_faced), 0), 2) AS boundary_percentage,
    ROUND(100.0 * (4 * SUM(fours) + 6 * SUM(sixes))::numeric / NULLIF(SUM(runs), 0), 2) AS boundary_run_percentage,
    ROUND(SUM(balls_faced)::numeric / NULLIF(SUM(fours) + SUM(sixes), 0), 2) AS balls_per_boundary
"""


def ensure_eligible_player(db: Session, player_id: str) -> dict:
    """Validate that player_id is a playing squad member or substitute fielder.

    Officials-only IDs and unknown IDs raise HTTP 404. Derived strictly from
    match_squads and wicket_fielders with no hardcoded IDs or counts.
    """
    row = db.execute(
        text("""
            SELECT p.player_id, p.player_name
            FROM players p
            WHERE p.player_id = :player_id
              AND (
                  EXISTS (SELECT 1 FROM match_squads ms WHERE ms.player_id = p.player_id)
                  OR EXISTS (SELECT 1 FROM wicket_fielders wf WHERE wf.fielder_id = p.player_id)
              )
        """),
        {"player_id": player_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Player not found")
    return dict(row)


def get_batting_overview(db: Session, player_id: str) -> dict:
    player = ensure_eligible_player(db, player_id)
    row = db.execute(
        text("""
            SELECT
                c.matches,
                c.innings,
                c.not_outs,
                (c.innings - c.not_outs) AS dismissals,
                c.runs,
                c.balls_faced,
                c.highest_score,
                c.highest_score_not_out,
                c.average,
                c.strike_rate,
                c.hundreds,
                c.fifties,
                c.thirties,
                c.ducks,
                c.fours,
                c.sixes,
                c.dot_balls,
                c.singles,
                c.doubles,
                c.triples,
                ROUND(100.0 * c.dot_balls::numeric / NULLIF(c.balls_faced, 0), 2) AS dot_ball_percentage,
                c.boundary_percentage,
                ROUND(100.0 * (4 * c.fours + 6 * c.sixes)::numeric / NULLIF(c.runs, 0), 2) AS boundary_run_percentage,
                c.balls_per_boundary
            FROM player_career_stats c
            WHERE c.player_id = :player_id
        """),
        {"player_id": player_id},
    ).mappings().first()

    if row is None:
        # Eligible substitute-only fielder absent from match_squads / player_career_stats.
        return {
            "player_id": player["player_id"],
            "player_name": player["player_name"],
            "matches": 0,
            "innings": 0,
            "not_outs": 0,
            "dismissals": 0,
            "runs": 0,
            "balls_faced": 0,
            "highest_score": None,
            "highest_score_not_out": None,
            "average": None,
            "strike_rate": None,
            "hundreds": 0,
            "fifties": 0,
            "thirties": 0,
            "ducks": 0,
            "fours": 0,
            "sixes": 0,
            "dot_balls": 0,
            "singles": 0,
            "doubles": 0,
            "triples": 0,
            "dot_ball_percentage": None,
            "boundary_percentage": None,
            "boundary_run_percentage": None,
            "balls_per_boundary": None,
        }

    return {
        "player_id": player["player_id"],
        "player_name": player["player_name"],
        **dict(row),
    }


def get_batting_seasons(db: Session, player_id: str, include_shortened: bool = True) -> list[dict]:
    ensure_eligible_player(db, player_id)
    sql = text(f"""
        WITH filtered AS (
            SELECT pms.*
            FROM player_match_stats pms
            WHERE pms.player_id = :player_id
              AND (:include_shortened OR NOT pms.is_shortened_innings)
        ),
        ranked AS (
            SELECT *, MAX(runs) OVER (PARTITION BY season) AS group_max_runs
            FROM filtered
        )
        SELECT season, {_SPLIT_SELECT}
        FROM ranked
        GROUP BY season
        ORDER BY season ASC NULLS LAST
    """)
    return [dict(r) for r in db.execute(sql, {"player_id": player_id, "include_shortened": include_shortened}).mappings().all()]


def get_batting_positions(db: Session, player_id: str, include_shortened: bool = True) -> list[dict]:
    ensure_eligible_player(db, player_id)
    sql = text(f"""
        WITH filtered AS (
            SELECT
                pms.*,
                CASE
                    WHEN pms.batting_position_basis IN {_AMBIGUOUS_BASES} THEN NULL
                    ELSE pms.batting_position
                END AS effective_position,
                CASE
                    WHEN pms.batting_position_basis IN {_AMBIGUOUS_BASES} THEN 'ambiguous'
                    ELSE 'exact'
                END AS attribution_status
            FROM player_match_stats pms
            WHERE pms.player_id = :player_id
              AND (:include_shortened OR NOT pms.is_shortened_innings)
        ),
        ranked AS (
            SELECT *, MAX(runs) OVER (PARTITION BY effective_position, attribution_status) AS group_max_runs
            FROM filtered
        )
        SELECT
            effective_position AS batting_position,
            attribution_status,
            ARRAY_AGG(DISTINCT batting_position_basis ORDER BY batting_position_basis) AS attribution_bases,
            {_SPLIT_SELECT}
        FROM ranked
        GROUP BY effective_position, attribution_status
        ORDER BY
            CASE WHEN attribution_status = 'exact' THEN 0 ELSE 1 END,
            effective_position ASC NULLS LAST
    """)
    return [dict(r) for r in db.execute(sql, {"player_id": player_id, "include_shortened": include_shortened}).mappings().all()]


def get_batting_dismissals(db: Session, player_id: str, include_shortened: bool = True) -> dict:
    player = ensure_eligible_player(db, player_id)
    totals = db.execute(
        text("""
            SELECT
                COUNT(*)::int AS innings,
                COUNT(*) FILTER (WHERE NOT "out")::int AS not_outs,
                COUNT(*) FILTER (WHERE "out")::int AS dismissals,
                ROUND(100.0 * COUNT(*) FILTER (WHERE "out")::numeric / NULLIF(COUNT(*), 0), 2)
                    AS dismissals_percentage_of_innings,
                ROUND(100.0 * COUNT(*) FILTER (WHERE NOT "out")::numeric / NULLIF(COUNT(*), 0), 2)
                    AS not_outs_percentage_of_innings
            FROM player_match_stats
            WHERE player_id = :player_id
              AND (:include_shortened OR NOT is_shortened_innings)
        """),
        {"player_id": player_id, "include_shortened": include_shortened},
    ).mappings().first()

    innings = totals["innings"]
    not_outs = totals["not_outs"]
    dismissals = totals["dismissals"]

    rows = db.execute(
        text("""
            SELECT
                dismissal_type,
                COUNT(*)::int AS count,
                ROUND(100.0 * COUNT(*)::numeric / NULLIF(:dismissals, 0), 2) AS percentage_of_dismissals,
                ROUND(100.0 * COUNT(*)::numeric / NULLIF(:innings, 0), 2) AS percentage_of_innings
            FROM player_match_stats
            WHERE player_id = :player_id
              AND "out"
              AND dismissal_type IS NOT NULL
              AND (:include_shortened OR NOT is_shortened_innings)
            GROUP BY dismissal_type
            ORDER BY count DESC, dismissal_type ASC
        """),
        {
            "player_id": player_id,
            "include_shortened": include_shortened,
            "dismissals": dismissals,
            "innings": innings,
        },
    ).mappings().all()

    return {
        "player_id": player["player_id"],
        "player_name": player["player_name"],
        "innings": innings,
        "not_outs": not_outs,
        "dismissals": dismissals,
        "dismissals_percentage_of_innings": totals["dismissals_percentage_of_innings"],
        "not_outs_percentage_of_innings": totals["not_outs_percentage_of_innings"],
        "breakdown": [dict(r) for r in rows],
    }


def get_batting_innings_type(db: Session, player_id: str, include_shortened: bool = True) -> list[dict]:
    ensure_eligible_player(db, player_id)
    sql = text(f"""
        WITH filtered AS (
            SELECT
                pms.*,
                CASE WHEN pms.innings_number = 1 THEN 'batting_first' ELSE 'chasing' END AS innings_type
            FROM player_match_stats pms
            WHERE pms.player_id = :player_id
              AND (:include_shortened OR NOT pms.is_shortened_innings)
        ),
        ranked AS (
            SELECT *, MAX(runs) OVER (PARTITION BY innings_number, innings_type) AS group_max_runs
            FROM filtered
        )
        SELECT innings_type, innings_number, {_SPLIT_SELECT}
        FROM ranked
        GROUP BY innings_type, innings_number
        ORDER BY innings_number ASC
    """)
    return [dict(r) for r in db.execute(sql, {"player_id": player_id, "include_shortened": include_shortened}).mappings().all()]


def get_batting_opponents(db: Session, player_id: str, include_shortened: bool = True) -> list[dict]:
    ensure_eligible_player(db, player_id)
    sql = text(f"""
        WITH filtered AS (
            SELECT
                pms.*,
                COALESCE(ta.canonical_name, pms.opponent) AS canonical_opponent
            FROM player_match_stats pms
            LEFT JOIN team_aliases ta ON pms.opponent = ta.original_name
            WHERE pms.player_id = :player_id
              AND (:include_shortened OR NOT pms.is_shortened_innings)
        ),
        ranked AS (
            SELECT *, MAX(runs) OVER (PARTITION BY canonical_opponent) AS group_max_runs
            FROM filtered
        )
        SELECT canonical_opponent AS opponent, {_SPLIT_SELECT}
        FROM ranked
        GROUP BY canonical_opponent
        ORDER BY runs DESC, canonical_opponent ASC
    """)
    return [dict(r) for r in db.execute(sql, {"player_id": player_id, "include_shortened": include_shortened}).mappings().all()]


def get_batting_venues(db: Session, player_id: str, include_shortened: bool = True) -> list[dict]:
    ensure_eligible_player(db, player_id)
    sql = text(f"""
        WITH filtered AS (
            SELECT
                pms.*,
                COALESCE(va.canonical_name, pms.venue) AS canonical_venue
            FROM player_match_stats pms
            LEFT JOIN venue_aliases va ON pms.venue = va.original_name
            WHERE pms.player_id = :player_id
              AND (:include_shortened OR NOT pms.is_shortened_innings)
        ),
        ranked AS (
            SELECT *, MAX(runs) OVER (PARTITION BY canonical_venue) AS group_max_runs
            FROM filtered
        )
        SELECT canonical_venue AS venue, {_SPLIT_SELECT}
        FROM ranked
        GROUP BY canonical_venue
        ORDER BY runs DESC, canonical_venue ASC NULLS LAST
    """)
    return [dict(r) for r in db.execute(sql, {"player_id": player_id, "include_shortened": include_shortened}).mappings().all()]


def get_batting_innings(
    db: Session,
    player_id: str,
    *,
    skip: int = 0,
    limit: int = 50,
    sort: str = "desc",
    include_shortened: bool = True,
    season: str | None = None,
    opponent: str | None = None,
    venue: str | None = None,
    innings_type: str | None = None,
    not_out: bool | None = None,
    dismissal_type: str | None = None,
    min_runs: int | None = None,
) -> tuple[int, list[dict]]:
    ensure_eligible_player(db, player_id)

    where_clauses = [
        "pms.player_id = :player_id",
        "(:include_shortened OR NOT pms.is_shortened_innings)",
    ]
    params: dict = {"player_id": player_id, "include_shortened": include_shortened}

    if season is not None:
        where_clauses.append("pms.season = :season")
        params["season"] = season
    if opponent is not None:
        where_clauses.append(
            "COALESCE(ta_opp.canonical_name, pms.opponent) = "
            "COALESCE((SELECT canonical_name FROM team_aliases WHERE original_name = :opponent), :opponent)"
        )
        params["opponent"] = opponent
    if venue is not None:
        where_clauses.append(
            "COALESCE(va.canonical_name, pms.venue) = "
            "COALESCE((SELECT canonical_name FROM venue_aliases WHERE original_name = :venue), :venue)"
        )
        params["venue"] = venue
    if innings_type is not None:
        where_clauses.append("pms.innings_number = :innings_number")
        params["innings_number"] = 1 if innings_type == "batting_first" else 2
    if not_out is not None:
        where_clauses.append('pms."out" = :is_out')
        params["is_out"] = not not_out
    if dismissal_type is not None:
        where_clauses.append('pms."out" AND pms.dismissal_type = :dismissal_type')
        params["dismissal_type"] = dismissal_type
    if min_runs is not None:
        where_clauses.append("pms.runs >= :min_runs")
        params["min_runs"] = min_runs

    where_sql = " AND ".join(where_clauses)
    order_sql = (
        "m.match_date ASC NULLS LAST, pms.match_id ASC"
        if sort == "asc"
        else "m.match_date DESC NULLS LAST, pms.match_id DESC"
    )

    from_sql = """
        FROM player_match_stats pms
        JOIN matches m ON m.match_id = pms.match_id
        JOIN match_innings mi ON mi.match_id = pms.match_id AND mi.innings_number = pms.innings_number
        LEFT JOIN team_aliases ta_bat ON mi.batting_team = ta_bat.original_name
        LEFT JOIN team_aliases ta_opp ON pms.opponent = ta_opp.original_name
        LEFT JOIN venue_aliases va ON pms.venue = va.original_name
    """

    total = db.execute(
        text(f"SELECT COUNT(*)::int {from_sql} WHERE {where_sql}"),
        params,
    ).scalar_one()

    rows = db.execute(
        text(f"""
            SELECT
                pms.match_id,
                m.match_date,
                pms.season,
                COALESCE(ta_bat.canonical_name, mi.batting_team) AS batting_team,
                COALESCE(ta_opp.canonical_name, pms.opponent) AS opponent,
                COALESCE(va.canonical_name, pms.venue) AS venue,
                pms.innings_number,
                CASE WHEN pms.innings_number = 1 THEN 'batting_first' ELSE 'chasing' END AS innings_type,
                pms.batting_position,
                pms.batting_position_basis,
                (pms.batting_position_basis IN {_AMBIGUOUS_BASES}) AS is_position_ambiguous,
                pms.runs,
                pms.balls_faced,
                pms.fours,
                pms.sixes,
                pms.strike_rate,
                (NOT pms."out") AS not_out,
                pms.dismissal_type,
                pms.is_shortened_innings
            {from_sql}
            WHERE {where_sql}
            ORDER BY {order_sql}
            OFFSET :skip
            LIMIT :limit
        """),
        {**params, "skip": skip, "limit": limit},
    ).mappings().all()

    return total, [dict(r) for r in rows]
