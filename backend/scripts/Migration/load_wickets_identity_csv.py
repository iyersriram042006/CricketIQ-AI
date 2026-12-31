"""Load complete wicket and fielder CSV exports into an identity-ready database.

The caller supplies an open transaction after deliveries and player registries are
loaded. This is an initial load for the named matches, not an incremental importer.
The function uses a savepoint so validation or insertion failure preserves the
caller's earlier work while removing every wicket row from this call.
"""

import csv
import sys
from collections import defaultdict
from pathlib import Path

from psycopg2.extras import execute_values

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Extraction"))
from extract_wickets import FIELDER_HEADERS, WICKET_HEADERS  # noqa: E402


def _rows(path, expected_headers):
    with Path(path).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != expected_headers:
            raise ValueError(
                f"Stale or incompatible {Path(path).name} headers; re-run "
                "backend/scripts/Extraction/extract_wickets.py"
            )
        for line, row in enumerate(reader, 2):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"Malformed {Path(path).name} row {line}; re-run extraction")
            yield row


def _positive(row, name, *, maximum=None):
    value = row[name]
    if not value.isdecimal() or int(value) < 1 or (maximum is not None and int(value) > maximum):
        raise ValueError(f"Invalid {name} ordinal in wicket CSV: {value!r}")
    return int(value)


