"""Rebuild all batting, bowling and fielding statistics in one transaction.

Definitions: docs/statistics_definitions.md
Preserves advisory locking, dry-run default, explicit --apply, rollback safety,
and reader-safe DELETE + INSERT (never TRUNCATE).
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from db_util import connect, parse_args  # noqa: E402

NOT_A_DISMISSAL = "('retired hurt', 'retired not out')"
BOWLER_WICKETS = "('bowled', 'caught', 'caught and bowled', 'lbw', 'stumped', 'hit wicket')"

# Every name used in a delivery or wicket must resolve to a player ID in that match.
UNRESOLVED_SQL = """
SELECT COUNT(*) FROM (
    SELECT match_id, batter AS name FROM deliveries
    UNION SELECT match_id, non_striker FROM deliveries
    UNION SELECT match_id, bowler FROM deliveries
    UNION SELECT match_id, batter_out FROM wickets
) u
LEFT JOIN match_squads s ON s.match_id = u.match_id AND s.player_name = u.name
WHERE s.player_id IS NULL OR s.player_id = ''
"""

ZERO_RUN_MISCOUNTED_SQL = """
SELECT d.match_id, d.innings_number, d.over_number, s.player_id,
       COUNT(*) FILTER (WHERE d.wides = 0 AND d.noballs = 0) AS legal_balls
FROM deliveries d
JOIN match_squads s ON s.match_id = d.match_id AND s.player_name = d.bowler
JOIN match_innings mi ON mi.match_id = d.match_id AND mi.innings_number = d.innings_number
WHERE d.innings_number <= 2
  AND d.over_number = ANY(mi.miscounted_over_numbers)
GROUP BY d.match_id, d.innings_number, d.over_number, s.player_id
HAVING SUM(d.batter_runs + d.wides + d.noballs) = 0
ORDER BY d.match_id, d.innings_number, d.over_number, s.player_id
"""

MATCH_SQL = f"""
CREATE TEMP TABLE new_pms ON COMMIT DROP AS
WITH reg AS (SELECT * FROM deliveries WHERE innings_number <= 2),
part AS (
    SELECT match_id, innings_number, batter AS name, batting_team FROM reg
    UNION SELECT match_id, innings_number, non_striker, batting_team FROM reg
    UNION SELECT match_id, innings_number, batter_out, batting_team FROM wickets WHERE innings_number <= 2
),
label_first_seq AS (
    SELECT match_id, innings_number, over_number, ball_number, MIN(delivery_seq) AS delivery_seq
    FROM reg
    GROUP BY match_id, innings_number, over_number, ball_number
),
appearances AS (
    SELECT match_id, innings_number, batter AS name, delivery_seq, 0 AS role_rank FROM reg
    UNION ALL
    SELECT match_id, innings_number, non_striker AS name, delivery_seq, 1 AS role_rank FROM reg
    UNION ALL
    SELECT w.match_id, w.innings_number, w.batter_out AS name,
           COALESCE(l.delivery_seq, 2147483647) AS delivery_seq, 2 AS role_rank
    FROM wickets w
    LEFT JOIN label_first_seq l
      ON l.match_id = w.match_id
     AND l.innings_number = w.innings_number
     AND l.over_number = w.over_number
     AND l.ball_number = w.ball_number
    WHERE w.innings_number <= 2
      -- Only use wicket rows when the batter never appeared on any delivery (e.g. timed out);
      -- otherwise a repeated ball_number on an earlier wide/no-ball can precede the wicket ball.
      AND NOT EXISTS (
          SELECT 1 FROM reg r
          WHERE r.match_id = w.match_id
            AND r.innings_number = w.innings_number
            AND (r.batter = w.batter_out OR r.non_striker = w.batter_out)
      )
),
first_app AS (
    SELECT DISTINCT ON (match_id, innings_number, name)
           match_id, innings_number, name, delivery_seq AS first_seq, role_rank AS first_role
    FROM appearances
    ORDER BY match_id, innings_number, name, delivery_seq ASC, role_rank ASC
),
entry_counts AS (
    SELECT match_id, innings_number, first_seq, COUNT(*) AS same_seq_count
    FROM first_app
    GROUP BY match_id, innings_number, first_seq
),
bat_pos AS (
    SELECT f.match_id, f.innings_number, f.name,
           ROW_NUMBER() OVER (
               PARTITION BY f.match_id, f.innings_number
               ORDER BY f.first_seq ASC, f.first_role ASC, f.name ASC
           )::smallint AS batting_position,
           CASE
               WHEN f.first_seq > 1 AND e.same_seq_count > 1 THEN 'ambiguous_simultaneous'
               WHEN f.first_seq = 1 AND f.first_role = 0 THEN 'opening_striker'
               WHEN f.first_seq = 1 AND f.first_role = 1 THEN 'opening_non_striker'
               WHEN f.first_role = 0 THEN 'first_seen_batter'
               WHEN f.first_role = 1 THEN 'first_seen_non_striker'
               ELSE 'dismissed_only'
           END AS batting_position_basis
    FROM first_app f
    JOIN entry_counts e
      ON e.match_id = f.match_id
     AND e.innings_number = f.innings_number
     AND e.first_seq = f.first_seq
),
bat AS (
    SELECT match_id, batter AS name,
        SUM(batter_runs) AS runs,
        COUNT(*) FILTER (WHERE wides = 0) AS balls_faced,
        COUNT(*) FILTER (WHERE batter_runs = 4 AND NOT non_boundary) AS fours,
        COUNT(*) FILTER (WHERE batter_runs = 6 AND NOT non_boundary) AS sixes,
        COUNT(*) FILTER (WHERE wides = 0 AND batter_runs = 0) AS dot_balls,
        COUNT(*) FILTER (WHERE batter_runs = 1) AS singles,
        COUNT(*) FILTER (WHERE batter_runs = 2) AS doubles,
        COUNT(*) FILTER (WHERE batter_runs = 3) AS triples
    FROM reg GROUP BY match_id, batter
),
dis AS (
    SELECT DISTINCT ON (match_id, batter_out) match_id, batter_out AS name, kind_of_wicket
    FROM wickets
    WHERE innings_number <= 2 AND kind_of_wicket NOT IN {NOT_A_DISMISSAL}
    ORDER BY match_id, batter_out, wicket_id DESC
)
SELECT p.match_id, s.player_id, p.name AS player_name, m.season, m.venue,
    CASE WHEN p.batting_team = m.team_1 THEN m.team_2 ELSE m.team_1 END AS opponent,
    COALESCE(b.runs, 0) AS runs, COALESCE(b.balls_faced, 0) AS balls_faced,
    COALESCE(b.fours, 0) AS fours, COALESCE(b.sixes, 0) AS sixes,
    (d.name IS NOT NULL) AS "out", d.kind_of_wicket AS dismissal_type,
    ROUND(100.0 * b.runs / NULLIF(b.balls_faced, 0), 2) AS strike_rate,
    COALESCE(b.dot_balls, 0) AS dot_balls, COALESCE(b.singles, 0) AS singles,
    COALESCE(b.doubles, 0) AS doubles, COALESCE(b.triples, 0) AS triples,
    p.innings_number,
    bp.batting_position,
    bp.batting_position_basis,
    (mi.phase_eligibility <> 'full_20') AS is_shortened_innings
