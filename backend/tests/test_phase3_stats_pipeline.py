"""Synthetic edge-case, rollback, gap-fix, and CSV compatibility tests for Step 3B.3.

Runs strictly against disposable local databases ending in _test (never the full-data clone).
"""
import csv
import json
import sys

import psycopg2
import pytest

from conftest import (
    BACKEND,
    MIGRATION,
    MIGRATION_002,
    MIGRATION_003,
    MIGRATION_004,
    MIGRATION_005,
    MIGRATION_006,
    MIGRATION_007,
    MIGRATION_008,
    MIGRATION_009,
    MIGRATION_010,
    MIGRATION_011,
    create_baseline,
    recreate,
)

for folder in ("scripts", "scripts/Analytics", "scripts/Extraction", "scripts/Migration"):
    p = str(BACKEND / folder)
    if p not in sys.path:
        sys.path.insert(0, p)

import stats_pipeline  # noqa: E402
from backfill_phase3_from_raw import backfill_phase3  # noqa: E402
from backfill_wicket_identity_from_raw import backfill as backfill_wicket_identity  # noqa: E402
from extract_deliveries import extract_deliveries  # noqa: E402
from extract_extras_breakdown import extract_extras_breakdown  # noqa: E402
from extract_matches import extract_matches  # noqa: E402
from extract_players import extract_players  # noqa: E402
from extract_wickets import FIELDER_HEADERS, WICKET_HEADERS, extract_wickets  # noqa: E402


def _ball(label, batter, non_striker, bowler, runs=0, extras=None, wickets=None, non_boundary=False):
    ex_total = sum((extras or {}).values())
    b = {
        "actual_delivery": label,
        "batter": batter,
        "non_striker": non_striker,
        "bowler": bowler,
        "runs": {"batter": runs, "extras": ex_total, "total": runs + ex_total},
    }
    if extras:
        b["extras"] = extras
    if non_boundary:
        b["runs"]["non_boundary"] = True
    if wickets:
        b["wickets"] = wickets
    return b


def _all_snapshot(cur):
    tables = {
        "player_match_stats": "match_id, player_id",
        "player_career_stats": "player_id",
        "player_stats": "player_id",
        "player_bowling_match_stats": "match_id, player_id",
        "player_bowling_career_stats": "player_id",
        "player_fielding_career_stats": "player_id",
    }
    snap = {}
    for tbl, order in tables.items():
        cur.execute(f"SELECT * FROM {tbl} ORDER BY {order}")
        cols = [d.name for d in cur.description]
        rows = cur.fetchall()
        if "last_updated" in cols:
            idx = cols.index("last_updated")
            rows = [r[:idx] + r[idx + 1:] for r in rows]
        snap[tbl] = rows
    return snap


