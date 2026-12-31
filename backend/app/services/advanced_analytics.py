"""Reusable SQL-backed service for Step 3F: matchups, phase-wise splits, form, and consistency."""
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.cricket import BOWLER_WICKETS, NOT_A_DISMISSAL, REGULAR_INNINGS
from app.services.batting_analytics import ensure_eligible_player

_BATTING_MATCHUP_SORTS = {
    "runs": "runs",
    "balls_faced": "balls_faced",
    "dismissals": "dismissals",
    "strike_rate": "batting_strike_rate",
    "average": "batting_average",
}
_BOWLING_MATCHUP_SORTS = {
    "wickets": "dismissals",
    "legal_balls": "legal_balls",
    "runs_conceded": "runs_conceded",
    "economy": "bowling_economy",
    "bowling_average": "bowling_average",
    "bowling_strike_rate": "bowling_strike_rate",
}
_PHASE_ORDER = ("powerplay", "middle", "death")
_DEATH_START_OVER = 15  # Overs 15..19 (last 5 overs) of a full 20-over innings.

_SAMPLE_TIER_SQL = """
    CASE
        WHEN balls_faced < 12 THEN 'very_small'
        WHEN balls_faced < 30 THEN 'small'
        WHEN balls_faced < 60 THEN 'moderate'
        ELSE 'larger'
    END
"""