FROM part p
JOIN matches m ON m.match_id = p.match_id
JOIN match_innings mi ON mi.match_id = p.match_id AND mi.innings_number = p.innings_number
JOIN match_squads s ON s.match_id = p.match_id AND s.player_name = p.name
LEFT JOIN bat_pos bp ON bp.match_id = p.match_id AND bp.innings_number = p.innings_number AND bp.name = p.name
LEFT JOIN bat b ON b.match_id = p.match_id AND b.name = p.name
LEFT JOIN dis d ON d.match_id = p.match_id AND d.name = p.name
"""

# The post-011 path uses the stored one-based event position. The historical
# post-006/pre-009 build remains available for the production migration order.
_HISTORICAL_LABEL_CTE = """label_first_seq AS (
    SELECT match_id, innings_number, over_number, ball_number, MIN(delivery_seq) AS delivery_seq
    FROM reg
    GROUP BY match_id, innings_number, over_number, ball_number
),
"""
_HISTORICAL_LABEL_JOIN = """    LEFT JOIN label_first_seq l
      ON l.match_id = w.match_id
     AND l.innings_number = w.innings_number
     AND l.over_number = w.over_number
     AND l.ball_number = w.ball_number
"""
assert MATCH_SQL.count(_HISTORICAL_LABEL_CTE) == 1
assert MATCH_SQL.count(_HISTORICAL_LABEL_JOIN) == 1
MATCH_SQL_ENFORCED = (
    MATCH_SQL.replace(_HISTORICAL_LABEL_CTE, "")
    .replace(_HISTORICAL_LABEL_JOIN, "")
    .replace("COALESCE(l.delivery_seq, 2147483647) AS delivery_seq", "w.delivery_seq AS delivery_seq")
)


def _match_sql_for_schema(cur):
    """Accept only the verified historical or fully enforced identity stage."""
    cur.execute(
        "SELECT attname, format_type(atttypid, atttypmod), attnotnull, atthasdef FROM pg_attribute "
        "WHERE attrelid = 'public.wickets'::regclass AND NOT attisdropped "
        "AND attname IN ('delivery_seq', 'wicket_event_seq')"
    )
    columns = {name: (type_name, not_null, has_default)
               for name, type_name, not_null, has_default in cur.fetchall()}
    if not columns:
        return MATCH_SQL
    if columns != {
        'delivery_seq': ('integer', True, False),
        'wicket_event_seq': ('smallint', True, False),
    }:
        raise ReconciliationError("Wicket identity schema is partially applied; complete migrations 009-011")
    cur.execute(
        "SELECT conname, contype, convalidated, pg_get_constraintdef(oid) FROM pg_constraint "
        "WHERE conrelid = 'public.wickets'::regclass "
        "AND conname IN ('wickets_event_identity_check', 'wickets_event_identity_key', "
        "'wickets_delivery_position_fkey')"
    )
    if {name: (type_code, validated, definition)
        for name, type_code, validated, definition in cur.fetchall()} != {
        'wickets_event_identity_check': (
            'c', True,
            'CHECK (((delivery_seq IS NOT NULL) AND (wicket_event_seq IS NOT NULL) '
            'AND (delivery_seq > 0) AND (wicket_event_seq > 0)))',
        ),
        'wickets_event_identity_key': (
            'u', True, 'UNIQUE (match_id, innings_number, delivery_seq, wicket_event_seq)',
        ),
        'wickets_delivery_position_fkey': (
            'f', True,
            'FOREIGN KEY (match_id, innings_number, delivery_seq) '
            'REFERENCES deliveries(match_id, innings_number, delivery_seq)',
        ),
    }:
        raise ReconciliationError("Wicket identity constraints are not fully validated")
    cur.execute(
        "SELECT a.attnotnull FROM pg_attribute a WHERE a.attrelid='public.deliveries'::regclass "
        "AND a.attname='delivery_seq' AND NOT a.attisdropped"
    )
    if cur.fetchone() != (True,):
        raise ReconciliationError("Delivery sequence is not enforced NOT NULL")
    cur.execute(
        "SELECT convalidated, pg_get_constraintdef(oid) FROM pg_constraint "
        "WHERE conrelid='public.deliveries'::regclass "
        "AND conname='deliveries_delivery_seq_required' AND contype='c'"
    )
    if cur.fetchone() != (True, 'CHECK (((delivery_seq IS NOT NULL) AND (delivery_seq > 0)))'):
        raise ReconciliationError("Delivery sequence positive check is not fully validated")
    return MATCH_SQL_ENFORCED

CAREER_SQL = """
CREATE TEMP TABLE new_career ON COMMIT DROP AS
WITH app AS (
    SELECT s.player_id, p.player_name, COUNT(DISTINCT s.match_id) AS matches
    FROM match_squads s JOIN players p ON p.player_id = s.player_id
    GROUP BY s.player_id, p.player_name
),
b AS (
    SELECT player_id,
        COUNT(*) AS innings,
        COUNT(*) FILTER (WHERE NOT "out") AS not_outs,
        COUNT(*) FILTER (WHERE "out") AS outs,
        SUM(runs) AS runs, SUM(balls_faced) AS balls_faced, MAX(runs) AS highest_score,
        COUNT(*) FILTER (WHERE runs >= 100) AS hundreds,
        COUNT(*) FILTER (WHERE runs BETWEEN 50 AND 99) AS fifties,
        COUNT(*) FILTER (WHERE runs BETWEEN 30 AND 49) AS thirties,
        COUNT(*) FILTER (WHERE runs = 0 AND "out") AS ducks,
        SUM(fours) AS fours, SUM(sixes) AS sixes, SUM(dot_balls) AS dot_balls,
        SUM(singles) AS singles, SUM(doubles) AS doubles, SUM(triples) AS triples
    FROM new_pms GROUP BY player_id
),
hs AS (
    SELECT player_id, BOOL_OR(NOT "out") AS highest_score_not_out
    FROM (
        SELECT player_id, runs, "out", MAX(runs) OVER (PARTITION BY player_id) AS max_runs
        FROM new_pms
    ) ranked
    WHERE runs = max_runs
    GROUP BY player_id
)
SELECT a.player_id, a.player_name, a.matches,
    COALESCE(b.innings, 0) AS innings, COALESCE(b.not_outs, 0) AS not_outs,
    COALESCE(b.runs, 0) AS runs, COALESCE(b.balls_faced, 0) AS balls_faced, b.highest_score,
    ROUND(b.runs::numeric / NULLIF(b.outs, 0), 2) AS average,
    ROUND(100.0 * b.runs / NULLIF(b.balls_faced, 0), 2) AS strike_rate,
    COALESCE(b.hundreds, 0) AS hundreds, COALESCE(b.fifties, 0) AS fifties,
    COALESCE(b.thirties, 0) AS thirties, COALESCE(b.ducks, 0) AS ducks,
    COALESCE(b.fours, 0) AS fours, COALESCE(b.sixes, 0) AS sixes,
    COALESCE(b.dot_balls, 0) AS dot_balls, COALESCE(b.singles, 0) AS singles,
    COALESCE(b.doubles, 0) AS doubles, COALESCE(b.triples, 0) AS triples,
    ROUND(100.0 * (b.fours + b.sixes) / NULLIF(b.balls_faced, 0), 2) AS boundary_percentage,
    ROUND(b.balls_faced::numeric / NULLIF(b.fours + b.sixes, 0), 2) AS balls_per_boundary,
    ROUND(COALESCE(b.runs, 0)::numeric / NULLIF(a.matches, 0), 2) AS runs_per_match,
    ROUND(b.runs::numeric / NULLIF(b.innings, 0), 2) AS runs_per_innings,
    hs.highest_score_not_out
