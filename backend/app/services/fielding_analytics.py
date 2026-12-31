"""Reusable SQL-backed fielding analytics service reading verified Phase 3 tables."""
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.cricket import REGULAR_INNINGS
from app.services.batting_analytics import ensure_eligible_player

_FIELDING_TEAM_EXPR = "CASE WHEN m.team_1 = mi.batting_team THEN m.team_2 ELSE m.team_1 END"

_EVENTS_CTE = f"""
ro_counts AS (
    SELECT wf2.wicket_id, COUNT(wf2.fielder_id) AS fielder_cnt
    FROM wicket_fielders wf2
    JOIN wickets w2 ON w2.wicket_id = wf2.wicket_id
    WHERE w2.innings_number <= {REGULAR_INNINGS}
      AND w2.kind_of_wicket = 'run out'
      AND wf2.wicket_id IN (SELECT wicket_id FROM wicket_fielders WHERE fielder_id = :player_id)
    GROUP BY wf2.wicket_id
),
events AS (
    SELECT
        w.match_id,
        w.innings_number,
        w.kind_of_wicket,
        wf.is_substitute,
        CASE WHEN w.kind_of_wicket = 'caught' AND NOT wf.is_substitute THEN 1 ELSE 0 END AS catches_primary,
        CASE WHEN w.kind_of_wicket = 'caught' AND wf.is_substitute THEN 1 ELSE 0 END AS catches_substitute,
        0 AS catches_cnb,
        CASE WHEN w.kind_of_wicket = 'stumped' AND NOT wf.is_substitute THEN 1 ELSE 0 END AS stumpings_primary,
        CASE WHEN w.kind_of_wicket = 'stumped' AND wf.is_substitute THEN 1 ELSE 0 END AS stumpings_substitute,
        CASE WHEN w.kind_of_wicket = 'run out' AND rc.fielder_cnt = 1 AND NOT wf.is_substitute THEN 1 ELSE 0 END AS run_outs_solo_primary,
        CASE WHEN w.kind_of_wicket = 'run out' AND rc.fielder_cnt = 1 AND wf.is_substitute THEN 1 ELSE 0 END AS run_outs_solo_substitute,
        CASE WHEN w.kind_of_wicket = 'run out' AND rc.fielder_cnt >= 2 AND NOT wf.is_substitute THEN 1 ELSE 0 END AS run_outs_assisted_primary,
        CASE WHEN w.kind_of_wicket = 'run out' AND rc.fielder_cnt >= 2 AND wf.is_substitute THEN 1 ELSE 0 END AS run_outs_assisted_substitute
    FROM wicket_fielders wf
    JOIN wickets w ON w.wicket_id = wf.wicket_id
    LEFT JOIN ro_counts rc ON rc.wicket_id = w.wicket_id
    WHERE wf.fielder_id = :player_id
      AND w.innings_number <= {REGULAR_INNINGS}
      AND w.kind_of_wicket IN ('caught', 'stumped', 'run out')

    UNION ALL

    SELECT
        w.match_id,
        w.innings_number,
        w.kind_of_wicket,
        FALSE AS is_substitute,
        0, 0, 1,
        0, 0,
        0, 0, 0, 0
    FROM wickets w
    JOIN match_squads ms
      ON ms.match_id = w.match_id AND ms.player_name = w.bowler
    WHERE ms.player_id = :player_id
      AND w.innings_number <= {REGULAR_INNINGS}
      AND w.kind_of_wicket = 'caught and bowled'
)
"""

