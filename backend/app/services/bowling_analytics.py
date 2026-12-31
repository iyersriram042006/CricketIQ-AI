"""Reusable SQL-backed bowling analytics service reading verified Phase 3 aggregates."""
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.cricket import BOWLER_WICKETS, REGULAR_INNINGS
from app.services.batting_analytics import ensure_eligible_player

_SPLIT_SELECT = """
    COUNT(*)::int AS innings,
    COUNT(*)::int AS matches_bowled,
    COALESCE(SUM(legal_balls), 0)::int AS legal_balls,
    COALESCE(SUM(total_deliveries), 0)::int AS total_deliveries,
    CONCAT(COALESCE(SUM(legal_balls), 0)::int / 6, '.', COALESCE(SUM(legal_balls), 0)::int % 6) AS overs,
    COALESCE(SUM(runs_conceded), 0)::int AS runs_conceded,
    COALESCE(SUM(wickets), 0)::int AS wickets,
    ROUND(SUM(runs_conceded)::numeric / NULLIF(SUM(wickets), 0), 2) AS average,
    ROUND(6.0 * SUM(runs_conceded)::numeric / NULLIF(SUM(legal_balls), 0), 2) AS economy,
    ROUND(SUM(legal_balls)::numeric / NULLIF(SUM(wickets), 0), 2) AS strike_rate,
    COALESCE(SUM(maidens), 0)::int AS maidens,
    COALESCE(SUM(dot_balls), 0)::int AS dot_balls,
    COALESCE(SUM(strict_dot_balls), 0)::int AS strict_dot_balls,
    ROUND(100.0 * SUM(dot_balls)::numeric / NULLIF(SUM(legal_balls), 0), 2) AS dot_ball_percentage,
    ROUND(100.0 * SUM(strict_dot_balls)::numeric / NULLIF(SUM(legal_balls), 0), 2) AS strict_dot_ball_percentage,
    COALESCE(SUM(fours_conceded), 0)::int AS fours_conceded,
    COALESCE(SUM(sixes_conceded), 0)::int AS sixes_conceded,
    ROUND(
        100.0 * (SUM(fours_conceded) + SUM(sixes_conceded))::numeric
        / NULLIF(SUM(legal_balls) + SUM(noballs_balls), 0),
        2
    ) AS boundary_ball_pct_conceded,
    COALESCE(SUM(wides_balls), 0)::int AS wides_balls,
    COALESCE(SUM(wides_runs), 0)::int AS wides_runs,
    COALESCE(SUM(noballs_balls), 0)::int AS noballs_balls,
    COALESCE(SUM(noballs_runs), 0)::int AS noballs_runs,
    COUNT(*) FILTER (WHERE wickets = 4)::int AS four_wicket_hauls,
    COUNT(*) FILTER (WHERE wickets >= 5)::int AS five_wicket_hauls
"""

_BOWLING_TEAM_EXPR = "CASE WHEN m.team_1 = mi.batting_team THEN m.team_2 ELSE m.team_1 END"