FROM app a
LEFT JOIN b ON b.player_id = a.player_id
LEFT JOIN hs ON hs.player_id = a.player_id
"""

BOWLING_MATCH_SQL = f"""
CREATE TEMP TABLE new_pbms ON COMMIT DROP AS
WITH reg AS (
    SELECT d.*, s.player_id AS bowler_id
    FROM deliveries d
    JOIN match_squads s ON s.match_id = d.match_id AND s.player_name = d.bowler
    WHERE d.innings_number <= 2
),
bowl AS (
    SELECT match_id,
           bowler_id AS player_id,
           MIN(innings_number)::smallint AS innings_number,
           MIN(batting_team) AS opponent,
           COUNT(*) FILTER (WHERE wides = 0 AND noballs = 0)::integer AS legal_balls,
           COUNT(*)::integer AS total_deliveries,
           SUM(batter_runs + wides + noballs)::integer AS runs_conceded,
           COUNT(*) FILTER (WHERE wides = 0 AND noballs = 0 AND batter_runs = 0)::integer AS dot_balls,
           COUNT(*) FILTER (WHERE wides = 0 AND noballs = 0 AND total_runs = 0)::integer AS strict_dot_balls,
           COUNT(*) FILTER (WHERE batter_runs = 4 AND NOT non_boundary)::integer AS fours_conceded,
           COUNT(*) FILTER (WHERE batter_runs = 6 AND NOT non_boundary)::integer AS sixes_conceded,
           COUNT(*) FILTER (WHERE wides > 0)::integer AS wides_balls,
           SUM(wides)::integer AS wides_runs,
           COUNT(*) FILTER (WHERE noballs > 0)::integer AS noballs_balls,
           SUM(noballs)::integer AS noballs_runs
    FROM reg
    GROUP BY match_id, bowler_id
),
over_stats AS (
    SELECT r.match_id, r.innings_number, r.over_number, r.bowler_id AS player_id,
           COUNT(*) FILTER (WHERE r.wides = 0 AND r.noballs = 0) AS ov_legal,
           SUM(r.batter_runs + r.wides + r.noballs) AS ov_bowler_runs,
           (r.over_number = ANY(mi.miscounted_over_numbers)) AS is_miscounted
    FROM reg r
    JOIN match_innings mi ON mi.match_id = r.match_id AND mi.innings_number = r.innings_number
    GROUP BY r.match_id, r.innings_number, r.over_number, r.bowler_id, mi.miscounted_over_numbers
),
maidens AS (
    SELECT match_id, player_id, COUNT(*)::smallint AS maidens
    FROM over_stats
    WHERE ov_legal = 6 AND ov_bowler_runs = 0 AND NOT is_miscounted
    GROUP BY match_id, player_id
),
wkts AS (
    SELECT w.match_id, s.player_id, COUNT(*)::smallint AS wickets
    FROM wickets w
    JOIN match_squads s ON s.match_id = w.match_id AND s.player_name = w.bowler
    WHERE w.innings_number <= 2 AND w.kind_of_wicket IN {BOWLER_WICKETS}
    GROUP BY w.match_id, s.player_id
)
SELECT b.match_id,
       b.player_id,
       p.player_name,
       b.innings_number,
       m.season,
       m.venue,
       b.opponent,
       (mi.phase_eligibility <> 'full_20') AS is_shortened_innings,
       b.legal_balls,
       b.total_deliveries,
       b.runs_conceded,
       COALESCE(wk.wickets, 0)::smallint AS wickets,
       COALESCE(md.maidens, 0)::smallint AS maidens,
       b.dot_balls,
       b.strict_dot_balls,
       b.fours_conceded,
       b.sixes_conceded,
       b.wides_balls,
       b.wides_runs,
       b.noballs_balls,
       b.noballs_runs,
       ROUND(6.0 * b.runs_conceded / NULLIF(b.legal_balls, 0), 2) AS economy,
       ROUND(b.legal_balls::numeric / NULLIF(COALESCE(wk.wickets, 0), 0), 2) AS strike_rate,
       ROUND(b.runs_conceded::numeric / NULLIF(COALESCE(wk.wickets, 0), 0), 2) AS average