def _load_synthetic_csv_and_backfill(url, raw_dir, csv_dir, matches_map):
    """Load extracted CSVs (including match_innings.csv & wicket_fielders.csv) into a fresh DB."""
    conn = psycopg2.connect(url)
    conn.autocommit = True
    with conn.cursor() as cur:
        create_baseline(cur)
        for mig in (MIGRATION, MIGRATION_002, MIGRATION_003, MIGRATION_004, MIGRATION_005, MIGRATION_006):
            cur.execute(mig.read_text())

        with (csv_dir / "players.csv").open(newline="") as fh:
            for r in csv.DictReader(fh):
                cur.execute("INSERT INTO players (player_id, player_name) VALUES (%s,%s)",
                            (r["Player ID"], r["Player Name"]))

        with (csv_dir / "matches.csv").open(newline="") as fh:
            for r in csv.DictReader(fh):
                cur.execute(
                    "INSERT INTO matches (match_id, team_1, team_2, venue, city, season, toss_winner, "
                    "toss_decision, match_winner, match_date, scheduled_overs, outcome_type, result_method, eliminator_team) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        r["Match ID"], r["Team 1"], r["Team 2"], r["Venue"] or None, r["City"] or None,
                        r["Season"] or None, r["Toss Winner"] or None, r["Toss Decision"] or None,
                        r["Match Winner"] or None, r["Match Date"] or None,
                        r["Scheduled Overs"], r["Outcome Type"],
                        r["Result Method"] or None, r["Eliminator Team"] or None,
                    ),
                )

        # Load match_squads directly from raw match info
        for mid, data in sorted(matches_map.items()):
            reg = data["info"]["registry"]["people"]
            for team, names in data["info"]["players"].items():
                for nm in names:
                    cur.execute(
                        "INSERT INTO match_squads (match_id, team_name, player_id, player_name) VALUES (%s,%s,%s,%s)",
                        (mid, team, reg[nm], nm),
                    )

        with (csv_dir / "deliveries.csv").open(newline="") as fh:
            for r in csv.DictReader(fh):
                cur.execute(
                    "INSERT INTO deliveries (match_id, innings_number, batting_team, over_number, ball_number, "
                    "batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides, "
                    "noballs, byes, legbyes, penalty, non_boundary, delivery_seq) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        r["Match ID"], r["Innings Number"], r["Batting Team"], r["Over"], r["Ball Number"],
                        r["Batter"], r["Non Striker"], r["Bowler"], r["Batter Runs"], r["Extras Runs"],
                        r["Total Runs"], r["Wides"], r["Noballs"], r["Byes"], r["Legbyes"], r["Penalty"],
                        r["Non Boundary"], r["Delivery Sequence"],
                    ),
                )

        with (csv_dir / "extras_breakdown.csv").open(newline="") as fh:
            for r in csv.DictReader(fh):
                cur.execute(
                    "INSERT INTO extras_breakdown (match_id, innings_number, over_number, ball_number, extra_type, extra_runs) "
                    "VALUES (%s,%s,%s,%s,%s,%s)",
                    (r["Match ID"], r["Innings Number"], r["Over"], r["Ball Number"], r["Extra Type"], r["Extra Runs"]),
                )

        wkt_id_map = {}
        with (csv_dir / "wickets.csv").open(newline="") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames != WICKET_HEADERS:
                raise ValueError("Stale wickets.csv headers; re-run extract_wickets.py")
            for r in reader:
                cur.execute(
                    "INSERT INTO wickets (match_id, innings_number, batting_team, over_number, ball_number, "
                    "batter_out, bowler, fielder, kind_of_wicket) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING wicket_id",
                    (
                        r["Match ID"], r["Innings Number"], r["Batting Team"], r["Over"], r["Ball Number"],
                        r["Batter Out"], r["Bowler"], r["Fielder"] or None, r["Kind of Wicket"],
                    ),
                )
                wid = cur.fetchone()[0]
                key = (r["Match ID"], r["Innings Number"], r["Delivery Sequence"], r["Wicket Event Sequence"])
                if key in wkt_id_map:
                    raise ValueError(f"Duplicate wicket event identity {key}")
                wkt_id_map[key] = wid

        # Direct CSV load test for match_innings.csv and wicket_fielders.csv!
        with (csv_dir / "match_innings.csv").open(newline="") as fh:
            for r in csv.DictReader(fh):
                mc_arr = [int(x) for x in r["Miscounted Over Numbers"].split(",") if x]
                cur.execute(
                    "INSERT INTO match_innings VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        r["Match ID"], r["Innings Number"], r["Batting Team"], r["Is Super Over"],
                        r["Target Runs"] or None, r["Target Overs Raw"] or None, r["Target Legal Balls"] or None,
                        r["Completed Legal Balls"], r["Wickets Fallen"], r["Is All Out"],
                        r["Has Miscounted Overs"], mc_arr,
                        r["PP Type"] or None, r["PP From Raw Token"] or None, r["PP To Raw Token"] or None,
                        r["PP From Over Num"] or None, r["PP From Ball Seq"] or None,
                        r["PP To Over Num"] or None, r["PP To Ball Seq"] or None,
                        r["PP To Resolution"] or None, r["Phase Eligibility"] or None,
                    ),
                )

        with (csv_dir / "wicket_fielders.csv").open(newline="") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames != FIELDER_HEADERS:
                raise ValueError("Stale wicket_fielders.csv headers; re-run extract_wickets.py")
            for r in reader:
                key = (r["Match ID"], r["Innings Number"], r["Delivery Sequence"], r["Wicket Event Sequence"])
                cur.execute(
                    "INSERT INTO wicket_fielders (wicket_id, fielder_seq, fielder_id, fielder_name, is_substitute) "
                    "VALUES (%s,%s,%s,%s,%s)",
                    (wkt_id_map[key], r["Fielder Seq"], r["Fielder ID"], r["Fielder Name"], r["Is Substitute"]),
                )

        # Backfill must see 100% unchanged rows (validates CSV <-> backfill parity!).
    conn.autocommit = False
    with conn.cursor() as cur:
        report = backfill_phase3(cur, str(raw_dir))
        assert report["match_innings"]["inserted"] == 0
        assert report["wicket_fielders"]["inserted"] == 0
        assert report["deliveries"]["updated"] == 0
        assert report["matches"]["updated"] == 0
    conn.commit()

    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute(MIGRATION_007.read_text())
        cur.execute(MIGRATION_008.read_text())
        cur.execute(MIGRATION_009.read_text())
    conn.autocommit = False
    with conn.cursor() as cur:
        backfill_wicket_identity(cur, raw_dir)
    conn.commit()
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute(MIGRATION_010.read_text())
        cur.execute(MIGRATION_011.read_text())
    conn.close()