def get_bowling_overview(db: Session, player_id: str) -> dict:
    player = ensure_eligible_player(db, player_id)
    matches = db.execute(
        text("SELECT COALESCE((SELECT matches FROM player_career_stats WHERE player_id = :player_id), 0)::int"),
        {"player_id": player_id},
    ).scalar_one()

    row = db.execute(
        text("""
            SELECT
                c.matches_bowled AS innings,
                c.matches_bowled,
                c.legal_balls,
                c.total_deliveries,
                CONCAT(c.legal_balls / 6, '.', c.legal_balls % 6) AS overs,
                c.runs_conceded,
                c.wickets,
                c.average,
                c.economy,
                c.strike_rate,
                c.maidens,
                c.dot_balls,
                c.strict_dot_balls,
                ROUND(100.0 * c.dot_balls::numeric / NULLIF(c.legal_balls, 0), 2) AS dot_ball_percentage,
                ROUND(100.0 * c.strict_dot_balls::numeric / NULLIF(c.legal_balls, 0), 2) AS strict_dot_ball_percentage,
                c.fours_conceded,
                c.sixes_conceded,
                c.boundary_ball_pct_conceded,
                c.wides_balls,
                c.wides_runs,
                c.noballs_balls,
                c.noballs_runs,
                c.four_wicket_hauls,
                c.five_wicket_hauls,
                c.best_wickets::int AS best_wickets,
                c.best_runs_conceded,
                c.best_legal_balls,
                CONCAT(c.best_legal_balls / 6, '.', c.best_legal_balls % 6) AS best_overs,
                CONCAT(c.best_wickets, '/', c.best_runs_conceded) AS best_bowling,
                c.best_match_id
            FROM player_bowling_career_stats c
            WHERE c.player_id = :player_id
        """),
        {"player_id": player_id},
    ).mappings().first()

    if row is None:
        return {
            "player_id": player["player_id"],
            "player_name": player["player_name"],
            "matches": matches,
            "innings": 0,
            "matches_bowled": 0,
            "legal_balls": 0,
            "total_deliveries": 0,
            "overs": "0.0",
            "runs_conceded": 0,
            "wickets": 0,
            "average": None,
            "economy": None,
            "strike_rate": None,
            "maidens": 0,
            "dot_balls": 0,
            "strict_dot_balls": 0,
            "dot_ball_percentage": None,
            "strict_dot_ball_percentage": None,
            "fours_conceded": 0,
            "sixes_conceded": 0,
            "boundary_ball_pct_conceded": None,
            "wides_balls": 0,
            "wides_runs": 0,
            "noballs_balls": 0,
            "noballs_runs": 0,
            "four_wicket_hauls": 0,
            "five_wicket_hauls": 0,
            "best_wickets": None,
            "best_runs_conceded": None,
            "best_legal_balls": None,
            "best_overs": None,
            "best_bowling": None,
            "best_match_id": None,
        }

    return {
        "player_id": player["player_id"],
        "player_name": player["player_name"],
        "matches": matches,
        **dict(row),
    }


def get_bowling_seasons(db: Session, player_id: str, include_shortened: bool = True) -> list[dict]:
    ensure_eligible_player(db, player_id)
    sql = text(f"""
        SELECT season, {_SPLIT_SELECT}
        FROM player_bowling_match_stats
        WHERE player_id = :player_id
          AND (:include_shortened OR NOT is_shortened_innings)
        GROUP BY season
        ORDER BY season ASC
    """)
    return [dict(r) for r in db.execute(sql, {"player_id": player_id, "include_shortened": include_shortened}).mappings().all()]


def get_bowling_opponents(db: Session, player_id: str, include_shortened: bool = True) -> list[dict]:
    ensure_eligible_player(db, player_id)
    sql = text(f"""
        WITH filtered AS (
            SELECT
                pbms.*,
                COALESCE(ta.canonical_name, pbms.opponent) AS canonical_opponent
            FROM player_bowling_match_stats pbms
            LEFT JOIN team_aliases ta ON pbms.opponent = ta.original_name
            WHERE pbms.player_id = :player_id
              AND (:include_shortened OR NOT pbms.is_shortened_innings)
        )
        SELECT canonical_opponent AS opponent, {_SPLIT_SELECT}
        FROM filtered
        GROUP BY canonical_opponent
        ORDER BY wickets DESC, runs_conceded ASC, canonical_opponent ASC
    """)
    return [dict(r) for r in db.execute(sql, {"player_id": player_id, "include_shortened": include_shortened}).mappings().all()]


def get_bowling_venues(db: Session, player_id: str, include_shortened: bool = True) -> list[dict]:
    ensure_eligible_player(db, player_id)
    sql = text(f"""
        WITH filtered AS (
            SELECT
                pbms.*,
                COALESCE(va.canonical_name, pbms.venue) AS canonical_venue
            FROM player_bowling_match_stats pbms
            LEFT JOIN venue_aliases va ON pbms.venue = va.original_name
            WHERE pbms.player_id = :player_id
              AND (:include_shortened OR NOT pbms.is_shortened_innings)
        )
        SELECT canonical_venue AS venue, {_SPLIT_SELECT}
        FROM filtered
        GROUP BY canonical_venue
        ORDER BY wickets DESC, runs_conceded ASC, canonical_venue ASC NULLS LAST
    """)
    return [dict(r) for r in db.execute(sql, {"player_id": player_id, "include_shortened": include_shortened}).mappings().all()]