def _get_matchups(
    db: Session,
    player_id: str,
    *,
    role: str,
    skip: int = 0,
    limit: int = 50,
    min_balls: int = 0,
    season: str | None = None,
    opponent_id: str | None = None,
    sort: str = "runs",
    order: str = "desc",
) -> tuple[int, list[dict]]:
    ensure_eligible_player(db, player_id)

    is_batting = role == "batting"
    self_col = "bat_ms.player_id" if is_batting else "bowl_ms.player_id"
    opp_col = "bowl_ms.player_id" if is_batting else "bat_ms.player_id"
    w_self_col = "wbat_ms.player_id" if is_batting else "wbowl_ms.player_id"
    w_opp_col = "wbowl_ms.player_id" if is_batting else "wbat_ms.player_id"
    min_col = "balls_faced" if is_batting else "legal_balls"

    sort_map = _BATTING_MATCHUP_SORTS if is_batting else _BOWLING_MATCHUP_SORTS
    sort_col = sort_map[sort]
    sort_dir = "ASC" if order == "asc" else "DESC"

    season_filter = "AND m.season = :season" if season is not None else ""
    opp_filter = f"AND {opp_col} = :opponent_id" if opponent_id is not None else ""
    w_opp_filter = f"AND {w_opp_col} = :opponent_id" if opponent_id is not None else ""

    params: dict = {"player_id": player_id, "min_balls": min_balls}
    if season is not None:
        params["season"] = season
    if opponent_id is not None:
        params["opponent_id"] = opponent_id

    cte_sql = f"""
        WITH del_agg AS (
            SELECT
                {opp_col} AS opponent_id,
                COUNT(DISTINCT d.match_id)::int AS matches,
                COUNT(*)::int AS total_deliveries,
                COUNT(*) FILTER (WHERE d.wides = 0 AND d.noballs = 0)::int AS legal_balls,
                COUNT(*) FILTER (WHERE d.wides = 0)::int AS balls_faced,
                COALESCE(SUM(d.batter_runs), 0)::int AS runs,
                COALESCE(SUM(d.batter_runs + d.wides + d.noballs), 0)::int AS runs_conceded,
                COUNT(*) FILTER (WHERE d.batter_runs = 4 AND NOT d.non_boundary)::int AS fours,
                COUNT(*) FILTER (WHERE d.batter_runs = 6 AND NOT d.non_boundary)::int AS sixes,
                COUNT(*) FILTER (WHERE d.wides = 0 AND d.batter_runs = 0)::int AS batting_dot_balls,
                COUNT(*) FILTER (WHERE d.wides = 0 AND d.noballs = 0 AND d.batter_runs = 0)::int AS bowler_dot_balls,
                COUNT(*) FILTER (WHERE d.wides = 0 AND d.noballs = 0 AND d.total_runs = 0)::int AS strict_dot_balls
            FROM match_squads {"bat_ms" if is_batting else "bowl_ms"}
            JOIN matches m ON m.match_id = {("bat_ms" if is_batting else "bowl_ms")}.match_id
            JOIN deliveries d
              ON d.match_id = {("bat_ms" if is_batting else "bowl_ms")}.match_id
             AND d.{"batter" if is_batting else "bowler"} = {("bat_ms" if is_batting else "bowl_ms")}.player_name
             AND d.innings_number <= {REGULAR_INNINGS}
            JOIN match_squads {"bowl_ms" if is_batting else "bat_ms"}
              ON {("bowl_ms" if is_batting else "bat_ms")}.match_id = d.match_id
             AND {("bowl_ms" if is_batting else "bat_ms")}.player_name = d.{"bowler" if is_batting else "batter"}
            WHERE {self_col} = :player_id
              {season_filter}
              {opp_filter}
            GROUP BY {opp_col}
        ),
        wkt_agg AS (
            SELECT
                {w_opp_col} AS opponent_id,
                COUNT(*)::int AS dismissals
            FROM match_squads {"wbat_ms" if is_batting else "wbowl_ms"}
            JOIN matches m ON m.match_id = {("wbat_ms" if is_batting else "wbowl_ms")}.match_id
            JOIN wickets w
              ON w.match_id = {("wbat_ms" if is_batting else "wbowl_ms")}.match_id
             AND w.{"batter_out" if is_batting else "bowler"} = {("wbat_ms" if is_batting else "wbowl_ms")}.player_name
             AND w.innings_number <= {REGULAR_INNINGS}
             AND w.kind_of_wicket IN {BOWLER_WICKETS}
            JOIN match_squads {"wbowl_ms" if is_batting else "wbat_ms"}
              ON {("wbowl_ms" if is_batting else "wbat_ms")}.match_id = w.match_id
             AND {("wbowl_ms" if is_batting else "wbat_ms")}.player_name = w.{"bowler" if is_batting else "batter_out"}
            WHERE {w_self_col} = :player_id
              {season_filter}
              {w_opp_filter}
            GROUP BY {w_opp_col}
        ),
        combined AS (
            SELECT
                d.opponent_id,
                p.player_name AS opponent_name,
                d.matches,
                d.total_deliveries,
                d.legal_balls,
                d.balls_faced,
                d.runs,
                d.runs_conceded,
                COALESCE(w.dismissals, 0)::int AS dismissals,
                d.fours,
                d.sixes,
                d.batting_dot_balls,
                d.bowler_dot_balls,
                d.strict_dot_balls,
                ROUND(100.0 * d.runs::numeric / NULLIF(d.balls_faced, 0), 2) AS batting_strike_rate,
                ROUND(d.runs::numeric / NULLIF(COALESCE(w.dismissals, 0), 0), 2) AS batting_average,
                ROUND(d.runs_conceded::numeric / NULLIF(COALESCE(w.dismissals, 0), 0), 2) AS bowling_average,
                ROUND(6.0 * d.runs_conceded::numeric / NULLIF(d.legal_balls, 0), 2) AS bowling_economy,
                ROUND(d.legal_balls::numeric / NULLIF(COALESCE(w.dismissals, 0), 0), 2) AS bowling_strike_rate,
                ROUND(100.0 * d.batting_dot_balls::numeric / NULLIF(d.balls_faced, 0), 2) AS batting_dot_ball_percentage,
                ROUND(100.0 * d.bowler_dot_balls::numeric / NULLIF(d.legal_balls, 0), 2) AS bowler_dot_ball_percentage,
                ROUND(100.0 * d.strict_dot_balls::numeric / NULLIF(d.legal_balls, 0), 2) AS strict_dot_ball_percentage,
                ROUND(100.0 * (d.fours + d.sixes)::numeric / NULLIF(d.balls_faced, 0), 2) AS boundary_percentage,
                ROUND(100.0 * (4 * d.fours + 6 * d.sixes)::numeric / NULLIF(d.runs, 0), 2) AS boundary_run_percentage,
                {_SAMPLE_TIER_SQL} AS sample_size_tier
            FROM del_agg d
            JOIN players p ON p.player_id = d.opponent_id
            LEFT JOIN wkt_agg w ON w.opponent_id = d.opponent_id
            WHERE d.{min_col} >= :min_balls
        )
    """

    total = db.execute(
        text(f"{cte_sql} SELECT COUNT(*)::int FROM combined"),
        params,
    ).scalar_one()

    rows = db.execute(
        text(
            f"{cte_sql} SELECT * FROM combined "
            f"ORDER BY {sort_col} {sort_dir} NULLS LAST, opponent_id ASC "
            f"OFFSET :skip LIMIT :limit"
        ),
        {**params, "skip": skip, "limit": limit},
    ).mappings().all()

    return total, [dict(r) for r in rows]


def get_batting_matchups(db: Session, player_id: str, **kwargs) -> tuple[int, list[dict]]:
    return _get_matchups(db, player_id, role="batting", **kwargs)


def get_bowling_matchups(db: Session, player_id: str, **kwargs) -> tuple[int, list[dict]]:
    return _get_matchups(db, player_id, role="bowling", **kwargs)


def _get_phase_cohort(db: Session, player_id: str, *, season: str | None) -> dict:
    season_join = "JOIN matches m ON m.match_id = mi.match_id" if season is not None else ""
    season_where = "AND m.season = :season" if season is not None else ""
    params: dict = {"player_id": player_id}
    if season is not None:
        params["season"] = season

    row = db.execute(
        text(f"""
            SELECT
                COUNT(*) FILTER (WHERE mi.phase_eligibility = 'shortened')::int AS excluded_shortened_innings,
                COUNT(*) FILTER (WHERE mi.phase_eligibility = 'abandoned_no_result')::int AS excluded_abandoned_innings,
                COUNT(*) FILTER (WHERE mi.is_super_over)::int AS excluded_super_over_innings,
                COUNT(*) FILTER (
                    WHERE mi.phase_eligibility = 'full_20'
                      AND mi.pp_to_resolution = 'expanded_trailing_zero'
                )::int AS pp_expanded_trailing_zero_innings
            FROM match_squads ms
            JOIN match_innings mi ON mi.match_id = ms.match_id
            {season_join}
            WHERE ms.player_id = :player_id
              {season_where}
        """),
        params,
    ).mappings().first()

    return {"cohort": "full_20", **dict(row)}