FROM bowl b
JOIN players p ON p.player_id = b.player_id
JOIN matches m ON m.match_id = b.match_id
JOIN match_innings mi ON mi.match_id = b.match_id AND mi.innings_number = b.innings_number
LEFT JOIN maidens md ON md.match_id = b.match_id AND md.player_id = b.player_id
LEFT JOIN wkts wk ON wk.match_id = b.match_id AND wk.player_id = b.player_id
"""

BOWLING_CAREER_SQL = """
CREATE TEMP TABLE new_bowl_career ON COMMIT DROP AS
WITH agg AS (
    SELECT player_id,
           COUNT(*)::integer AS matches_bowled,
           SUM(legal_balls)::integer AS legal_balls,
           SUM(total_deliveries)::integer AS total_deliveries,
           SUM(runs_conceded)::integer AS runs_conceded,
           SUM(wickets)::integer AS wickets,
           SUM(maidens)::integer AS maidens,
           SUM(dot_balls)::integer AS dot_balls,
           SUM(strict_dot_balls)::integer AS strict_dot_balls,
           SUM(fours_conceded)::integer AS fours_conceded,
           SUM(sixes_conceded)::integer AS sixes_conceded,
           SUM(wides_balls)::integer AS wides_balls,
           SUM(wides_runs)::integer AS wides_runs,
           SUM(noballs_balls)::integer AS noballs_balls,
           SUM(noballs_runs)::integer AS noballs_runs,
           COUNT(*) FILTER (WHERE wickets = 4)::integer AS four_wicket_hauls,
           COUNT(*) FILTER (WHERE wickets >= 5)::integer AS five_wicket_hauls
    FROM new_pbms
    GROUP BY player_id
),
best AS (
    SELECT DISTINCT ON (b.player_id)
           b.player_id,
           b.wickets AS best_wickets,
           b.runs_conceded AS best_runs_conceded,
           b.legal_balls AS best_legal_balls,
           b.match_id AS best_match_id
    FROM new_pbms b
    JOIN matches m ON m.match_id = b.match_id
    ORDER BY b.player_id,
             b.wickets DESC,
             b.runs_conceded ASC,
             b.legal_balls ASC,
             m.match_date DESC NULLS LAST,
             b.match_id DESC
)
SELECT a.player_id,
       p.player_name,
       a.matches_bowled,
       a.legal_balls,
       a.total_deliveries,
       a.runs_conceded,
       a.wickets,
       a.maidens,
       a.dot_balls,
       a.strict_dot_balls,
       a.fours_conceded,
       a.sixes_conceded,
       a.wides_balls,
       a.wides_runs,
       a.noballs_balls,
       a.noballs_runs,
       a.four_wicket_hauls,
       a.five_wicket_hauls,
       bst.best_wickets,
       bst.best_runs_conceded,
       bst.best_legal_balls,
       bst.best_match_id,
       ROUND(6.0 * a.runs_conceded / NULLIF(a.legal_balls, 0), 2) AS economy,
       ROUND(a.runs_conceded::numeric / NULLIF(a.wickets, 0), 2) AS average,
       ROUND(a.legal_balls::numeric / NULLIF(a.wickets, 0), 2) AS strike_rate,
       ROUND(
           100.0 * (a.fours_conceded + a.sixes_conceded)
           / NULLIF(a.legal_balls + a.noballs_balls, 0),
           2
       ) AS boundary_ball_pct_conceded