_SUM_SELECT = """
    COALESCE(SUM(catches_primary), 0)::int AS catches_primary,
    COALESCE(SUM(catches_substitute), 0)::int AS catches_substitute,
    COALESCE(SUM(catches_cnb), 0)::int AS catches_cnb,
    COALESCE(SUM(catches_primary + catches_cnb + catches_substitute), 0)::int AS catches_total,
    COALESCE(SUM(stumpings_primary), 0)::int AS stumpings_primary,
    COALESCE(SUM(stumpings_substitute), 0)::int AS stumpings_substitute,
    COALESCE(SUM(stumpings_primary + stumpings_substitute), 0)::int AS stumpings_total,
    COALESCE(SUM(run_outs_solo_primary), 0)::int AS run_outs_solo_primary,
    COALESCE(SUM(run_outs_solo_substitute), 0)::int AS run_outs_solo_substitute,
    COALESCE(SUM(run_outs_assisted_primary), 0)::int AS run_outs_assisted_primary,
    COALESCE(SUM(run_outs_assisted_substitute), 0)::int AS run_outs_assisted_substitute,
    COALESCE(SUM(run_outs_solo_primary + run_outs_assisted_primary), 0)::int AS run_outs_total_primary,
    COALESCE(SUM(run_outs_solo_substitute + run_outs_assisted_substitute), 0)::int AS run_outs_total_substitute,
    COALESCE(SUM(run_outs_solo_primary + run_outs_solo_substitute + run_outs_assisted_primary + run_outs_assisted_substitute), 0)::int AS run_outs_total,
    COALESCE(SUM(catches_primary + catches_cnb + stumpings_primary + run_outs_solo_primary + run_outs_assisted_primary), 0)::int AS involvements_primary,
    COALESCE(SUM(catches_substitute + stumpings_substitute + run_outs_solo_substitute + run_outs_assisted_substitute), 0)::int AS involvements_substitute,
    COALESCE(SUM(
        catches_primary + catches_substitute + catches_cnb
        + stumpings_primary + stumpings_substitute
        + run_outs_solo_primary + run_outs_solo_substitute
        + run_outs_assisted_primary + run_outs_assisted_substitute
    ), 0)::int AS involvements_total
"""


def get_fielding_overview(db: Session, player_id: str) -> dict:
    player = ensure_eligible_player(db, player_id)
    matches = db.execute(
        text("SELECT COALESCE((SELECT matches FROM player_career_stats WHERE player_id = :player_id), 0)::int"),
        {"player_id": player_id},
    ).scalar_one()

    row = db.execute(
        text("""
            SELECT
                catches_primary,
                catches_substitute,
                catches_cnb,
                catches_total,
                stumpings_primary,
                stumpings_substitute,
                stumpings_total,
                run_outs_solo_primary,
                run_outs_solo_substitute,
                run_outs_assisted_primary,
                run_outs_assisted_substitute,
                run_outs_total_primary,
                run_outs_total_substitute,
                run_outs_total,
                (catches_primary + catches_cnb + stumpings_primary + run_outs_total_primary)::int AS involvements_primary,
                (catches_substitute + stumpings_substitute + run_outs_total_substitute)::int AS involvements_substitute,
                involvements_total
            FROM player_fielding_career_stats
            WHERE player_id = :player_id
        """),
        {"player_id": player_id},
    ).mappings().first()

    if row is None:
        return {
            "player_id": player["player_id"],
            "player_name": player["player_name"],
            "matches": matches,
            "matches_with_involvements": 0,
            "catches_primary": 0,
            "catches_substitute": 0,
            "catches_cnb": 0,
            "catches_total": 0,
            "stumpings_primary": 0,
            "stumpings_substitute": 0,
            "stumpings_total": 0,
            "run_outs_solo_primary": 0,
            "run_outs_solo_substitute": 0,
            "run_outs_assisted_primary": 0,
            "run_outs_assisted_substitute": 0,
            "run_outs_total_primary": 0,
            "run_outs_total_substitute": 0,
            "run_outs_total": 0,
            "involvements_primary": 0,
            "involvements_substitute": 0,
            "involvements_total": 0,
        }

    matches_with_involvements = db.execute(
        text(f"WITH {_EVENTS_CTE} SELECT COUNT(DISTINCT match_id)::int FROM events"),
        {"player_id": player_id},
    ).scalar_one()

    return {
        "player_id": player["player_id"],
        "player_name": player["player_name"],
        "matches": matches,
        "matches_with_involvements": matches_with_involvements,
        **dict(row),
    }


def get_fielding_seasons(db: Session, player_id: str, include_shortened: bool = True) -> list[dict]:
    ensure_eligible_player(db, player_id)
    sql = text(f"""
        WITH {_EVENTS_CTE}
        SELECT
            m.season,
            {_SUM_SELECT}
        FROM events e
        JOIN matches m ON m.match_id = e.match_id
        JOIN match_innings mi ON mi.match_id = e.match_id AND mi.innings_number = e.innings_number
        WHERE (:include_shortened OR mi.phase_eligibility = 'full_20')
        GROUP BY m.season
        ORDER BY m.season ASC
    """)
    return [dict(r) for r in db.execute(sql, {"player_id": player_id, "include_shortened": include_shortened}).mappings().all()]