def get_batting_phases(db: Session, player_id: str, *, season: str | None = None) -> dict:
    player = ensure_eligible_player(db, player_id)
    cohort = _get_phase_cohort(db, player_id, season=season)

    season_where = "AND m.season = :season" if season is not None else ""
    params: dict = {"player_id": player_id}
    if season is not None:
        params["season"] = season

    # Compute exact delivery ordinal within each over for powerplay assignment.
    # For wickets, deduplicate with DISTINCT ON (wicket_id) so repeated ball_number labels never double-count.
    rows = db.execute(
        text(f"""
            WITH player_innings AS (
                SELECT DISTINCT ms.match_id, ms.player_name, mi.innings_number,
                                mi.pp_to_over_num, mi.pp_to_ball_seq
                FROM match_squads ms
                JOIN matches m ON m.match_id = ms.match_id
                JOIN match_innings mi ON mi.match_id = ms.match_id
                WHERE ms.player_id = :player_id
                  AND mi.phase_eligibility = 'full_20'
                  {season_where}
            ),
            del_pos AS (
                SELECT
                    d.match_id,
                    d.innings_number,
                    d.over_number,
                    d.ball_number,
                    d.delivery_seq,
                    d.batter,
                    d.non_striker,
                    d.bowler,
                    d.batter_runs,
                    d.wides,
                    d.non_boundary,
                    pi.player_name,
                    CASE
                        WHEN d.over_number < pi.pp_to_over_num
                          OR (d.over_number = pi.pp_to_over_num
                              AND ROW_NUMBER() OVER (
                                  PARTITION BY d.match_id, d.innings_number, d.over_number
                                  ORDER BY d.delivery_seq ASC
                              ) <= pi.pp_to_ball_seq)
                        THEN 'powerplay'
                        WHEN d.over_number >= {_DEATH_START_OVER} THEN 'death'
                        ELSE 'middle'
                    END AS phase
                FROM player_innings pi
                JOIN deliveries d
                  ON d.match_id = pi.match_id
                 AND d.innings_number = pi.innings_number
            ),
            bat_del AS (
                SELECT
                    phase,
                    COUNT(DISTINCT match_id)::int AS matches,
                    COUNT(DISTINCT (match_id, innings_number))::int AS innings,
                    COALESCE(SUM(batter_runs), 0)::int AS runs,
                    COUNT(*) FILTER (WHERE wides = 0)::int AS balls_faced,
                    COUNT(*) FILTER (WHERE batter_runs = 4 AND NOT non_boundary)::int AS fours,
                    COUNT(*) FILTER (WHERE batter_runs = 6 AND NOT non_boundary)::int AS sixes,
                    COUNT(*) FILTER (WHERE wides = 0 AND batter_runs = 0)::int AS dot_balls
                FROM del_pos
                WHERE batter = player_name
                GROUP BY phase
            ),
            wkt_resolved AS (
                SELECT DISTINCT ON (w.wicket_id)
                    w.wicket_id,
                    w.match_id,
                    w.innings_number,
                    dp.phase
                FROM player_innings pi
                JOIN wickets w
                  ON w.match_id = pi.match_id
                 AND w.innings_number = pi.innings_number
                 AND w.batter_out = pi.player_name
                 AND w.kind_of_wicket NOT IN {NOT_A_DISMISSAL}
                JOIN del_pos dp
                  ON dp.match_id = w.match_id
                 AND dp.innings_number = w.innings_number
                 AND dp.over_number = w.over_number
                 AND dp.ball_number = w.ball_number
                 AND (dp.batter = w.batter_out OR dp.non_striker = w.batter_out)
                 AND dp.bowler = w.bowler
                ORDER BY
                    w.wicket_id,
                    CASE
                        WHEN w.kind_of_wicket IN ('stumped', 'hit wicket', 'run out') THEN 0
                        WHEN dp.wides = 0 THEN 0
                        ELSE 1
                    END ASC,
                    dp.delivery_seq DESC
            ),
            bat_wkt AS (
                SELECT phase, COUNT(*)::int AS dismissals
                FROM wkt_resolved
                GROUP BY phase
            ),
            all_phases AS (
                SELECT DISTINCT match_id, innings_number, phase FROM del_pos WHERE batter = player_name
                UNION
                SELECT DISTINCT match_id, innings_number, phase FROM wkt_resolved
            ),
            phase_presence AS (
                SELECT phase,
                       COUNT(DISTINCT match_id)::int AS matches,
                       COUNT(DISTINCT (match_id, innings_number))::int AS innings
                FROM all_phases
                GROUP BY phase
            )
            SELECT
                pp.phase,
                pp.matches,
                pp.innings,
                COALESCE(bd.runs, 0)::int AS runs,
                COALESCE(bd.balls_faced, 0)::int AS balls_faced,
                COALESCE(bw.dismissals, 0)::int AS dismissals,
                ROUND(COALESCE(bd.runs, 0)::numeric / NULLIF(COALESCE(bw.dismissals, 0), 0), 2) AS average,
                ROUND(100.0 * COALESCE(bd.runs, 0)::numeric / NULLIF(COALESCE(bd.balls_faced, 0), 0), 2) AS strike_rate,
                COALESCE(bd.fours, 0)::int AS fours,
                COALESCE(bd.sixes, 0)::int AS sixes,
                COALESCE(bd.dot_balls, 0)::int AS dot_balls,
                ROUND(100.0 * COALESCE(bd.dot_balls, 0)::numeric / NULLIF(COALESCE(bd.balls_faced, 0), 0), 2) AS dot_ball_percentage,
                ROUND(100.0 * (COALESCE(bd.fours, 0) + COALESCE(bd.sixes, 0))::numeric / NULLIF(COALESCE(bd.balls_faced, 0), 0), 2) AS boundary_percentage,
                ROUND(100.0 * (4 * COALESCE(bd.fours, 0) + 6 * COALESCE(bd.sixes, 0))::numeric / NULLIF(COALESCE(bd.runs, 0), 0), 2) AS boundary_run_percentage,
                COALESCE(bd.balls_faced, 0)::int AS sample_size
            FROM phase_presence pp
            LEFT JOIN bat_del bd ON bd.phase = pp.phase
            LEFT JOIN bat_wkt bw ON bw.phase = pp.phase
        """),
        params,
    ).mappings().all()

    by_phase = {r["phase"]: dict(r) for r in rows}
    phases = [by_phase[p] for p in _PHASE_ORDER if p in by_phase]
    return {
        "player_id": player["player_id"],
        "player_name": player["player_name"],
        **cohort,
        "phases": phases,
    }