FROM agg a
JOIN players p ON p.player_id = a.player_id
JOIN best bst ON bst.player_id = a.player_id
"""

FIELDING_CAREER_SQL = """
CREATE TEMP TABLE new_field_career ON COMMIT DROP AS
WITH ro_counts AS (
    SELECT w.wicket_id, COUNT(wf.fielder_id) AS fielder_cnt
    FROM wickets w
    LEFT JOIN wicket_fielders wf ON wf.wicket_id = w.wicket_id
    WHERE w.innings_number <= 2 AND w.kind_of_wicket = 'run out'
    GROUP BY w.wicket_id
),
events AS (
    SELECT wf.fielder_id AS player_id,
           CASE WHEN w.kind_of_wicket = 'caught' AND NOT wf.is_substitute THEN 1 ELSE 0 END AS catches_primary,
           CASE WHEN w.kind_of_wicket = 'caught' AND wf.is_substitute THEN 1 ELSE 0 END AS catches_substitute,
           0 AS catches_cnb,
           CASE WHEN w.kind_of_wicket = 'stumped' AND NOT wf.is_substitute THEN 1 ELSE 0 END AS stumpings_primary,
           CASE WHEN w.kind_of_wicket = 'stumped' AND wf.is_substitute THEN 1 ELSE 0 END AS stumpings_substitute,
           CASE WHEN w.kind_of_wicket = 'run out' AND rc.fielder_cnt = 1 AND NOT wf.is_substitute THEN 1 ELSE 0 END AS ro_solo_primary,
           CASE WHEN w.kind_of_wicket = 'run out' AND rc.fielder_cnt = 1 AND wf.is_substitute THEN 1 ELSE 0 END AS ro_solo_substitute,
           CASE WHEN w.kind_of_wicket = 'run out' AND rc.fielder_cnt >= 2 AND NOT wf.is_substitute THEN 1 ELSE 0 END AS ro_ast_primary,
           CASE WHEN w.kind_of_wicket = 'run out' AND rc.fielder_cnt >= 2 AND wf.is_substitute THEN 1 ELSE 0 END AS ro_ast_substitute
    FROM wicket_fielders wf
    JOIN wickets w ON w.wicket_id = wf.wicket_id
    LEFT JOIN ro_counts rc ON rc.wicket_id = w.wicket_id
    WHERE w.innings_number <= 2
      AND w.kind_of_wicket IN ('caught', 'stumped', 'run out')

    UNION ALL

    SELECT s.player_id,
           0, 0, 1,
           0, 0,
           0, 0, 0, 0
    FROM wickets w
    JOIN match_squads s ON s.match_id = w.match_id AND s.player_name = w.bowler
    WHERE w.innings_number <= 2
      AND w.kind_of_wicket = 'caught and bowled'
),
agg AS (
    SELECT player_id,
           SUM(catches_primary)::integer AS catches_primary,
           SUM(catches_substitute)::integer AS catches_substitute,
           SUM(catches_cnb)::integer AS catches_cnb,
           SUM(stumpings_primary)::integer AS stumpings_primary,
           SUM(stumpings_substitute)::integer AS stumpings_substitute,
           SUM(ro_solo_primary)::integer AS run_outs_solo_primary,
           SUM(ro_solo_substitute)::integer AS run_outs_solo_substitute,
           SUM(ro_ast_primary)::integer AS run_outs_assisted_primary,
           SUM(ro_ast_substitute)::integer AS run_outs_assisted_substitute
    FROM events
    GROUP BY player_id
)
SELECT a.player_id,
       p.player_name,
       a.catches_primary,
       a.catches_substitute,
       a.catches_cnb,
       (a.catches_primary + a.catches_cnb + a.catches_substitute) AS catches_total,
       a.stumpings_primary,
       a.stumpings_substitute,
       (a.stumpings_primary + a.stumpings_substitute) AS stumpings_total,
       a.run_outs_solo_primary,
       a.run_outs_solo_substitute,
       a.run_outs_assisted_primary,
       a.run_outs_assisted_substitute,
       (a.run_outs_solo_primary + a.run_outs_assisted_primary) AS run_outs_total_primary,
       (a.run_outs_solo_substitute + a.run_outs_assisted_substitute) AS run_outs_total_substitute,
       (a.run_outs_solo_primary + a.run_outs_assisted_primary
        + a.run_outs_solo_substitute + a.run_outs_assisted_substitute) AS run_outs_total,
       (a.catches_primary + a.catches_cnb + a.catches_substitute
        + a.stumpings_primary + a.stumpings_substitute
        + a.run_outs_solo_primary + a.run_outs_assisted_primary
        + a.run_outs_solo_substitute + a.run_outs_assisted_substitute) AS involvements_total