def get_bowling_innings_type(db: Session, player_id: str, include_shortened: bool = True) -> list[dict]:
    ensure_eligible_player(db, player_id)
    sql = text(f"""
        WITH filtered AS (
            SELECT
                pbms.*,
                CASE WHEN pbms.innings_number = 1 THEN 'bowling_first' ELSE 'defending' END AS innings_type
            FROM player_bowling_match_stats pbms
            WHERE pbms.player_id = :player_id
              AND (:include_shortened OR NOT pbms.is_shortened_innings)
        )
        SELECT innings_type, innings_number::int AS innings_number, {_SPLIT_SELECT}
        FROM filtered
        GROUP BY innings_type, innings_number
        ORDER BY innings_number ASC
    """)
    return [dict(r) for r in db.execute(sql, {"player_id": player_id, "include_shortened": include_shortened}).mappings().all()]


def get_bowling_wicket_types(db: Session, player_id: str, include_shortened: bool = True) -> dict:
    player = ensure_eligible_player(db, player_id)
    totals = db.execute(
        text("""
            SELECT
                COUNT(*)::int AS innings,
                COALESCE(SUM(wickets), 0)::int AS wickets
            FROM player_bowling_match_stats
            WHERE player_id = :player_id
              AND (:include_shortened OR NOT is_shortened_innings)
        """),
        {"player_id": player_id, "include_shortened": include_shortened},
    ).mappings().first()

    innings = totals["innings"]
    wickets = totals["wickets"]

    rows = db.execute(
        text(f"""
            SELECT
                w.kind_of_wicket AS wicket_type,
                COUNT(*)::int AS count,
                ROUND(100.0 * COUNT(*)::numeric / NULLIF(:wickets, 0), 2) AS percentage_of_wickets
            FROM wickets w
            JOIN match_squads ms
              ON ms.match_id = w.match_id AND ms.player_name = w.bowler
            JOIN match_innings mi
              ON mi.match_id = w.match_id AND mi.innings_number = w.innings_number
            WHERE ms.player_id = :player_id
              AND w.innings_number <= {REGULAR_INNINGS}
              AND w.kind_of_wicket IN {BOWLER_WICKETS}
              AND (:include_shortened OR mi.phase_eligibility = 'full_20')
            GROUP BY w.kind_of_wicket
            ORDER BY count DESC, w.kind_of_wicket ASC
        """),
        {
            "player_id": player_id,
            "include_shortened": include_shortened,
            "wickets": wickets,
        },
    ).mappings().all()

    return {
        "player_id": player["player_id"],
        "player_name": player["player_name"],
        "innings": innings,
        "wickets": wickets,
        "breakdown": [dict(r) for r in rows],
    }