def get_fielding_opponents(db: Session, player_id: str, include_shortened: bool = True) -> list[dict]:
    ensure_eligible_player(db, player_id)
    sql = text(f"""
        WITH {_EVENTS_CTE}
        SELECT
            COALESCE(ta.canonical_name, mi.batting_team) AS opponent,
            {_SUM_SELECT}
        FROM events e
        JOIN match_innings mi ON mi.match_id = e.match_id AND mi.innings_number = e.innings_number
        LEFT JOIN team_aliases ta ON mi.batting_team = ta.original_name
        WHERE (:include_shortened OR mi.phase_eligibility = 'full_20')
        GROUP BY COALESCE(ta.canonical_name, mi.batting_team)
        ORDER BY involvements_total DESC, opponent ASC
    """)
    return [dict(r) for r in db.execute(sql, {"player_id": player_id, "include_shortened": include_shortened}).mappings().all()]


def get_fielding_venues(db: Session, player_id: str, include_shortened: bool = True) -> list[dict]:
    ensure_eligible_player(db, player_id)
    sql = text(f"""
        WITH {_EVENTS_CTE}
        SELECT
            COALESCE(va.canonical_name, m.venue) AS venue,
            {_SUM_SELECT}
        FROM events e
        JOIN matches m ON m.match_id = e.match_id
        JOIN match_innings mi ON mi.match_id = e.match_id AND mi.innings_number = e.innings_number
        LEFT JOIN venue_aliases va ON m.venue = va.original_name
        WHERE (:include_shortened OR mi.phase_eligibility = 'full_20')
        GROUP BY COALESCE(va.canonical_name, m.venue)
        ORDER BY involvements_total DESC, venue ASC NULLS LAST
    """)
    return [dict(r) for r in db.execute(sql, {"player_id": player_id, "include_shortened": include_shortened}).mappings().all()]


def get_fielding_dismissal_types(db: Session, player_id: str, include_shortened: bool = True) -> dict:
    player = ensure_eligible_player(db, player_id)
    row = db.execute(
        text(f"""
            WITH {_EVENTS_CTE}
            SELECT
                COALESCE(SUM(catches_primary), 0)::int AS catches_primary,
                COALESCE(SUM(catches_substitute), 0)::int AS catches_substitute,
                COALESCE(SUM(catches_cnb), 0)::int AS catches_cnb,
                COALESCE(SUM(stumpings_primary), 0)::int AS stumpings_primary,
                COALESCE(SUM(stumpings_substitute), 0)::int AS stumpings_substitute,
                COALESCE(SUM(run_outs_solo_primary), 0)::int AS run_outs_solo_primary,
                COALESCE(SUM(run_outs_solo_substitute), 0)::int AS run_outs_solo_substitute,
                COALESCE(SUM(run_outs_assisted_primary), 0)::int AS run_outs_assisted_primary,
                COALESCE(SUM(run_outs_assisted_substitute), 0)::int AS run_outs_assisted_substitute
            FROM events e
            JOIN match_innings mi ON mi.match_id = e.match_id AND mi.innings_number = e.innings_number
            WHERE (:include_shortened OR mi.phase_eligibility = 'full_20')
        """),
        {"player_id": player_id, "include_shortened": include_shortened},
    ).mappings().first()

    raw_categories = [
        ("caught", row["catches_primary"], row["catches_substitute"]),
        ("caught and bowled", row["catches_cnb"], 0),
        ("stumped", row["stumpings_primary"], row["stumpings_substitute"]),
        ("run out (solo)", row["run_outs_solo_primary"], row["run_outs_solo_substitute"]),
        ("run out (assisted)", row["run_outs_assisted_primary"], row["run_outs_assisted_substitute"]),
    ]
    total = sum(p + s for _cat, p, s in raw_categories)

    breakdown_sql = text("""
        SELECT
            category,
            count,
            primary_count,
            substitute_count,
            ROUND(100.0 * count::numeric / NULLIF(:total, 0), 2) AS percentage_of_involvements
        FROM (VALUES
            ('caught', :c_p + :c_s, :c_p, :c_s),
            ('caught and bowled', :cnb, :cnb, 0),
            ('stumped', :s_p + :s_s, :s_p, :s_s),
            ('run out (solo)', :ros_p + :ros_s, :ros_p, :ros_s),
            ('run out (assisted)', :roa_p + :roa_s, :roa_p, :roa_s)
        ) AS t(category, count, primary_count, substitute_count)
        WHERE count > 0
        ORDER BY count DESC, category ASC
    """)
    breakdown = [
        dict(r)
        for r in db.execute(
            breakdown_sql,
            {
                "total": total,
                "c_p": row["catches_primary"],
                "c_s": row["catches_substitute"],
                "cnb": row["catches_cnb"],
                "s_p": row["stumpings_primary"],
                "s_s": row["stumpings_substitute"],
                "ros_p": row["run_outs_solo_primary"],
                "ros_s": row["run_outs_solo_substitute"],
                "roa_p": row["run_outs_assisted_primary"],
                "roa_s": row["run_outs_assisted_substitute"],
            },
        ).mappings().all()
    ]

    return {
        "player_id": player["player_id"],
        "player_name": player["player_name"],
        "involvements_total": total,
        "breakdown": breakdown,
    }