def _build_edge_matches():
    """Two synthetic matches exercising every batting, bowling, fielding, and maiden edge case."""
    reg = {
        "Bat1": "p_b1", "Bat2": "p_b2", "Bat3": "p_b3", "Bat4": "p_b4", "Bat5": "p_b5",
        "Bat6": "p_b6", "Bat7": "p_b7", "Bat8": "p_b8",
        "Bowl1": "p_w1", "Bowl2": "p_w2", "Bowl3": "p_w3", "Bowl4": "p_w4",
        "Keep1": "p_k1", "SubOnly": "p_sub", "Umpire": "p_ump",
    }
    team_a = ["Bat1", "Bat2", "Bat3", "Bat4", "Bat5", "Bat6", "Bat7", "Bat8"]
    team_b = ["Bowl1", "Bowl2", "Bowl3", "Bowl4", "Keep1"]

    # Match 1001:
    #   Inn 1 (A bats):
    #     Ov 0 (Bowl1): maiden with 1 legbye (dot_balls=6, strict_dot_balls=5, maidens=1)
    #     Ov 1 (Bowl2): 4 wickets -> 4w haul; includes c&b, sub catch, stumping, primary catch
    #     Ov 2 (Bowl3 miscounted, 0 bowler runs): NOT a maiden; reported as zero_run_miscounted_overs!
    #     Ov 3 (Bowl1 3 balls then Bowl4 3 balls = mid-over swap, 0 runs): NOT a maiden!
    #     Ov 4 (Bowl4): noball+four (boundary_pct denom = legal+noballs = 4+1 = 5), noball+byes, penalty+wide
    #       plus Bat1 retired hurt at 0 runs then returns later, Bat4+Bat5 ambiguous simultaneous entry!
    #     Ov 5 (Bowl2 1 wide only in SO excluded; run out 0, 1, 2 [mixed primary+sub], 3 fielders)
    m1 = {
        "info": {
            "dates": ["2026-04-01"], "teams": ["A", "B"], "season": "2026", "overs": 20,
            "outcome": {"winner": "A", "by": {"runs": 10}},
            "players": {"A": team_a, "B": team_b},
            "registry": {"people": reg},
        },
        "innings": [
            {
                "team": "A",
                "miscounted_overs": {"2": {"balls": 5}},
                "overs": [
                    {
                        "over": 0,
                        "deliveries": [
                            _ball("0.1", "Bat1", "Bat2", "Bowl1"),
                            _ball("0.2", "Bat1", "Bat2", "Bowl1"),
                            _ball("0.3", "Bat1", "Bat2", "Bowl1"),
                            _ball("0.4", "Bat1", "Bat2", "Bowl1"),
                            _ball("0.5", "Bat1", "Bat2", "Bowl1", extras={"legbyes": 1}),
                            _ball("0.6", "Bat2", "Bat1", "Bowl1"),
                        ],
                    },
                    {
                        "over": 1,
                        "deliveries": [
                            _ball("1.1", "Bat1", "Bat2", "Bowl2",
                                  wickets=[{"player_out": "Bat1", "kind": "retired hurt"}]),
                            _ball("1.2", "Bat3", "Bat2", "Bowl2",
                                  wickets=[{"player_out": "Bat3", "kind": "caught and bowled"}]),
                            _ball("1.3", "Bat4", "Bat5", "Bowl2",  # simultaneous Bat4+Bat5!
                                  wickets=[{"player_out": "Bat4", "kind": "caught",
                                            "fielders": [{"name": "SubOnly", "substitute": True}]}]),
                            _ball("1.4", "Bat6", "Bat5", "Bowl2",
                                  wickets=[{"player_out": "Bat6", "kind": "stumped",
                                            "fielders": [{"name": "Keep1"}]}]),
                            _ball("1.5", "Bat7", "Bat5", "Bowl2",
                                  wickets=[{"player_out": "Bat7", "kind": "caught",
                                            "fielders": [{"name": "Bowl1"}]}]),
                            _ball("1.6", "Bat1", "Bat5", "Bowl2", runs=4, non_boundary=True),  # Bat1 returns!
                        ],
                    },
                    {
                        "over": 2,
                        "deliveries": [
                            _ball("2.1", "Bat1", "Bat5", "Bowl3"),
                            _ball("2.2", "Bat1", "Bat5", "Bowl3"),
                            _ball("2.3", "Bat1", "Bat5", "Bowl3"),
                            _ball("2.4", "Bat1", "Bat5", "Bowl3"),
                            _ball("2.5", "Bat1", "Bat5", "Bowl3"),
                        ],
                    },
                    {
                        "over": 3,
                        "deliveries": [
                            _ball("3.1", "Bat1", "Bat5", "Bowl1"),
                            _ball("3.2", "Bat1", "Bat5", "Bowl1"),
                            _ball("3.3", "Bat1", "Bat5", "Bowl1"),
                            _ball("3.4", "Bat1", "Bat5", "Bowl4"),
                            _ball("3.5", "Bat1", "Bat5", "Bowl4"),
                            _ball("3.6", "Bat1", "Bat5", "Bowl4"),
                        ],
                    },
                    {
                        "over": 4,
                        "deliveries": [
                            _ball("4.1", "Bat1", "Bat5", "Bowl4", runs=4, extras={"noballs": 1}),  # 4 off nb!
                            _ball("4.1", "Bat1", "Bat5", "Bowl4", extras={"noballs": 1, "byes": 3}),
                            _ball("4.1", "Bat1", "Bat5", "Bowl4", extras={"penalty": 5, "wides": 2}),
                            _ball("4.1", "Bat1", "Bat5", "Bowl4", runs=6),
                            _ball("4.2", "Bat1", "Bat5", "Bowl4",
                                  wickets=[{"player_out": "Bat5", "kind": "run out"}]),  # unattributed (0)
                            _ball("4.3", "Bat1", "Bat8", "Bowl4",
                                  wickets=[{"player_out": "Bat8", "kind": "run out",
                                            "fielders": [{"name": "SubOnly", "substitute": True}]}]),  # solo sub
                            _ball("4.4", "Bat1", "Bat2", "Bowl4",
                                  wickets=[{"player_out": "Bat2", "kind": "run out",
                                            "fielders": [{"name": "Bowl1"}, {"name": "SubOnly", "substitute": True}]}]),
                            _ball("4.5", "Bat1", "Bat1", "Bowl4") if False else
                            _ball("4.5", "Bat1", "Bat2", "Bowl4",
                                  wickets=[{"player_out": "Bat1", "kind": "run out",
                                            "fielders": [{"name": "Keep1"}, {"name": "Bowl2"}, {"name": "Bowl3"}]}]),
                        ],
                    },
                ],
            },
            {
                "team": "B",
                "target": {"overs": 20, "runs": 20},
                "overs": [
                    {"over": 0, "deliveries": [_ball("0.1", "Bowl1", "Bowl2", "Bat1", extras={"wides": 1})]},
                ],
            },
            {
                "team": "A", "super_over": True,
                "overs": [{"over": 0, "deliveries": [
                    _ball("0.1", "Bat1", "Bat2", "Bowl2", runs=6,
                          wickets=[{"player_out": "Bat1", "kind": "caught", "fielders": [{"name": "SubOnly", "substitute": True}]}])
                ]}],
            },
        ],
    }

    # Match 1002: Bowl2 takes 5 wickets (5w+ haul, NOT counted in 4w!); Bat1 scores 10 (out) tying M1 10* -> HS not out!
    m2 = {
        "info": {
            "dates": ["2026-04-02"], "teams": ["A", "B"], "season": "2026", "overs": 20,
            "outcome": {"winner": "B", "by": {"runs": 5}},
            "players": {"A": team_a, "B": team_b},
            "registry": {"people": reg},
        },
        "innings": [
            {
                "team": "A",
                "overs": [
                    {
                        "over": 0,
                        "deliveries": [
                            _ball("0.1", "Bat1", "Bat2", "Bowl2", runs=10 if False else 6),
                            _ball("0.2", "Bat1", "Bat2", "Bowl2", runs=4,
                                  wickets=[{"player_out": "Bat1", "kind": "bowled"}]),  # 10 out (ties 10* wait: M1 Bat1 = 14)
                            _ball("0.3", "Bat3", "Bat2", "Bowl2", wickets=[{"player_out": "Bat3", "kind": "bowled"}]),
                            _ball("0.4", "Bat4", "Bat2", "Bowl2", wickets=[{"player_out": "Bat4", "kind": "bowled"}]),
                            _ball("0.5", "Bat5", "Bat2", "Bowl2", wickets=[{"player_out": "Bat5", "kind": "bowled"}]),
                            _ball("0.6", "Bat6", "Bat2", "Bowl2", wickets=[{"player_out": "Bat6", "kind": "bowled"}]),
                        ],
                    }
                ],
            }
        ],
    }
    # Make Bat1 score 14 in Match 1002 (NOT OUT via Bat2 bowled? No, Bat1 out for 14 in M1 so tie = 14 out & 14 not out!)
    m2["innings"][0]["overs"][0]["deliveries"][0] = _ball("0.1", "Bat1", "Bat2", "Bowl2", runs=6)
    m2["innings"][0]["overs"][0]["deliveries"][1] = _ball("0.2", "Bat1", "Bat2", "Bowl2", runs=4)
    m2["innings"][0]["overs"][0]["deliveries"][2] = _ball("0.3", "Bat1", "Bat2", "Bowl2", runs=4)
    m2["innings"][0]["overs"][0]["deliveries"][3] = _ball("0.4", "Bat3", "Bat1", "Bowl2", wickets=[{"player_out": "Bat3", "kind": "bowled"}])
    m2["innings"][0]["overs"][0]["deliveries"][4] = _ball("0.5", "Bat4", "Bat1", "Bowl2", wickets=[{"player_out": "Bat4", "kind": "bowled"}])
    m2["innings"][0]["overs"][0]["deliveries"][5] = _ball("0.6", "Bat5", "Bat1", "Bowl2", wickets=[{"player_out": "Bat5", "kind": "bowled"}])
    m2["innings"][0]["overs"].append({
        "over": 1,
        "deliveries": [
            _ball("1.1", "Bat6", "Bat1", "Bowl2", wickets=[{"player_out": "Bat6", "kind": "bowled"}]),
            _ball("1.2", "Bat7", "Bat1", "Bowl2", wickets=[{"player_out": "Bat7", "kind": "bowled"}]),
        ],
    })
    return {1001: m1, 1002: m2}


