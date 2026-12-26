"""Fill values the first load dropped, using the raw Cricsheet JSON.

- deliveries.delivery_seq (position in the innings, the stable identity)
- deliveries.non_boundary (all-run and overthrow fours and sixes)
- matches.match_date
- matches.match_winner for ties decided by a Super Over (outcome.eliminator)

One transaction, safe to rerun, dry run unless --apply is given.
"""
import glob
import json
import os
import sys
from collections import defaultdict

from psycopg2.extras import execute_values

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cricsheet import iter_deliveries  # noqa: E402
from db_util import connect, parse_args  # noqa: E402

RAW_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "data", "raw")


def read_raw(raw_dir):
    dates, winners, innings_rows = {}, {}, defaultdict(list)
    for path in glob.glob(os.path.join(raw_dir, "*.json")):
        match_id = int(os.path.splitext(os.path.basename(path))[0])
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        info = data["info"]
        dates[match_id] = info["dates"][0]
        if "eliminator" in info["outcome"]:
            winners[match_id] = info["outcome"]["eliminator"]
        for innings_number, over_number, sequence, ball, innings, d in iter_deliveries(data):
            identity = (over_number, ball, innings["team"], d["batter"], d["non_striker"],
                        d["bowler"], d["runs"]["batter"], d["runs"]["extras"],
                        d["runs"]["total"], d.get("extras", {}).get("wides", 0))
            innings_rows[(match_id, innings_number)].append(
                (identity, bool(d["runs"].get("non_boundary"))))
    return dates, winners, innings_rows


def map_deliveries(cur, innings_rows, match_ids):
    """Pair every database row with exactly one raw delivery.

    Within an innings, rows ordered by delivery_id must equal the raw array position
    by position on every stored field. Any difference aborts the whole backfill.
    """
    cur.execute("""
        SELECT match_id, innings_number, delivery_id, delivery_seq,
               over_number, ball_number, batting_team, batter, non_striker, bowler,
               batter_runs, extras_runs, total_runs, wides
        FROM deliveries ORDER BY match_id, innings_number, delivery_id
    """)
    stored = defaultdict(list)
    for row in cur.fetchall():
        stored[row[:2]].append(row[2:])

    expected = {key for key in innings_rows if key[0] in match_ids}
    mapping, problems = [], []
    for key in sorted(expected | set(stored)):
        raw, rows = innings_rows.get(key, []), stored.get(key, [])
        if len(raw) != len(rows):
            problems.append(f"{key}: {len(raw)} raw deliveries, {len(rows)} rows")
            continue
        for sequence, ((identity, non_boundary), row) in enumerate(zip(raw, rows), start=1):
            delivery_id, stored_sequence = row[0], row[1]
            if tuple(row[2:]) != identity or stored_sequence not in (None, sequence):
                problems.append(f"{key} position {sequence}: row {delivery_id} differs")
                break
            mapping.append((delivery_id, sequence, non_boundary))
    if problems:
        raise RuntimeError(f"{len(problems)} innings do not map to raw JSON: {problems[:5]}")
    return mapping


def backfill(cur, raw_dir=RAW_DIR):
    dates, winners, innings_rows = read_raw(raw_dir)
    cur.execute("LOCK TABLE matches, deliveries IN SHARE ROW EXCLUSIVE MODE")
    cur.execute("SELECT match_id, team_1, team_2 FROM matches")
    teams = {row[0]: row[1:] for row in cur.fetchall()}
    missing = set(teams) - set(dates)
    if missing:
        raise RuntimeError(f"No raw file for {len(missing)} matches, e.g. {sorted(missing)[:5]}")

    mapping = map_deliveries(cur, innings_rows, set(teams))

    execute_values(cur, """
        UPDATE matches AS m SET match_date = v.d::date
        FROM (VALUES %s) AS v(id, d) WHERE m.match_id = v.id
    """, [(match_id, dates[match_id]) for match_id in teams], page_size=1000)
    applied = 0
    for match_id, winner in winners.items():
        if match_id not in teams:
            continue
        if winner not in teams[match_id]:
            raise RuntimeError(f"Super Over winner {winner!r} did not play match {match_id}")
        cur.execute("UPDATE matches SET match_winner = %s WHERE match_id = %s", (winner, match_id))
        applied += 1
    execute_values(cur, """
        UPDATE deliveries AS d SET delivery_seq = v.seq, non_boundary = v.nb
        FROM (VALUES %s) AS v(id, seq, nb) WHERE d.delivery_id = v.id
    """, mapping, page_size=5000)

    return {"match_dates": len(teams), "super_over_winners": applied,
            "deliveries_mapped": len(mapping), "unmatched": 0,
            "non_boundary": sum(1 for row in mapping if row[2])}


def main():
    args = parse_args("Backfill columns from raw JSON")
    conn = connect()
    try:
        with conn.cursor() as cur:
            result = backfill(cur)
        if args.apply:
            conn.commit()
            print("COMMITTED", result)
        else:
            conn.rollback()
            print("DRY RUN (rolled back)", result)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