def get_bowling_phases(db: Session, player_id: str, *, season: str | None = None) -> dict:
    player = ensure_eligible_player(db, player_id)
    cohort = _get_phase_cohort(db, player_id, season=season)

    season_where = "AND m.season = :season" if season is not None else ""
    params: dict = {"player_id": player_id}
    if season is not None:
        params["season"] = season

    rows = db.execute(
        text(f"""
            WITH player_innings AS (
                SELECT DISTINCT ms.match_id, ms.player_name, mi.innings_number,
                                mi.pp_to_over_num, mi.pp_to_ball_seq
                FROM match_squads ms
                JOIN matches m ON m.match_id = ms.match_id
                JOIN match_innings mi ON mi.match_id = ms.match_id
                WHERE ms.player_id = :player_id
                  AND mi.phase_eligibility = 'full_20'
                  {season_where}
            ),
            del_pos AS (
                SELECT
                    d.match_id,
                    d.innings_number,
                    d.over_number,
                    d.ball_number,
                    d.delivery_seq,
                    d.batter,
                    d.non_striker,
                    d.bowler,
                    d.batter_runs,
                    d.total_runs,
                    d.wides,
                    d.noballs,
                    d.non_boundary,
                    pi.player_name,
                    CASE
                        WHEN d.over_number < pi.pp_to_over_num
                          OR (d.over_number = pi.pp_to_over_num
                              AND ROW_NUMBER() OVER (
                                  PARTITION BY d.match_id, d.innings_number, d.over_number
                                  ORDER BY d.delivery_seq ASC
                              ) <= pi.pp_to_ball_seq)
                        THEN 'powerplay'
                        WHEN d.over_number >= {_DEATH_START_OVER} THEN 'death'
                        ELSE 'middle'
                    END AS phase
                FROM player_innings pi
                JOIN deliveries d
                  ON d.match_id = pi.match_id
                 AND d.innings_number = pi.innings_number
            ),
            bowl_del AS (
                SELECT
                    phase,
                    COUNT(DISTINCT match_id)::int AS matches,
                    COUNT(DISTINCT (match_id, innings_number))::int AS innings,
                    COUNT(*) FILTER (WHERE wides = 0 AND noballs = 0)::int AS legal_balls,
                    COUNT(*)::int AS total_deliveries,
                    COALESCE(SUM(batter_runs + wides + noballs), 0)::int AS runs_conceded,
                    COUNT(*) FILTER (WHERE wides = 0 AND noballs = 0 AND batter_runs = 0)::int AS dot_balls,
                    COUNT(*) FILTER (WHERE wides = 0 AND noballs = 0 AND total_runs = 0)::int AS strict_dot_balls,
                    COUNT(*) FILTER (WHERE batter_runs = 4 AND NOT non_boundary)::int AS fours_conceded,
                    COUNT(*) FILTER (WHERE batter_runs = 6 AND NOT non_boundary)::int AS sixes_conceded,
                    COUNT(*) FILTER (WHERE wides > 0)::int AS wides_balls,
                    COALESCE(SUM(wides), 0)::int AS wides_runs,
                    COUNT(*) FILTER (WHERE noballs > 0)::int AS noballs_balls,
                    COALESCE(SUM(noballs), 0)::int AS noballs_runs
                FROM del_pos
                WHERE bowler = player_name
                GROUP BY phase
            ),
            wkt_resolved AS (
                SELECT DISTINCT ON (w.wicket_id)
                    w.wicket_id,
                    dp.phase
                FROM player_innings pi
                JOIN wickets w
                  ON w.match_id = pi.match_id
                 AND w.innings_number = pi.innings_number
                 AND w.bowler = pi.player_name
                 AND w.kind_of_wicket IN {BOWLER_WICKETS}
                JOIN del_pos dp
                  ON dp.match_id = w.match_id
                 AND dp.innings_number = w.innings_number
                 AND dp.over_number = w.over_number
                 AND dp.ball_number = w.ball_number
                 AND (dp.batter = w.batter_out OR dp.non_striker = w.batter_out)
                 AND dp.bowler = w.bowler
                ORDER BY
                    w.wicket_id,
                    CASE
                        WHEN w.kind_of_wicket IN ('stumped', 'hit wicket') THEN 0
                        WHEN dp.wides = 0 THEN 0
                        ELSE 1
                    END ASC,
                    dp.delivery_seq DESC
            ),
            bowl_wkt AS (
                SELECT phase, COUNT(*)::int AS wickets
                FROM wkt_resolved
                GROUP BY phase
            )
            SELECT
                bd.phase,
                bd.matches,
                bd.innings,
                bd.legal_balls,
                bd.total_deliveries,
                CONCAT(bd.legal_balls / 6, '.', bd.legal_balls % 6) AS overs,
                bd.runs_conceded,
                COALESCE(bw.wickets, 0)::int AS wickets,
                ROUND(bd.runs_conceded::numeric / NULLIF(COALESCE(bw.wickets, 0), 0), 2) AS average,
                ROUND(6.0 * bd.runs_conceded::numeric / NULLIF(bd.legal_balls, 0), 2) AS economy,
                ROUND(bd.legal_balls::numeric / NULLIF(COALESCE(bw.wickets, 0), 0), 2) AS strike_rate,
                bd.dot_balls,
                bd.strict_dot_balls,
                ROUND(100.0 * bd.dot_balls::numeric / NULLIF(bd.legal_balls, 0), 2) AS dot_ball_percentage,
                ROUND(100.0 * bd.strict_dot_balls::numeric / NULLIF(bd.legal_balls, 0), 2) AS strict_dot_ball_percentage,
                bd.fours_conceded,
                bd.sixes_conceded,
                ROUND(
                    100.0 * (bd.fours_conceded + bd.sixes_conceded)::numeric
                    / NULLIF(bd.legal_balls + bd.noballs_balls, 0),
                    2
                ) AS boundary_ball_pct_conceded,
                bd.wides_balls,
                bd.wides_runs,
                bd.noballs_balls,
                bd.noballs_runs
            FROM bowl_del bd
            LEFT JOIN bowl_wkt bw ON bw.phase = bd.phase
        """),
        params,
    ).mappings().all()

    by_phase = {r["phase"]: dict(r) for r in rows}
    phases = [by_phase[p] for p in _PHASE_ORDER if p in by_phase]
    return {
        "player_id": player["player_id"],
        "player_name": player["player_name"],
        **cohort,
        "phases": phases,
    }