FROM agg a
JOIN players p ON p.player_id = a.player_id
"""

MATCH_COLUMNS = (
    'match_id, player_id, player_name, season, venue, opponent, runs, balls_faced, '
    'fours, sixes, "out", dismissal_type, strike_rate, dot_balls, singles, doubles, triples, '
    'innings_number, batting_position, batting_position_basis, is_shortened_innings'
)
CAREER_COLUMNS = (
    'player_id, player_name, matches, innings, not_outs, runs, balls_faced, '
    'highest_score, average, strike_rate, hundreds, fifties, thirties, ducks, fours, '
    'sixes, dot_balls, singles, doubles, triples, boundary_percentage, '
    'balls_per_boundary, runs_per_match, runs_per_innings, highest_score_not_out'
)
BOWLING_MATCH_COLUMNS = (
    'match_id, player_id, player_name, innings_number, season, venue, opponent, '
    'is_shortened_innings, legal_balls, total_deliveries, runs_conceded, wickets, maidens, '
    'dot_balls, strict_dot_balls, fours_conceded, sixes_conceded, wides_balls, wides_runs, '
    'noballs_balls, noballs_runs, economy, strike_rate, average'
)
BOWLING_CAREER_COLUMNS = (
    'player_id, player_name, matches_bowled, legal_balls, total_deliveries, runs_conceded, '
    'wickets, maidens, dot_balls, strict_dot_balls, fours_conceded, sixes_conceded, '
    'wides_balls, wides_runs, noballs_balls, noballs_runs, four_wicket_hauls, five_wicket_hauls, '
    'best_wickets, best_runs_conceded, best_legal_balls, best_match_id, economy, average, '
    'strike_rate, boundary_ball_pct_conceded'
)
FIELDING_CAREER_COLUMNS = (
    'player_id, player_name, catches_primary, catches_substitute, catches_cnb, catches_total, '
    'stumpings_primary, stumpings_substitute, stumpings_total, run_outs_solo_primary, '
    'run_outs_solo_substitute, run_outs_assisted_primary, run_outs_assisted_substitute, '
    'run_outs_total_primary, run_outs_total_substitute, run_outs_total, involvements_total'
)

_REG = "FROM deliveries WHERE innings_number <= 2"
_PMS = "FROM player_match_stats"
_PBMS = "FROM player_bowling_match_stats"
_PBCS = "FROM player_bowling_career_stats"
_PFCS = "FROM player_fielding_career_stats"

# Each pair of queries must return the exact same value after the rebuild.
RECONCILIATIONS = {
    "runs: deliveries = match stats": (
        f"SELECT SUM(batter_runs) {_REG}", f"SELECT SUM(runs) {_PMS}"),
    "balls faced: deliveries = match stats": (
        f"SELECT COUNT(*) FILTER (WHERE wides = 0) {_REG}", f"SELECT SUM(balls_faced) {_PMS}"),
    "fours: deliveries = match stats": (
        f"SELECT COUNT(*) FILTER (WHERE batter_runs = 4 AND NOT non_boundary) {_REG}",
        f"SELECT SUM(fours) {_PMS}"),
    "sixes: deliveries = match stats": (
        f"SELECT COUNT(*) FILTER (WHERE batter_runs = 6 AND NOT non_boundary) {_REG}",
        f"SELECT SUM(sixes) {_PMS}"),
    "dismissals: wickets = match stats": (
        "SELECT COUNT(DISTINCT (match_id, batter_out)) FROM wickets "
        f"WHERE innings_number <= 2 AND kind_of_wicket NOT IN {NOT_A_DISMISSAL}",
        f'SELECT COUNT(*) FILTER (WHERE "out") {_PMS}'),
    "career rows = players who appeared": (
        "SELECT COUNT(DISTINCT player_id) FROM match_squads",
        "SELECT COUNT(*) FROM player_career_stats"),
    "runs: match stats = career": (
        f"SELECT SUM(runs) {_PMS}", "SELECT SUM(runs) FROM player_career_stats"),
    "runs: match stats = leaderboard view": (
        f"SELECT SUM(runs) {_PMS}", "SELECT SUM(runs) FROM player_stats"),
    "innings: match stats = career": (
        f"SELECT COUNT(*) {_PMS}", "SELECT SUM(innings) FROM player_career_stats"),
    "batting positions populated & unique": (
        f"SELECT COUNT(*) {_PMS}",
        f"SELECT COUNT(DISTINCT (match_id, innings_number, batting_position)) {_PMS} "
        "WHERE batting_position BETWEEN 1 AND 11 AND batting_position_basis IS NOT NULL"),
    "highest_score_not_out populated iff innings > 0": (
        "SELECT COUNT(*) FROM player_career_stats WHERE innings > 0",
        "SELECT COUNT(*) FROM player_career_stats WHERE highest_score_not_out IS NOT NULL"),
    "bowling legal balls: deliveries = match = career": (
        f"SELECT COUNT(*) FILTER (WHERE wides = 0 AND noballs = 0) {_REG}",
        f"SELECT SUM(legal_balls) {_PBMS}"),
    "bowling legal balls: match = career": (
        f"SELECT SUM(legal_balls) {_PBMS}", f"SELECT SUM(legal_balls) {_PBCS}"),
    "bowling runs conceded: deliveries = match": (
        f"SELECT SUM(batter_runs + wides + noballs) {_REG}",
        f"SELECT SUM(runs_conceded) {_PBMS}"),
    "bowling runs conceded: match = career": (
        f"SELECT SUM(runs_conceded) {_PBMS}", f"SELECT SUM(runs_conceded) {_PBCS}"),
    "bowling wickets: wickets = match": (
        f"SELECT COUNT(*) FROM wickets WHERE innings_number <= 2 AND kind_of_wicket IN {BOWLER_WICKETS}",
        f"SELECT SUM(wickets) {_PBMS}"),
    "bowling wickets: match = career": (
        f"SELECT SUM(wickets) {_PBMS}", f"SELECT SUM(wickets) {_PBCS}"),
    "bowling dot balls: deliveries = career": (
        f"SELECT COUNT(*) FILTER (WHERE wides = 0 AND noballs = 0 AND batter_runs = 0) {_REG}",
        f"SELECT SUM(dot_balls) {_PBCS}"),
    "bowling strict dot balls: deliveries = career": (
        f"SELECT COUNT(*) FILTER (WHERE wides = 0 AND noballs = 0 AND total_runs = 0) {_REG}",
        f"SELECT SUM(strict_dot_balls) {_PBCS}"),
    "bowling fours conceded: deliveries = career": (
        f"SELECT COUNT(*) FILTER (WHERE batter_runs = 4 AND NOT non_boundary) {_REG}",
        f"SELECT SUM(fours_conceded) {_PBCS}"),
    "bowling sixes conceded: deliveries = career": (
        f"SELECT COUNT(*) FILTER (WHERE batter_runs = 6 AND NOT non_boundary) {_REG}",
        f"SELECT SUM(sixes_conceded) {_PBCS}"),
    "bowling maidens: match = career": (
        f"SELECT COALESCE(SUM(maidens), 0) {_PBMS}",
        f"SELECT COALESCE(SUM(maidens), 0) {_PBCS}"),
    "bowling 4w hauls: match = career": (
        f"SELECT COUNT(*) FILTER (WHERE wickets = 4) {_PBMS}",
        f"SELECT COALESCE(SUM(four_wicket_hauls), 0) {_PBCS}"),
    "bowling 5w+ hauls: match = career": (
        f"SELECT COUNT(*) FILTER (WHERE wickets >= 5) {_PBMS}",
        f"SELECT COALESCE(SUM(five_wicket_hauls), 0) {_PBCS}"),
    "fielding fielder catches: wicket_fielders = career": (
        "SELECT COUNT(*) FROM wicket_fielders wf JOIN wickets w ON w.wicket_id = wf.wicket_id "
        "WHERE w.innings_number <= 2 AND w.kind_of_wicket = 'caught'",
        f"SELECT COALESCE(SUM(catches_primary + catches_substitute), 0) {_PFCS}"),
    "fielding c&b catches: wickets = career": (
        "SELECT COUNT(*) FROM wickets WHERE innings_number <= 2 AND kind_of_wicket = 'caught and bowled'",
        f"SELECT COALESCE(SUM(catches_cnb), 0) {_PFCS}"),
    "fielding stumpings: wicket_fielders = career": (
        "SELECT COUNT(*) FROM wicket_fielders wf JOIN wickets w ON w.wicket_id = wf.wicket_id "
        "WHERE w.innings_number <= 2 AND w.kind_of_wicket = 'stumped'",
        f"SELECT COALESCE(SUM(stumpings_total), 0) {_PFCS}"),
    "fielding solo run-out involvements": (
        "SELECT COUNT(*) FROM ("
        "SELECT w.wicket_id FROM wickets w JOIN wicket_fielders wf ON wf.wicket_id = w.wicket_id "
        "WHERE w.innings_number <= 2 AND w.kind_of_wicket = 'run out' "
        "GROUP BY w.wicket_id HAVING COUNT(*) = 1) s",
        f"SELECT COALESCE(SUM(run_outs_solo_primary + run_outs_solo_substitute), 0) {_PFCS}"),
    "fielding assisted run-out involvements": (
        "SELECT COALESCE(SUM(cnt), 0) FROM ("
        "SELECT COUNT(*) AS cnt FROM wickets w JOIN wicket_fielders wf ON wf.wicket_id = w.wicket_id "
        "WHERE w.innings_number <= 2 AND w.kind_of_wicket = 'run out' "
        "GROUP BY w.wicket_id HAVING COUNT(*) >= 2) a",
        f"SELECT COALESCE(SUM(run_outs_assisted_primary + run_outs_assisted_substitute), 0) {_PFCS}"),
    "fielding zero officials-only rows": (
        "SELECT 0",
        "SELECT COUNT(*) FROM player_fielding_career_stats f "
        "WHERE NOT EXISTS (SELECT 1 FROM match_squads s WHERE s.player_id = f.player_id) "
        "AND NOT EXISTS (SELECT 1 FROM wicket_fielders wf WHERE wf.fielder_id = f.player_id)"),
}


class ReconciliationError(RuntimeError):
    pass


def _scalar(cur, sql):
    cur.execute(sql)
    return cur.fetchone()[0]


def verify_target_identity(cur):
    """Return safe target database metadata without exposing credentials or URLs."""
    cur.execute(
        """
        SELECT current_database(),
               COALESCE(inet_server_addr()::text, 'local_socket'),
               COALESCE(inet_server_port()::text, ''),
               current_user
        """
    )
    db_name, host, port, user = cur.fetchone()
    return {"database": db_name, "host": host, "port": port, "user": user}


def _preflight(cur):
    """Verify schema migration state, extras integrity, metadata coverage and identities."""
    required_objects = (
        ("player_match_stats", "innings_number"),
        ("player_match_stats", "batting_position"),
        ("player_match_stats", "batting_position_basis"),
        ("player_match_stats", "is_shortened_innings"),
        ("player_career_stats", "highest_score_not_out"),
        ("deliveries", "noballs"),
        ("deliveries", "byes"),
        ("deliveries", "legbyes"),
        ("deliveries", "penalty"),
        ("matches", "scheduled_overs"),
        ("matches", "outcome_type"),
        ("player_bowling_match_stats", "legal_balls"),
        ("player_bowling_career_stats", "boundary_ball_pct_conceded"),
        ("player_fielding_career_stats", "involvements_total"),
        ("match_innings", "phase_eligibility"),
        ("wicket_fielders", "is_substitute"),
    )
    for table_name, col_name in required_objects:
        if not _scalar(
            cur,
            f"SELECT EXISTS (SELECT 1 FROM information_schema.columns "
            f"WHERE table_schema = 'public' AND table_name = '{table_name}' "
            f"AND column_name = '{col_name}')",
        ):
            raise ReconciliationError(
                f"Schema missing {table_name}.{col_name}; apply migrations 006-008 and backfill first"
            )

    if not _scalar(
        cur,
        "SELECT EXISTS (SELECT 1 FROM pg_constraint "
        "WHERE conrelid = to_regclass('public.deliveries') "
        "AND conname = 'deliveries_extras_sum_check' AND contype = 'c' AND convalidated)",
    ):
        raise ReconciliationError(
            "Migration 007 not complete (deliveries_extras_sum_check missing or unvalidated)"
        )

    if _scalar(cur, "SELECT COUNT(*) FROM deliveries") == 0:
        raise ReconciliationError("deliveries is empty; refusing to replace statistics")
    if _scalar(cur, "SELECT COUNT(*) FROM deliveries WHERE delivery_seq IS NULL"):
        raise ReconciliationError("deliveries are not mapped to raw JSON; run backfill_from_raw.py")
    if _scalar(cur, "SELECT COUNT(*) FROM matches WHERE match_date IS NULL"):
        raise ReconciliationError("some matches have no date; run backfill_from_raw.py")
    if _scalar(cur, "SELECT COUNT(*) FROM matches WHERE scheduled_overs IS NULL OR outcome_type IS NULL"):
        raise ReconciliationError("matches outcome metadata missing; run backfill_phase3_from_raw.py")
    if _scalar(
        cur,
        "SELECT COUNT(*) FROM deliveries WHERE noballs IS NULL OR byes IS NULL "
        "OR legbyes IS NULL OR penalty IS NULL",
    ):
        raise ReconciliationError("delivery extras incomplete; run backfill_phase3_from_raw.py")
    if _scalar(
        cur,
        "SELECT COUNT(*) FROM deliveries WHERE extras_runs <> wides + noballs + byes + legbyes + penalty "
        "OR total_runs <> batter_runs + extras_runs "
        "OR wides < 0 OR noballs < 0 OR byes < 0 OR legbyes < 0 OR penalty < 0",
    ):
        raise ReconciliationError("delivery extras or total-run sums are inconsistent")
    missing_mi = _scalar(
        cur,
        "SELECT COUNT(*) FROM ("
        "SELECT DISTINCT match_id, innings_number FROM deliveries "
        "UNION SELECT DISTINCT match_id, innings_number FROM wickets) u "
        "LEFT JOIN match_innings mi ON mi.match_id = u.match_id AND mi.innings_number = u.innings_number "
        "WHERE mi.match_id IS NULL",
    )
    if missing_mi:
        raise ReconciliationError(f"match_innings missing {missing_mi} innings row(s)")
    bad_wf = _scalar(
        cur,
        "SELECT COUNT(*) FROM wickets w "
        "LEFT JOIN (SELECT wicket_id, COUNT(*) AS cnt FROM wicket_fielders GROUP BY wicket_id) wf "
        "ON wf.wicket_id = w.wicket_id "
        "WHERE (w.kind_of_wicket IN ('caught', 'stumped') AND COALESCE(wf.cnt, 0) <> 1) "
        "OR (w.kind_of_wicket = 'caught and bowled' AND COALESCE(wf.cnt, 0) <> 0)",
    )
    if bad_wf:
        raise ReconciliationError(f"wicket_fielders coverage invalid for {bad_wf} wicket(s)")
    bad_non_sub = _scalar(
        cur,
        "SELECT COUNT(*) FROM wicket_fielders wf "
        "JOIN wickets w ON w.wicket_id = wf.wicket_id "
        "LEFT JOIN match_squads s ON s.match_id = w.match_id AND s.player_id = wf.fielder_id "
        "WHERE NOT wf.is_substitute AND s.player_id IS NULL",
    )
    if bad_non_sub:
        raise ReconciliationError(f"{bad_non_sub} non-substitute fielder(s) absent from match_squads")
    unresolved = _scalar(cur, UNRESOLVED_SQL)
    if unresolved:
        raise ReconciliationError(f"{unresolved} (match, player name) pairs have no player ID")


def rebuild(cur):
    """Rebuild all derived statistics using an open cursor. The caller commits or rolls back."""
    t0 = time.perf_counter()
    target = verify_target_identity(cur)
    cur.execute("SET LOCAL lock_timeout = '10s'")
    cur.execute("SELECT pg_advisory_xact_lock(hashtext('cricketiq.stats'))")
    # Consistent parent-before-child lock order blocking source writers during snapshot + checks.
    cur.execute(
        "LOCK TABLE matches, players, deliveries, wickets, match_squads, "
        "match_innings, wicket_fielders IN SHARE MODE"
    )

    _preflight(cur)

    cur.execute(ZERO_RUN_MISCOUNTED_SQL)
    zero_run_miscounted_overs = cur.fetchall()

    cur.execute(_match_sql_for_schema(cur))
    cur.execute(CAREER_SQL)
    cur.execute(BOWLING_MATCH_SQL)
    cur.execute(BOWLING_CAREER_SQL)
    cur.execute(FIELDING_CAREER_SQL)

    # Guard single-innings-per-match invariant for batting and bowling match tables.
    if _scalar(
        cur,
        "SELECT COUNT(*) FROM ("
        "SELECT match_id, player_id FROM new_pms GROUP BY match_id, player_id HAVING COUNT(*) > 1) d",
    ):
        raise ReconciliationError("player appeared in multiple regular batting innings of the same match")

    # DELETE rather than TRUNCATE: concurrent API readers keep seeing old rows until commit.
    cur.execute("DELETE FROM player_match_stats")
    cur.execute(f"INSERT INTO player_match_stats ({MATCH_COLUMNS}) SELECT {MATCH_COLUMNS} FROM new_pms")
    cur.execute("DELETE FROM player_career_stats")
    cur.execute(f"INSERT INTO player_career_stats ({CAREER_COLUMNS}) SELECT {CAREER_COLUMNS} FROM new_career")
    cur.execute("DELETE FROM player_bowling_match_stats")
    cur.execute(
        f"INSERT INTO player_bowling_match_stats ({BOWLING_MATCH_COLUMNS}) "
        f"SELECT {BOWLING_MATCH_COLUMNS} FROM new_pbms"
    )
    cur.execute("DELETE FROM player_bowling_career_stats")
    cur.execute(
        f"INSERT INTO player_bowling_career_stats ({BOWLING_CAREER_COLUMNS}) "
        f"SELECT {BOWLING_CAREER_COLUMNS} FROM new_bowl_career"
    )
    cur.execute("DELETE FROM player_fielding_career_stats")
    cur.execute(
        f"INSERT INTO player_fielding_career_stats ({FIELDING_CAREER_COLUMNS}) "
        f"SELECT {FIELDING_CAREER_COLUMNS} FROM new_field_career"
    )
    # Plain REFRESH MATERIALIZED VIEW holds ACCESS EXCLUSIVE on player_stats until COMMIT
    # (blocking concurrent top-batters / orange-cap readers briefly rather than exposing torn state).
    # Note: PostgreSQL does allow REFRESH MATERIALIZED VIEW CONCURRENTLY inside a transaction
    # block (requiring an already-populated MV and a unique index without WHERE); plain refresh
    # is retained here because the 741-row MV refreshes in milliseconds offline.
    cur.execute("REFRESH MATERIALIZED VIEW player_stats")

    failures = []
    for name, (expected_sql, actual_sql) in RECONCILIATIONS.items():
        expected, actual = _scalar(cur, expected_sql), _scalar(cur, actual_sql)
        if expected != actual:
            failures.append(f"{name}: expected {expected}, got {actual}")
    if failures:
        raise ReconciliationError("; ".join(failures))

    counts = {
        t: _scalar(cur, f"SELECT COUNT(*) FROM {t}")
        for t in (
            "player_match_stats",
            "player_career_stats",
            "player_stats",
            "player_bowling_match_stats",
            "player_bowling_career_stats",
            "player_fielding_career_stats",
        )
    }
    counts["zero_run_miscounted_overs"] = len(zero_run_miscounted_overs)
    counts["target"] = target
    counts["elapsed_seconds"] = round(time.perf_counter() - t0, 3)
    if zero_run_miscounted_overs:
        counts["zero_run_miscounted_detail"] = zero_run_miscounted_overs

    cur.execute("DROP TABLE new_pms, new_career, new_pbms, new_bowl_career, new_field_career")
    return counts


def main():
    args = parse_args("Rebuild all batting, bowling and fielding statistics")
    conn = connect()
    try:
        with conn.cursor() as cur:
            print("TARGET:", verify_target_identity(cur))
            counts = rebuild(cur)
        if args.apply:
            conn.commit()
            print("COMMITTED", counts)
        else:
            conn.rollback()
            print("DRY RUN (rolled back)", counts)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