def get_bowling_discipline(db: Session, player_id: str, include_shortened: bool = True) -> dict:
    player = ensure_eligible_player(db, player_id)
    row = db.execute(
        text("""
            SELECT
                COUNT(*)::int AS innings,
                COALESCE(SUM(legal_balls), 0)::int AS legal_balls,
                COALESCE(SUM(total_deliveries), 0)::int AS total_deliveries,
                (COALESCE(SUM(wides_balls), 0) + COALESCE(SUM(noballs_balls), 0))::int AS illegal_deliveries,
                COALESCE(SUM(wides_balls), 0)::int AS wides_balls,
                COALESCE(SUM(wides_runs), 0)::int AS wides_runs,
                COALESCE(SUM(noballs_balls), 0)::int AS noballs_balls,
                COALESCE(SUM(noballs_runs), 0)::int AS noballs_runs,
                ROUND(100.0 * SUM(legal_balls)::numeric / NULLIF(SUM(total_deliveries), 0), 2) AS legal_delivery_percentage,
                ROUND(100.0 * SUM(wides_balls)::numeric / NULLIF(SUM(total_deliveries), 0), 2) AS wide_delivery_percentage,
                ROUND(100.0 * SUM(noballs_balls)::numeric / NULLIF(SUM(total_deliveries), 0), 2) AS noball_delivery_percentage,
                COALESCE(SUM(fours_conceded), 0)::int AS fours_conceded,
                COALESCE(SUM(sixes_conceded), 0)::int AS sixes_conceded,
                ROUND(
                    100.0 * (SUM(fours_conceded) + SUM(sixes_conceded))::numeric
                    / NULLIF(SUM(legal_balls) + SUM(noballs_balls), 0),
                    2
                ) AS boundary_ball_pct_conceded,
                COALESCE(SUM(dot_balls), 0)::int AS dot_balls,
                COALESCE(SUM(strict_dot_balls), 0)::int AS strict_dot_balls,
                ROUND(100.0 * SUM(dot_balls)::numeric / NULLIF(SUM(legal_balls), 0), 2) AS dot_ball_percentage,
                ROUND(100.0 * SUM(strict_dot_balls)::numeric / NULLIF(SUM(legal_balls), 0), 2) AS strict_dot_ball_percentage
            FROM player_bowling_match_stats
            WHERE player_id = :player_id
              AND (:include_shortened OR NOT is_shortened_innings)
        """),
        {"player_id": player_id, "include_shortened": include_shortened},
    ).mappings().first()

    return {
        "player_id": player["player_id"],
        "player_name": player["player_name"],
        **dict(row),
    }


def get_bowling_best_performances(
    db: Session,
    player_id: str,
    *,
    limit: int = 10,
    season: str | None = None,
    include_shortened: bool = True,
) -> list[dict]:
    ensure_eligible_player(db, player_id)
    where_clauses = [
        "pbms.player_id = :player_id",
        "(:include_shortened OR NOT pbms.is_shortened_innings)",
    ]
    params: dict = {"player_id": player_id, "include_shortened": include_shortened, "limit": limit}
    if season is not None:
        where_clauses.append("pbms.season = :season")
        params["season"] = season

    sql = text(f"""
        SELECT
            pbms.match_id,
            m.match_date,
            pbms.season,
            COALESCE(ta_bowl.canonical_name, {_BOWLING_TEAM_EXPR}) AS bowling_team,
            COALESCE(ta_opp.canonical_name, pbms.opponent) AS opponent,
            COALESCE(va.canonical_name, pbms.venue) AS venue,
            pbms.wickets::int AS wickets,
            pbms.runs_conceded,
            pbms.legal_balls,
            CONCAT(pbms.legal_balls / 6, '.', pbms.legal_balls % 6) AS overs,
            pbms.maidens::int AS maidens,
            pbms.economy,
            pbms.strike_rate,
            pbms.is_shortened_innings
        FROM player_bowling_match_stats pbms
        JOIN matches m ON m.match_id = pbms.match_id
        JOIN match_innings mi ON mi.match_id = pbms.match_id AND mi.innings_number = pbms.innings_number
        LEFT JOIN team_aliases ta_bowl ON ({_BOWLING_TEAM_EXPR}) = ta_bowl.original_name
        LEFT JOIN team_aliases ta_opp ON pbms.opponent = ta_opp.original_name
        LEFT JOIN venue_aliases va ON pbms.venue = va.original_name
        WHERE {" AND ".join(where_clauses)}
        ORDER BY
            pbms.wickets DESC,
            pbms.runs_conceded ASC,
            pbms.legal_balls ASC,
            m.match_date DESC NULLS LAST,
            pbms.match_id DESC
        LIMIT :limit
    """)
    return [dict(r) for r in db.execute(sql, params).mappings().all()]


