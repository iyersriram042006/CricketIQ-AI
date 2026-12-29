"""Rebuild player_match_stats, player_career_stats and player_stats in one transaction.

Definitions: docs/statistics_definitions.md
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from db_util import connect, parse_args  # noqa: E402

NOT_A_DISMISSAL = "('retired hurt', 'retired not out')"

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

MATCH_SQL = f"""
CREATE TEMP TABLE new_pms ON COMMIT DROP AS
WITH reg AS (SELECT * FROM deliveries WHERE innings_number <= 2),
part AS (
    SELECT match_id, batter AS name, batting_team FROM reg
    UNION SELECT match_id, non_striker, batting_team FROM reg
    UNION SELECT match_id, batter_out, batting_team FROM wickets WHERE innings_number <= 2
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
    COALESCE(b.doubles, 0) AS doubles, COALESCE(b.triples, 0) AS triples
FROM part p
JOIN matches m ON m.match_id = p.match_id
JOIN match_squads s ON s.match_id = p.match_id AND s.player_name = p.name
LEFT JOIN bat b ON b.match_id = p.match_id AND b.name = p.name
LEFT JOIN dis d ON d.match_id = p.match_id AND d.name = p.name
"""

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
    ROUND(b.runs::numeric / NULLIF(b.innings, 0), 2) AS runs_per_innings
FROM app a LEFT JOIN b ON b.player_id = a.player_id
"""

MATCH_COLUMNS = ('match_id, player_id, player_name, season, venue, opponent, runs, balls_faced, '
                 'fours, sixes, "out", dismissal_type, strike_rate, dot_balls, singles, doubles, triples')
CAREER_COLUMNS = ('player_id, player_name, matches, innings, not_outs, runs, balls_faced, '
                  'highest_score, average, strike_rate, hundreds, fifties, thirties, ducks, fours, '
                  'sixes, dot_balls, singles, doubles, triples, boundary_percentage, '
                  'balls_per_boundary, runs_per_match, runs_per_innings')

_REG = "FROM deliveries WHERE innings_number <= 2"
_PMS = "FROM player_match_stats"

# Each pair of queries must return the same number after the rebuild.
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
}


class ReconciliationError(RuntimeError):
    pass


def _scalar(cur, sql):
    cur.execute(sql)
    return cur.fetchone()[0]


def rebuild(cur):
    """Rebuild all derived statistics using an open cursor. The caller commits or rolls back."""
    cur.execute("SET LOCAL lock_timeout = '10s'")
    cur.execute("SELECT pg_advisory_xact_lock(hashtext('cricketiq.stats'))")
    # Block writers to the source tables while numbers are computed and checked.
    cur.execute("LOCK TABLE matches, deliveries, wickets, match_squads IN SHARE MODE")

    if _scalar(cur, "SELECT COUNT(*) FROM deliveries") == 0:
        raise ReconciliationError("deliveries is empty; refusing to replace statistics")
    # Without the backfill, all-run fours would silently count as boundaries.
    if _scalar(cur, "SELECT COUNT(*) FROM deliveries WHERE delivery_seq IS NULL"):
        raise ReconciliationError("deliveries are not mapped to raw JSON; run backfill_from_raw.py")
    if _scalar(cur, "SELECT COUNT(*) FROM matches WHERE match_date IS NULL"):
        raise ReconciliationError("some matches have no date; run backfill_from_raw.py")
    unresolved = _scalar(cur, UNRESOLVED_SQL)
    if unresolved:
        raise ReconciliationError(f"{unresolved} (match, player name) pairs have no player ID")

    cur.execute(MATCH_SQL)
    cur.execute(CAREER_SQL)
    # DELETE rather than TRUNCATE: readers keep seeing the old rows until commit.
    cur.execute("DELETE FROM player_match_stats")
    cur.execute(f"INSERT INTO player_match_stats ({MATCH_COLUMNS}) SELECT {MATCH_COLUMNS} FROM new_pms")
    cur.execute("DELETE FROM player_career_stats")
    cur.execute(f"INSERT INTO player_career_stats ({CAREER_COLUMNS}) SELECT {CAREER_COLUMNS} FROM new_career")
    cur.execute("REFRESH MATERIALIZED VIEW player_stats")

    failures = []
    for name, (expected_sql, actual_sql) in RECONCILIATIONS.items():
        expected, actual = _scalar(cur, expected_sql), _scalar(cur, actual_sql)
        if expected != actual:
            failures.append(f"{name}: expected {expected}, got {actual}")
    if failures:
        raise ReconciliationError("; ".join(failures))

    counts = {t: _scalar(cur, f"SELECT COUNT(*) FROM {t}")
              for t in ("player_match_stats", "player_career_stats", "player_stats")}
    cur.execute("DROP TABLE new_pms, new_career")
    return counts


def main():
    args = parse_args("Rebuild all batting statistics")
    conn = connect()
    try:
        with conn.cursor() as cur:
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