def get_batting_form(
    db: Session,
    player_id: str,
    *,
    limit: int = 10,
    include_shortened: bool = True,
) -> list[dict]:
    ensure_eligible_player(db, player_id)

    rows = db.execute(
        text("""
            WITH ordered AS (
                SELECT
                    pms.match_id,
                    m.match_date,
                    pms.season,
                    COALESCE(ta.canonical_name, pms.opponent) AS opponent,
                    COALESCE(va.canonical_name, pms.venue) AS venue,
                    pms.runs,
                    pms.balls_faced,
                    pms.fours,
                    pms.sixes,
                    pms.strike_rate,
                    (NOT pms."out") AS not_out,
                    pms.dismissal_type,
                    CASE WHEN pms."out" THEN 1 ELSE 0 END AS is_out,
                    SUM(pms.runs) OVER w_all::int AS cumulative_runs,
                    COUNT(*) OVER w_5::int AS r5_cnt,
                    SUM(pms.runs) OVER w_5::int AS r5_runs,
                    SUM(pms.balls_faced) OVER w_5::int AS r5_balls,
                    SUM(CASE WHEN pms."out" THEN 1 ELSE 0 END) OVER w_5::int AS r5_outs,
                    COUNT(*) OVER w_10::int AS r10_cnt,
                    SUM(pms.runs) OVER w_10::int AS r10_runs,
                    SUM(pms.balls_faced) OVER w_10::int AS r10_balls,
                    SUM(CASE WHEN pms."out" THEN 1 ELSE 0 END) OVER w_10::int AS r10_outs
                FROM player_match_stats pms
                JOIN matches m ON m.match_id = pms.match_id
                LEFT JOIN team_aliases ta ON pms.opponent = ta.original_name
                LEFT JOIN venue_aliases va ON pms.venue = va.original_name
                WHERE pms.player_id = :player_id
                  AND (:include_shortened OR NOT pms.is_shortened_innings)
                WINDOW
                    w_all AS (ORDER BY m.match_date ASC NULLS LAST, pms.match_id ASC ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW),
                    w_5 AS (ORDER BY m.match_date ASC NULLS LAST, pms.match_id ASC ROWS BETWEEN 4 PRECEDING AND CURRENT ROW),
                    w_10 AS (ORDER BY m.match_date ASC NULLS LAST, pms.match_id ASC ROWS BETWEEN 9 PRECEDING AND CURRENT ROW)
            )
            SELECT
                match_id, match_date, season, opponent, venue,
                runs, balls_faced, fours, sixes, strike_rate, not_out, dismissal_type,
                cumulative_runs,
                r5_cnt, r5_runs,
                ROUND(r5_runs::numeric / 5, 2) AS r5_mean,
                ROUND(r5_runs::numeric / NULLIF(r5_outs, 0), 2) AS r5_avg,
                ROUND(100.0 * r5_runs::numeric / NULLIF(r5_balls, 0), 2) AS r5_sr,
                r10_cnt, r10_runs,
                ROUND(r10_runs::numeric / 10, 2) AS r10_mean,
                ROUND(r10_runs::numeric / NULLIF(r10_outs, 0), 2) AS r10_avg,
                ROUND(100.0 * r10_runs::numeric / NULLIF(r10_balls, 0), 2) AS r10_sr
            FROM ordered
            ORDER BY match_date DESC NULLS LAST, match_id DESC
            LIMIT :limit
        """),
        {"player_id": player_id, "include_shortened": include_shortened, "limit": limit},
    ).mappings().all()

    out = []
    for r in rows:
        out.append({
            "match_id": r["match_id"],
            "match_date": r["match_date"],
            "season": r["season"],
            "opponent": r["opponent"],
            "venue": r["venue"],
            "runs": r["runs"],
            "balls_faced": r["balls_faced"],
            "fours": r["fours"],
            "sixes": r["sixes"],
            "strike_rate": r["strike_rate"],
            "not_out": r["not_out"],
            "dismissal_type": r["dismissal_type"],
            "cumulative_runs": r["cumulative_runs"],
            "rolling_5": (
                {
                    "sample_size": 5,
                    "runs": r["r5_runs"],
                    "mean_runs_per_innings": r["r5_mean"],
                    "average": r["r5_avg"],
                    "strike_rate": r["r5_sr"],
                }
                if r["r5_cnt"] == 5
                else None
            ),
            "rolling_10": (
                {
                    "sample_size": 10,
                    "runs": r["r10_runs"],
                    "mean_runs_per_innings": r["r10_mean"],
                    "average": r["r10_avg"],
                    "strike_rate": r["r10_sr"],
                }
                if r["r10_cnt"] == 10
                else None
            ),
        })
    return out