def test_007_rerun_rejects_mutated_constraint_and_extra_constraint(tmp_path):
    url = recreate("cricketiq_phase3_007_test")
    raw_dir = tmp_path / "raw"
    csv_dir = tmp_path / "csv"
    raw_dir.mkdir()
    csv_dir.mkdir()
    matches_map = _build_edge_matches()
    for mid, data in matches_map.items():
        (raw_dir / f"{mid}.json").write_text(json.dumps(data), encoding="utf-8")
    extract_players(str(raw_dir), str(csv_dir / "players.csv"))
    extract_matches(str(raw_dir), str(csv_dir / "matches.csv"), str(csv_dir / "match_innings.csv"))
    extract_deliveries(str(raw_dir), str(csv_dir / "deliveries.csv"))
    extract_wickets(str(raw_dir), str(csv_dir / "wickets.csv"), str(csv_dir / "wicket_fielders.csv"))
    extract_extras_breakdown(str(raw_dir), str(csv_dir / "extras_breakdown.csv"))
    _load_synthetic_csv_and_backfill(url, raw_dir, csv_dir, matches_map)

    conn = psycopg2.connect(url)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            # Mutate constraint expression while keeping identical count & convalidated=true.
            cur.execute("ALTER TABLE player_bowling_match_stats DROP CONSTRAINT pbms_innings_number_check")
            cur.execute("ALTER TABLE player_bowling_match_stats ADD CONSTRAINT pbms_innings_number_check CHECK (innings_number IN (1, 2, 3))")
            with pytest.raises(psycopg2.errors.RaiseException, match="incompatible"):
                cur.execute(MIGRATION_007.read_text())
            cur.execute("ROLLBACK")

            # Restore pbms_innings_number_check and add an unexpected extra CHECK constraint.
            cur.execute("ALTER TABLE player_bowling_match_stats DROP CONSTRAINT pbms_innings_number_check")
            cur.execute("ALTER TABLE player_bowling_match_stats ADD CONSTRAINT pbms_innings_number_check CHECK (innings_number IN (1, 2))")
            cur.execute("ALTER TABLE player_fielding_career_stats ADD CONSTRAINT rogue_check CHECK (catches_total >= 0)")
            with pytest.raises(psycopg2.errors.RaiseException, match="unexpected constraint count"):
                cur.execute(MIGRATION_007.read_text())
            cur.execute("ROLLBACK")

            # Clean rerun succeeds after removing rogue constraint.
            cur.execute("ALTER TABLE player_fielding_career_stats DROP CONSTRAINT rogue_check")
            cur.execute(MIGRATION_007.read_text())
    finally:
        conn.close()