def get_fielding_matches(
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
    attribution: str | None = None,
    min_involvements: int | None = None,
) -> tuple[int, list[dict]]:
    ensure_eligible_player(db, player_id)

    where_clauses = ["(:include_shortened OR mi.phase_eligibility = 'full_20')"]
    params: dict = {"player_id": player_id, "include_shortened": include_shortened}

    if season is not None:
        where_clauses.append("m.season = :season")
        params["season"] = season
    if opponent is not None:
        where_clauses.append(
            "COALESCE(ta_opp.canonical_name, mi.batting_team) = "
            "COALESCE((SELECT canonical_name FROM team_aliases WHERE original_name = :opponent), :opponent)"
        )
        params["opponent"] = opponent
    if venue is not None:
        where_clauses.append(
            "COALESCE(va.canonical_name, m.venue) = "
            "COALESCE((SELECT canonical_name FROM venue_aliases WHERE original_name = :venue), :venue)"
        )
        params["venue"] = venue
    if attribution == "primary":
        where_clauses.append("NOT e.is_substitute")
    elif attribution == "substitute":
        where_clauses.append("e.is_substitute")

    having_sql = ""
    if min_involvements is not None:
        having_sql = (
            "HAVING SUM("
            "catches_primary + catches_substitute + catches_cnb "
            "+ stumpings_primary + stumpings_substitute "
            "+ run_outs_solo_primary + run_outs_solo_substitute "
            "+ run_outs_assisted_primary + run_outs_assisted_substitute"
            ") >= :min_involvements"
        )
        params["min_involvements"] = min_involvements

    where_sql = " AND ".join(where_clauses)
    order_sql = (
        "match_date ASC NULLS LAST, match_id ASC"
        if sort == "asc"
        else "match_date DESC NULLS LAST, match_id DESC"
    )

    grouped_cte = f"""
        WITH {_EVENTS_CTE},
        grouped AS (
            SELECT
                e.match_id,
                m.match_date,
                m.season,
                COALESCE(ta_fld.canonical_name, {_FIELDING_TEAM_EXPR}) AS fielding_team,
                COALESCE(ta_opp.canonical_name, mi.batting_team) AS opponent,
                COALESCE(va.canonical_name, m.venue) AS venue,
                e.innings_number::int AS innings_number,
                (mi.phase_eligibility <> 'full_20') AS is_shortened_innings,
                {_SUM_SELECT}
            FROM events e
            JOIN matches m ON m.match_id = e.match_id
            JOIN match_innings mi ON mi.match_id = e.match_id AND mi.innings_number = e.innings_number
            LEFT JOIN team_aliases ta_fld ON ({_FIELDING_TEAM_EXPR}) = ta_fld.original_name
            LEFT JOIN team_aliases ta_opp ON mi.batting_team = ta_opp.original_name
            LEFT JOIN venue_aliases va ON m.venue = va.original_name
            WHERE {where_sql}
            GROUP BY
                e.match_id,
                m.match_date,
                m.season,
                COALESCE(ta_fld.canonical_name, {_FIELDING_TEAM_EXPR}),
                COALESCE(ta_opp.canonical_name, mi.batting_team),
                COALESCE(va.canonical_name, m.venue),
                e.innings_number,
                (mi.phase_eligibility <> 'full_20')
            {having_sql}
        )
    """

    total = db.execute(
        text(f"{grouped_cte} SELECT COUNT(*)::int FROM grouped"),
        params,
    ).scalar_one()

    rows = db.execute(
        text(f"{grouped_cte} SELECT * FROM grouped ORDER BY {order_sql} OFFSET :skip LIMIT :limit"),
        {**params, "skip": skip, "limit": limit},
    ).mappings().all()

    return total, [dict(r) for r in rows]