def get_bowling_form(
    db: Session,
    player_id: str,
    *,
    limit: int = 10,
    include_shortened: bool = True,
) -> list[dict]:
    ensure_eligible_player(db, player_id)

    rows = db.execute(
        text("""
            WITH ordered AS (
                SELECT
                    pbms.match_id,
                    m.match_date,
                    pbms.season,
                    COALESCE(ta.canonical_name, pbms.opponent) AS opponent,
                    COALESCE(va.canonical_name, pbms.venue) AS venue,
                    pbms.wickets::int AS wickets,
                    pbms.legal_balls,
                    CONCAT(pbms.legal_balls / 6, '.', pbms.legal_balls % 6) AS overs,
                    pbms.runs_conceded,
                    pbms.economy,
                    pbms.average,
                    pbms.strike_rate,
                    ROUND(100.0 * pbms.dot_balls::numeric / NULLIF(pbms.legal_balls, 0), 2) AS dot_ball_percentage,
                    COUNT(*) OVER w_5::int AS r5_cnt,
                    SUM(pbms.wickets) OVER w_5::int AS r5_wkts,
                    SUM(pbms.runs_conceded) OVER w_5::int AS r5_runs,
                    SUM(pbms.legal_balls) OVER w_5::int AS r5_balls,
                    COUNT(*) OVER w_10::int AS r10_cnt,
                    SUM(pbms.wickets) OVER w_10::int AS r10_wkts,
                    SUM(pbms.runs_conceded) OVER w_10::int AS r10_runs,
                    SUM(pbms.legal_balls) OVER w_10::int AS r10_balls
                FROM player_bowling_match_stats pbms
                JOIN matches m ON m.match_id = pbms.match_id
                LEFT JOIN team_aliases ta ON pbms.opponent = ta.original_name
                LEFT JOIN venue_aliases va ON pbms.venue = va.original_name
                WHERE pbms.player_id = :player_id
                  AND (:include_shortened OR NOT pbms.is_shortened_innings)
                WINDOW
                    w_5 AS (ORDER BY m.match_date ASC NULLS LAST, pbms.match_id ASC ROWS BETWEEN 4 PRECEDING AND CURRENT ROW),
                    w_10 AS (ORDER BY m.match_date ASC NULLS LAST, pbms.match_id ASC ROWS BETWEEN 9 PRECEDING AND CURRENT ROW)
            )
            SELECT
                match_id, match_date, season, opponent, venue,
                wickets, legal_balls, overs, runs_conceded, economy, average, strike_rate, dot_ball_percentage,
                r5_cnt, r5_wkts,
                ROUND(r5_wkts::numeric / 5, 2) AS r5_mean,
                ROUND(6.0 * r5_runs::numeric / NULLIF(r5_balls, 0), 2) AS r5_eco,
                ROUND(r5_runs::numeric / NULLIF(r5_wkts, 0), 2) AS r5_avg,
                ROUND(r5_balls::numeric / NULLIF(r5_wkts, 0), 2) AS r5_sr,
                r10_cnt, r10_wkts,
                ROUND(r10_wkts::numeric / 10, 2) AS r10_mean,
                ROUND(6.0 * r10_runs::numeric / NULLIF(r10_balls, 0), 2) AS r10_eco,
                ROUND(r10_runs::numeric / NULLIF(r10_wkts, 0), 2) AS r10_avg,
                ROUND(r10_balls::numeric / NULLIF(r10_wkts, 0), 2) AS r10_sr
            FROM ordered
            ORDER BY match_date DESC NULLS LAST, match_id DESC
            LIMIT :limit
        """),
        {"player_id": player_id, "include_shortened": include_shortened, "limit": limit},
    ).mappings().all()

    out = []
    for r in rows:
        out.append({
            "match_id": r["match_id"],
            "match_date": r["match_date"],
            "season": r["season"],
            "opponent": r["opponent"],
            "venue": r["venue"],
            "wickets": r["wickets"],
            "legal_balls": r["legal_balls"],
            "overs": r["overs"],
            "runs_conceded": r["runs_conceded"],
            "economy": r["economy"],
            "average": r["average"],
            "strike_rate": r["strike_rate"],
            "dot_ball_percentage": r["dot_ball_percentage"],
            "rolling_5": (
                {
                    "sample_size": 5,
                    "wickets": r["r5_wkts"],
                    "mean_wickets_per_innings": r["r5_mean"],
                    "economy": r["r5_eco"],
                    "average": r["r5_avg"],
                    "strike_rate": r["r5_sr"],
                }
                if r["r5_cnt"] == 5
                else None
            ),
            "rolling_10": (
                {
                    "sample_size": 10,
                    "wickets": r["r10_wkts"],
                    "mean_wickets_per_innings": r["r10_mean"],
                    "economy": r["r10_eco"],
                    "average": r["r10_avg"],
                    "strike_rate": r["r10_sr"],
                }
                if r["r10_cnt"] == 10
                else None
            ),
        })
    return out