def test_extract_extras_breakdown_fails_loudly_and_preserves_output(tmp_path):
    raw_dir = tmp_path / "raw"
    out_csv = tmp_path / "extras_breakdown.csv"
    raw_dir.mkdir()
    matches_map = _build_edge_matches()
    (raw_dir / "1001.json").write_text(json.dumps(matches_map[1001]), encoding="utf-8")
    res = extract_extras_breakdown(str(raw_dir), str(out_csv))
    assert res["rows"] > 0
    valid_bytes = out_csv.read_bytes()

    (raw_dir / "9999.json").write_text("{invalid json", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        extract_extras_breakdown(str(raw_dir), str(out_csv))
    assert out_csv.read_bytes() == valid_bytes


def test_full_phase3_stats_pipeline_edge_cases_idempotency_and_rollback(tmp_path):
    url = recreate("cricketiq_phase3_pipe_test")
    raw_dir = tmp_path / "raw"
    csv_dir = tmp_path / "csv"
    raw_dir.mkdir()
    csv_dir.mkdir()
    matches_map = _build_edge_matches()
    for mid, data in matches_map.items():
        (raw_dir / f"{mid}.json").write_text(json.dumps(data), encoding="utf-8")
    extract_players(str(raw_dir), str(csv_dir / "players.csv"))
    extract_matches(str(raw_dir), str(csv_dir / "matches.csv"), str(csv_dir / "match_innings.csv"))
    extract_deliveries(str(raw_dir), str(csv_dir / "deliveries.csv"))
    extract_wickets(str(raw_dir), str(csv_dir / "wickets.csv"), str(csv_dir / "wicket_fielders.csv"))
    extract_extras_breakdown(str(raw_dir), str(csv_dir / "extras_breakdown.csv"))
    _load_synthetic_csv_and_backfill(url, raw_dir, csv_dir, matches_map)

    conn = psycopg2.connect(url)
    try:
        # 1. Dry-run rolls back cleanly (tables stay empty)
        with conn.cursor() as cur:
            dry = stats_pipeline.rebuild(cur)
            assert dry["zero_run_miscounted_overs"] == 1
        conn.rollback()
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM player_bowling_career_stats")
            assert cur.fetchone()[0] == 0
        conn.rollback()

        # 2. Apply & verify all edge cases
        with conn.cursor() as cur:
            stats_pipeline.rebuild(cur)
            conn.commit()

        with conn.cursor() as cur:
            first_snap = _all_snapshot(cur)

            # Batting positions: Bat1 returns after retired hurt -> stays #1; Bat4+Bat5 ambiguous_simultaneous
            cur.execute(
                "SELECT player_id, batting_position, batting_position_basis, is_shortened_innings "
                "FROM player_match_stats WHERE match_id = 1001 ORDER BY batting_position"
            )
            bp_map = {r[0]: r[1:] for r in cur.fetchall()}
            assert bp_map["p_b1"][:2] == (1, "opening_striker")
            assert bp_map["p_b2"][:2] == (2, "opening_non_striker")
            assert bp_map["p_b4"][1] == "ambiguous_simultaneous"
            assert bp_map["p_b5"][1] == "ambiguous_simultaneous"
            assert bp_map["p_b1"][2] is True

            # Tied HS: Bat1 scored 14 (out) in 1001 and 14 (not out) in 1002 -> highest_score_not_out = True!
            cur.execute("SELECT highest_score, highest_score_not_out FROM player_career_stats WHERE player_id = 'p_b1'")
            assert cur.fetchone() == (14, True)

            # Bowling match stats:
            # Bowl1: maiden with 1 legbye (6 legal, 0 bowler runs, 6 dots, 5 strict dots, 1 maiden) + 3 balls in ov 3 swap (0 maiden)
            cur.execute(
                "SELECT legal_balls, runs_conceded, maidens, dot_balls, strict_dot_balls "
                "FROM player_bowling_match_stats WHERE match_id = 1001 AND player_id = 'p_w1'"
            )
            assert cur.fetchone() == (9, 0, 1, 9, 8)

            # Bowl3 (miscounted 0-run over): NOT a maiden!
            cur.execute(
                "SELECT legal_balls, runs_conceded, maidens FROM player_bowling_match_stats "
                "WHERE match_id = 1001 AND player_id = 'p_w3'"
            )
            assert cur.fetchone() == (5, 0, 0)

            # Bowl4: 3 legal balls ov3 + 5 legal ov4 = 8 legal, 2 noballs, 1 wide (penalty+wide = 2 bowler runs, NOT 7!)
            # runs_conceded = 5 (nb+4) + 1 (nb+byes) + 2 (pen+wide) + 6 = 14; denom for boundary % = 8 + 2 = 10; boundaries = 2 -> 20.00%
            cur.execute(
                "SELECT legal_balls, total_deliveries, runs_conceded, noballs_balls, wides_balls, wides_runs, "
                "fours_conceded, sixes_conceded, boundary_ball_pct_conceded::float "
                "FROM player_bowling_career_stats WHERE player_id = 'p_w4'"
            )
            assert cur.fetchone() == (8, 11, 14, 2, 1, 2, 1, 1, 20.0)

            # Bat1 (1 wide only): 0 legal balls, NULL economy/average/strike_rate/boundary_pct
            cur.execute(
                "SELECT legal_balls, economy, average, strike_rate, boundary_ball_pct_conceded "
                "FROM player_bowling_career_stats WHERE player_id = 'p_b1'"
            )
            assert cur.fetchone() == (0, None, None, None, None)

            # Bowl2: 4w in match 1001 + 5w in match 1002 -> four_wicket_hauls=1, five_wicket_hauls=1, best=5/14
            cur.execute(
                "SELECT matches_bowled, wickets, four_wicket_hauls, five_wicket_hauls, best_wickets, best_runs_conceded, best_match_id "
                "FROM player_bowling_career_stats WHERE player_id = 'p_w2'"
            )
            assert cur.fetchone() == (2, 9, 1, 1, 5, 14, 1002)

            # Fielding: SubOnly (not in match_squads!) IS in fielding stats; SO catch excluded!
            cur.execute(
                "SELECT catches_primary, catches_substitute, catches_cnb, stumpings_total, "
                "run_outs_solo_substitute, run_outs_assisted_substitute, involvements_total "
                "FROM player_fielding_career_stats WHERE player_id = 'p_sub'"
            )
            assert cur.fetchone() == (0, 1, 0, 0, 1, 1, 3)
            cur.execute("SELECT COUNT(*) FROM player_career_stats WHERE player_id = 'p_sub'")
            assert cur.fetchone()[0] == 0
            cur.execute("SELECT COUNT(*) FROM player_bowling_career_stats WHERE player_id = 'p_sub'")
            assert cur.fetchone()[0] == 0
            # Officials-only ID excluded from all 3 career tables
            for tbl in ("player_career_stats", "player_bowling_career_stats", "player_fielding_career_stats"):
                cur.execute(f"SELECT COUNT(*) FROM {tbl} WHERE player_id = 'p_ump'")
                assert cur.fetchone()[0] == 0
            # C&B attributed once to Bowl2
            cur.execute(
                "SELECT catches_primary, catches_cnb, catches_total FROM player_fielding_career_stats WHERE player_id = 'p_w2'"
            )
            assert cur.fetchone() == (0, 1, 1)

            # Legacy INSERT missing required extras fails explicitly (no DEFAULT 0!)
            with pytest.raises(psycopg2.errors.NotNullViolation):
                cur.execute(
                    "INSERT INTO deliveries (match_id, innings_number, batting_team, over_number, ball_number, "
                    "batter, non_striker, bowler, delivery_seq) VALUES (1001, 1, 'A', 99, 1, 'Bat1', 'Bat2', 'Bowl1', 999)"
                )
            conn.rollback()

        # 3. Rerun determinism (identical contents excluding last_updated)
        with conn.cursor() as cur:
            stats_pipeline.rebuild(cur)
            conn.commit()
        with conn.cursor() as cur:
            assert _all_snapshot(cur) == first_snap
            conn.rollback()

        # 4. Injected mid-pipeline failure rolls back atomically across ALL 6 tables
        with conn.cursor() as cur:
            monkey = stats_pipeline.RECONCILIATIONS.copy()
            stats_pipeline.RECONCILIATIONS["forced_abort"] = ("SELECT 1", "SELECT 2")
            try:
                with pytest.raises(stats_pipeline.ReconciliationError, match="forced_abort"):
                    stats_pipeline.rebuild(cur)
                conn.rollback()
            finally:
                stats_pipeline.RECONCILIATIONS.clear()
                stats_pipeline.RECONCILIATIONS.update(monkey)
        with conn.cursor() as cur:
            assert _all_snapshot(cur) == first_snap
            conn.rollback()
    finally:
        conn.close()


def test_golden_duck_after_repeated_label_wide_stays_first_seen_batter(tmp_path):
    """Regression for IPL matches 733979, 829775, 1136574: a wide sharing ball_number
    immediately before a golden-duck wicket ball must not label the batter dismissed_only.
    """
    url = recreate("cricketiq_phase3_gduck_test")
    raw_dir = tmp_path / "raw"
    csv_dir = tmp_path / "csv"
    raw_dir.mkdir()
    csv_dir.mkdir()
    reg = {"Op1": "p1", "Op2": "p2", "Duck": "p3", "Bowler": "p4"}
    match_data = {
        "info": {
            "dates": ["2026-04-10"], "teams": ["A", "B"], "season": "2026", "overs": 20,
            "outcome": {"winner": "B", "by": {"runs": 1}},
            "players": {"A": ["Op1", "Op2", "Duck"], "B": ["Bowler"]},
            "registry": {"people": reg},
        },
        "innings": [
            {
                "team": "A",
                "overs": [
                    {
                        "over": 0,
                        "deliveries": [
                            _ball("0.1", "Op1", "Op2", "Bowler",
                                  wickets=[{"player_out": "Op1", "kind": "bowled"}]),
                            _ball("0.2", "Duck", "Op2", "Bowler", extras={"wides": 1}),
                            _ball("0.2", "Duck", "Op2", "Bowler",
                                  wickets=[{"player_out": "Duck", "kind": "bowled"}]),
                        ],
                    }
                ],
            }
        ],
    }
    (raw_dir / "2001.json").write_text(json.dumps(match_data), encoding="utf-8")
    extract_players(str(raw_dir), str(csv_dir / "players.csv"))
    extract_matches(str(raw_dir), str(csv_dir / "matches.csv"), str(csv_dir / "match_innings.csv"))
    extract_deliveries(str(raw_dir), str(csv_dir / "deliveries.csv"))
    extract_wickets(str(raw_dir), str(csv_dir / "wickets.csv"), str(csv_dir / "wicket_fielders.csv"))
    extract_extras_breakdown(str(raw_dir), str(csv_dir / "extras_breakdown.csv"))
    _load_synthetic_csv_and_backfill(url, raw_dir, csv_dir, {2001: match_data})

    conn = psycopg2.connect(url)
    try:
        with conn.cursor() as cur:
            stats_pipeline.rebuild(cur)
            cur.execute(
                'SELECT runs, balls_faced, "out", batting_position, batting_position_basis '
                "FROM player_match_stats WHERE match_id = 2001 AND player_id = 'p3'"
            )
            assert cur.fetchone() == (0, 1, True, 3, "first_seen_batter")
        conn.rollback()
    finally:
        conn.close()


def test_stale_csv_missing_phase3_columns_raises_actionable_error():
    from conftest import _validate_csv_header

    with pytest.raises(ValueError, match="extract_deliveries.py"):
        _validate_csv_header("deliveries", ["Match ID", "Wides", "Delivery Sequence"], 18)
    with pytest.raises(ValueError, match="extract_matches.py"):
        _validate_csv_header("matches", ["Match ID", "Team 1", "Match Date"], 14)