def get_bowling_innings(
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
    min_wickets: int | None = None,
) -> tuple[int, list[dict]]:
    ensure_eligible_player(db, player_id)

    where_clauses = [
        "pbms.player_id = :player_id",
        "(:include_shortened OR NOT pbms.is_shortened_innings)",
    ]
    params: dict = {"player_id": player_id, "include_shortened": include_shortened}

    if season is not None:
        where_clauses.append("pbms.season = :season")
        params["season"] = season
    if opponent is not None:
        where_clauses.append(
            "COALESCE(ta_opp.canonical_name, pbms.opponent) = "
            "COALESCE((SELECT canonical_name FROM team_aliases WHERE original_name = :opponent), :opponent)"
        )
        params["opponent"] = opponent
    if venue is not None:
        where_clauses.append(
            "COALESCE(va.canonical_name, pbms.venue) = "
            "COALESCE((SELECT canonical_name FROM venue_aliases WHERE original_name = :venue), :venue)"
        )
        params["venue"] = venue
    if innings_type is not None:
        where_clauses.append("pbms.innings_number = :innings_number")
        params["innings_number"] = 1 if innings_type == "bowling_first" else 2
    if min_wickets is not None:
        where_clauses.append("pbms.wickets >= :min_wickets")
        params["min_wickets"] = min_wickets

    where_sql = " AND ".join(where_clauses)
    order_sql = (
        "m.match_date ASC NULLS LAST, pbms.match_id ASC"
        if sort == "asc"
        else "m.match_date DESC NULLS LAST, pbms.match_id DESC"
    )

    from_sql = f"""
        FROM player_bowling_match_stats pbms
        JOIN matches m ON m.match_id = pbms.match_id
        JOIN match_innings mi ON mi.match_id = pbms.match_id AND mi.innings_number = pbms.innings_number
        LEFT JOIN team_aliases ta_bowl ON ({_BOWLING_TEAM_EXPR}) = ta_bowl.original_name
        LEFT JOIN team_aliases ta_opp ON pbms.opponent = ta_opp.original_name
        LEFT JOIN venue_aliases va ON pbms.venue = va.original_name
    """

    total = db.execute(
        text(f"SELECT COUNT(*)::int {from_sql} WHERE {where_sql}"),
        params,
    ).scalar_one()

    rows = db.execute(
        text(f"""
            SELECT
                pbms.match_id,
                m.match_date,
                pbms.season,
                COALESCE(ta_bowl.canonical_name, {_BOWLING_TEAM_EXPR}) AS bowling_team,
                COALESCE(ta_opp.canonical_name, pbms.opponent) AS opponent,
                COALESCE(va.canonical_name, pbms.venue) AS venue,
                pbms.innings_number::int AS innings_number,
                CASE WHEN pbms.innings_number = 1 THEN 'bowling_first' ELSE 'defending' END AS innings_type,
                pbms.legal_balls,
                pbms.total_deliveries,
                CONCAT(pbms.legal_balls / 6, '.', pbms.legal_balls % 6) AS overs,
                pbms.runs_conceded,
                pbms.wickets::int AS wickets,
                pbms.maidens::int AS maidens,
                pbms.dot_balls,
                pbms.strict_dot_balls,
                ROUND(100.0 * pbms.dot_balls::numeric / NULLIF(pbms.legal_balls, 0), 2) AS dot_ball_percentage,
                ROUND(100.0 * pbms.strict_dot_balls::numeric / NULLIF(pbms.legal_balls, 0), 2) AS strict_dot_ball_percentage,
                pbms.fours_conceded,
                pbms.sixes_conceded,
                ROUND(
                    100.0 * (pbms.fours_conceded + pbms.sixes_conceded)::numeric
                    / NULLIF(pbms.legal_balls + pbms.noballs_balls, 0),
                    2
                ) AS boundary_ball_pct_conceded,
                pbms.wides_balls,
                pbms.wides_runs,
                pbms.noballs_balls,
                pbms.noballs_runs,
                pbms.average,
                pbms.economy,
                pbms.strike_rate,
                pbms.is_shortened_innings
            {from_sql}
            WHERE {where_sql}
            ORDER BY {order_sql}
            OFFSET :skip
            LIMIT :limit
        """),
        {**params, "skip": skip, "limit": limit},
    ).mappings().all()

    return total, [dict(r) for r in rows]