def get_batting_consistency(
    db: Session,
    player_id: str,
    *,
    recent_innings: int | None = None,
    include_shortened: bool = True,
) -> dict:
    player = ensure_eligible_player(db, player_id)
    cohort = f"last_{recent_innings}" if recent_innings is not None else "career"
    limit_sql = "LIMIT :recent_innings" if recent_innings is not None else ""
    params: dict = {"player_id": player_id, "include_shortened": include_shortened}
    if recent_innings is not None:
        params["recent_innings"] = recent_innings

    row = db.execute(
        text(f"""
            WITH sample AS (
                SELECT pms.runs, pms.balls_faced, pms."out"
                FROM player_match_stats pms
                JOIN matches m ON m.match_id = pms.match_id
                WHERE pms.player_id = :player_id
                  AND (:include_shortened OR NOT pms.is_shortened_innings)
                ORDER BY m.match_date DESC NULLS LAST, pms.match_id DESC
                {limit_sql}
            ),
            stats AS (
                SELECT
                    COUNT(*)::int AS sample_size,
                    ROUND(AVG(runs)::numeric, 2) AS mean_runs_per_innings,
                    ROUND((PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY runs))::numeric, 2) AS median_runs,
                    ROUND(STDDEV_POP(runs)::numeric, 2) AS stddev_runs_pop,
                    ROUND((PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY runs))::numeric, 2) AS q1_runs,
                    ROUND((PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY runs))::numeric, 2) AS q3_runs,
                    ROUND((
                        (PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY runs))
                        - (PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY runs))
                    )::numeric, 2) AS iqr_runs,
                    MIN(runs)::int AS min_runs,
                    MAX(runs)::int AS max_runs,
                    COUNT(*) FILTER (WHERE runs = 0 AND "out")::int AS ducks,
                    ROUND(100.0 * COUNT(*) FILTER (WHERE runs = 0 AND "out")::numeric / NULLIF(COUNT(*), 0), 2) AS duck_percentage,
                    COUNT(*) FILTER (WHERE runs >= 30)::int AS thirty_plus,
                    ROUND(100.0 * COUNT(*) FILTER (WHERE runs >= 30)::numeric / NULLIF(COUNT(*), 0), 2) AS thirty_plus_percentage,
                    COUNT(*) FILTER (WHERE runs >= 50)::int AS fifty_plus,
                    ROUND(100.0 * COUNT(*) FILTER (WHERE runs >= 50)::numeric / NULLIF(COUNT(*), 0), 2) AS fifty_plus_percentage,
                    COUNT(*) FILTER (WHERE runs >= 100)::int AS hundred_plus,
                    ROUND(100.0 * COUNT(*) FILTER (WHERE runs >= 100)::numeric / NULLIF(COUNT(*), 0), 2) AS hundred_plus_percentage,
                    COUNT(*) FILTER (WHERE NOT "out")::int AS not_outs,
                    ROUND(SUM(runs)::numeric / NULLIF(COUNT(*) FILTER (WHERE "out"), 0), 2) AS average,
                    ROUND(100.0 * SUM(runs)::numeric / NULLIF(SUM(balls_faced), 0), 2) AS strike_rate
                FROM sample
            )
            SELECT * FROM stats
        """),
        params,
    ).mappings().first()

    return {
        "player_id": player["player_id"],
        "player_name": player["player_name"],
        "cohort": cohort,
        **dict(row),
    }