def load_identity_csv(cur, wickets_csv, fielders_csv):
    """Validate and insert one complete wicket export, returning inserted counts."""
    cur.execute("SAVEPOINT wicket_identity_csv_load")
    try:
        cur.execute(
            "SELECT COUNT(*) FROM pg_attribute WHERE attrelid='public.wickets'::regclass "
            "AND attname IN ('delivery_seq','wicket_event_seq') AND attnotnull AND NOT attisdropped"
        )
        if cur.fetchone()[0] != 2:
            raise RuntimeError("Apply and validate wicket identity migrations 009-011 before identity-aware CSV loading")

        wickets = {}
        match_ids = set()
        event_ordinals = defaultdict(set)
        for row in _rows(wickets_csv, WICKET_HEADERS):
            mid = _positive(row, "Match ID")
            inn = _positive(row, "Innings Number")
            seq = _positive(row, "Delivery Sequence")
            event = _positive(row, "Wicket Event Sequence", maximum=32767)
            over = row["Over"]
            ball = _positive(row, "Ball Number")
            if not over.isdecimal():
                raise ValueError("Invalid wicket over number")
            key = mid, inn, seq, event
            if key in wickets:
                raise ValueError(f"Duplicate wicket event identity {key}")
            match_ids.add(mid)
            event_ordinals[(mid, inn, seq)].add(event)
            wickets[key] = (
                row, int(over), ball, row["Fielder"] or None,
            )
        for delivery_key, ordinals in event_ordinals.items():
            if ordinals != set(range(1, len(ordinals) + 1)):
                raise ValueError(f"Non-contiguous wicket event ordinals for {delivery_key}")

        fielders = defaultdict(list)
        for row in _rows(fielders_csv, FIELDER_HEADERS):
            key = (
                _positive(row, "Match ID"), _positive(row, "Innings Number"),
                _positive(row, "Delivery Sequence"),
                _positive(row, "Wicket Event Sequence", maximum=32767),
            )
            if key not in wickets:
                raise ValueError(f"Fielder references missing wicket event {key}")
            for field in ("Over", "Ball Number", "Batter Out", "Bowler", "Kind of Wicket"):
                if row[field] != wickets[key][0][field]:
                    raise ValueError(f"Conflicting fielder event description for {key}")
            fseq = _positive(row, "Fielder Seq", maximum=32767)
            if row["Is Substitute"] not in {"True", "False"}:
                raise ValueError(f"Invalid substitute flag for {key}")
            fielders[key].append((fseq, row["Fielder ID"], row["Fielder Name"],
                                  row["Is Substitute"] == "True"))
        for key, rows in fielders.items():
            rows.sort()
            if [r[0] for r in rows] != list(range(1, len(rows) + 1)):
                raise ValueError(f"Non-contiguous or duplicate fielder ordinals for {key}")

        for key, (row, _, _, fielder_text) in wickets.items():
            if fielder_text != (", ".join(f[2] for f in fielders[key]) or None):
                raise ValueError(f"Wicket fielder display disagrees with normalized fielders for {key}")

        if not wickets:
            if any(True for _ in _rows(fielders_csv, FIELDER_HEADERS)):
                raise ValueError("Fielder rows without wicket rows")
            cur.execute("RELEASE SAVEPOINT wicket_identity_csv_load")
            return {"wickets": 0, "fielders": 0}

        cur.execute(
            "SELECT match_id, innings_number, delivery_seq, batting_team, over_number, "
            "ball_number, bowler, batter, non_striker FROM deliveries WHERE match_id=ANY(%s)",
            (list(match_ids),),
        )
        delivery_map = {(r[0], r[1], r[2]): r[3:] for r in cur.fetchall()}
        cur.execute("SELECT match_id, player_name, player_id FROM match_squads WHERE match_id=ANY(%s)",
                    (list(match_ids),))
        squad = {(mid, name): pid for mid, name, pid in cur.fetchall()}
        cur.execute("SELECT player_id FROM players")
        player_ids = {r[0] for r in cur.fetchall()}
        cur.execute("SELECT DISTINCT match_id FROM wickets WHERE match_id=ANY(%s)", (list(match_ids),))
        if cur.fetchone() is not None:
            raise RuntimeError("Identity-aware CSV load requires matches with no existing wickets")

        inserted = []
        for key, (row, over, ball, fielder_text) in sorted(wickets.items()):
            delivery = delivery_map.get(key[:3])
            if delivery is None:
                raise ValueError(f"Missing exact delivery reference for wicket {key}")
            if delivery[:4] != (row["Batting Team"], over, ball, row["Bowler"]):
                raise ValueError(f"Conflicting stored delivery description for wicket {key}")
            if row["Batter Out"] not in delivery[4:] and row["Kind of Wicket"] not in {
                "timed out", "retired hurt", "retired out", "retired not out"
            }:
                raise ValueError(f"Batter out is unrelated to delivery for wicket {key}")
            if (key[0], row["Batter Out"]) not in squad or (key[0], row["Bowler"]) not in squad:
                raise ValueError(f"Missing canonical player registry mapping for wicket {key}")
            for _, fid, name, is_sub in fielders[key]:
                if fid not in player_ids or (not is_sub and squad.get((key[0], name)) != fid):
                    raise ValueError(f"Invalid canonical fielder mapping for wicket {key}")
            inserted.append((key[0], key[1], row["Batting Team"], over, ball,
                             row["Batter Out"], row["Bowler"], fielder_text,
                             row["Kind of Wicket"], key[2], key[3]))

        returned = execute_values(
            cur,
            "INSERT INTO wickets (match_id, innings_number, batting_team, over_number, ball_number, "
            "batter_out, bowler, fielder, kind_of_wicket, delivery_seq, wicket_event_seq) "
            "VALUES %s RETURNING wicket_id, match_id, innings_number, delivery_seq, wicket_event_seq",
            inserted, page_size=1000, fetch=True,
        )
        ids = {(mid, inn, seq, event): wid for wid, mid, inn, seq, event in returned}
        fielder_rows = [(ids[key], *fielder) for key, rows in fielders.items() for fielder in rows]
        if fielder_rows:
            execute_values(
                cur,
                "INSERT INTO wicket_fielders (wicket_id, fielder_seq, fielder_id, fielder_name, "
                "is_substitute) VALUES %s",
                fielder_rows, page_size=1000,
            )
        cur.execute("RELEASE SAVEPOINT wicket_identity_csv_load")
        return {"wickets": len(inserted), "fielders": len(fielder_rows)}
    except Exception:
        cur.execute("ROLLBACK TO SAVEPOINT wicket_identity_csv_load")
        cur.execute("RELEASE SAVEPOINT wicket_identity_csv_load")
        raise