def get_bowling_consistency(
    db: Session,
    player_id: str,
    *,
    recent_innings: int | None = None,
    include_shortened: bool = True,
) -> dict:
    player = ensure_eligible_player(db, player_id)
    cohort = f"last_{recent_innings}" if recent_innings is not None else "career"
    limit_sql = "LIMIT :recent_innings" if recent_innings is not None else ""
    params: dict = {"player_id": player_id, "include_shortened": include_shortened}
    if recent_innings is not None:
        params["recent_innings"] = recent_innings

    row = db.execute(
        text(f"""
            WITH sample AS (
                SELECT pbms.wickets, pbms.runs_conceded, pbms.legal_balls,
                       6.0 * pbms.runs_conceded::numeric / NULLIF(pbms.legal_balls, 0) AS economy_rate
                FROM player_bowling_match_stats pbms
                JOIN matches m ON m.match_id = pbms.match_id
                WHERE pbms.player_id = :player_id
                  AND (:include_shortened OR NOT pbms.is_shortened_innings)
                ORDER BY m.match_date DESC NULLS LAST, pbms.match_id DESC
                {limit_sql}
            ),
            stats AS (
                SELECT
                    COUNT(*)::int AS sample_size,
                    ROUND(AVG(wickets)::numeric, 2) AS mean_wickets_per_innings,
                    ROUND((PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY wickets))::numeric, 2) AS median_wickets,
                    ROUND(STDDEV_POP(wickets)::numeric, 2) AS stddev_wickets_pop,
                    ROUND((PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY wickets))::numeric, 2) AS q1_wickets,
                    ROUND((PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY wickets))::numeric, 2) AS q3_wickets,
                    ROUND((
                        (PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY wickets))
                        - (PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY wickets))
                    )::numeric, 2) AS iqr_wickets,
                    COUNT(*) FILTER (WHERE wickets = 0)::int AS wicketless_innings,
                    ROUND(100.0 * COUNT(*) FILTER (WHERE wickets = 0)::numeric / NULLIF(COUNT(*), 0), 2) AS wicketless_percentage,
                    COUNT(*) FILTER (WHERE wickets >= 1)::int AS one_plus_wickets,
                    ROUND(100.0 * COUNT(*) FILTER (WHERE wickets >= 1)::numeric / NULLIF(COUNT(*), 0), 2) AS one_plus_wickets_percentage,
                    COUNT(*) FILTER (WHERE wickets >= 2)::int AS two_plus_wickets,
                    ROUND(100.0 * COUNT(*) FILTER (WHERE wickets >= 2)::numeric / NULLIF(COUNT(*), 0), 2) AS two_plus_wickets_percentage,
                    COUNT(*) FILTER (WHERE wickets = 4)::int AS four_wicket_hauls,
                    COUNT(*) FILTER (WHERE wickets >= 5)::int AS five_wicket_hauls,
                    ROUND(6.0 * SUM(runs_conceded)::numeric / NULLIF(SUM(legal_balls), 0), 2) AS aggregate_economy,
                    ROUND((PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY economy_rate) FILTER (WHERE economy_rate IS NOT NULL))::numeric, 2) AS median_economy,
                    ROUND((STDDEV_POP(economy_rate) FILTER (WHERE economy_rate IS NOT NULL))::numeric, 2) AS stddev_economy_pop,
                    COUNT(economy_rate)::int AS economy_sample_size
                FROM sample
            )
            SELECT * FROM stats
        """),
        params,
    ).mappings().first()

    return {
        "player_id": player["player_id"],
        "player_name": player["player_name"],
        "cohort": cohort,
        **dict(row),
    }
