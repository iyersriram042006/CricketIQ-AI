"""Synthetic edge-case, migration 006-008, backfill, and ingestion tests.

Runs strictly against newly created disposable local databases ending in _test.
"""
import csv
import json
import sys
from pathlib import Path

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
    create_baseline,
    recreate,
)

for folder in ("scripts", "scripts/Extraction", "scripts/Migration"):
    p = str(BACKEND / folder)
    if p not in sys.path:
        sys.path.insert(0, p)

from backfill_phase3_from_raw import backfill_phase3  # noqa: E402
from cricsheet import (  # noqa: E402
    classify_match_outcome,
    extract_innings_metadata,
    load_match_json,
    parse_target_overs,
    resolve_powerplay_bounds,
    validate_delivery_extras,
)
from extract_deliveries import extract_deliveries  # noqa: E402
from extract_matches import extract_matches  # noqa: E402
from extract_players import extract_players  # noqa: E402
from extract_powerplays import extract_powerplays  # noqa: E402
from extract_wickets import extract_wickets  # noqa: E402


def _make_over(over_num, deliveries):
    return {"over": over_num, "deliveries": deliveries}


def _make_ball(label, batter="A", non_striker="B", bowler="X", bat_runs=0, extras=None, wickets=None):
    ex_total = sum((extras or {}).values())
    b = {
        "actual_delivery": label,
        "batter": batter,
        "non_striker": non_striker,
        "bowler": bowler,
        "runs": {"batter": bat_runs, "extras": ex_total, "total": bat_runs + ex_total},
    }
    if extras:
        b["extras"] = extras
    if wickets:
        b["wickets"] = wickets
    return b


def _full_over(over_num, extras_at=None, extra_count=0):
    balls = []
    for i in range(1, 7):
        if extras_at == i:
            for _ in range(extra_count):
                balls.append(_make_ball(f"{over_num}.{i}", extras={"wides": 1}))
        balls.append(_make_ball(f"{over_num}.{i}"))
    return _make_over(over_num, balls)


def _setup_post_005_db(db_name="cricketiq_phase3_mig_test"):
    url = recreate(db_name)
    conn = psycopg2.connect(url)
    conn.autocommit = True
    with conn.cursor() as cur:
        create_baseline(cur)
        for mig in (MIGRATION, MIGRATION_002, MIGRATION_003, MIGRATION_004, MIGRATION_005):
            cur.execute(mig.read_text())
    return conn, url


def _seed_single_match(cur, raw_dir, match_id, data):
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / f"{match_id}.json").write_text(json.dumps(data), encoding="utf-8")
    info = data["info"]
    reg = info["registry"]["people"]
    out = info["outcome"]
    winner = out.get("winner") or out.get("eliminator") or "No Result"
    cur.execute(
        "INSERT INTO matches (match_id, team_1, team_2, season, match_winner, match_date) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (match_id, info["teams"][0], info["teams"][1], info["season"], winner, info["dates"][0]),
    )
    players = {}
    for team, names in info["players"].items():
        for name in names:
            players[reg[name]] = name
            cur.execute(
                "INSERT INTO match_squads (match_id, team_name, player_id, player_name) VALUES (%s,%s,%s,%s)",
                (match_id, team, reg[name], name),
            )
    for inn in data["innings"]:
        for ov in inn["overs"]:
            for b in ov["deliveries"]:
                for w in b.get("wickets", []):
                    for f in w.get("fielders", []):
                        players.setdefault(reg[f["name"]], f["name"])
    for pid, pname in players.items():
        cur.execute("INSERT INTO players (player_id, player_name) VALUES (%s,%s) ON CONFLICT DO NOTHING", (pid, pname))

    # Fix FK order: players must exist before match_squads if called from scratch
    for inn_num, inn in enumerate(data["innings"], start=1):
        seq = 0
        for ov in inn["overs"]:
            legal = 0
            for b in ov["deliveries"]:
                seq += 1
                lbl = b.get("actual_delivery")
                bnum = int(lbl.split(".")[1]) if lbl else legal + 1
                ex = b.get("extras", {})
                cur.execute(
                    "INSERT INTO deliveries (match_id, innings_number, batting_team, over_number, ball_number, "
                    "batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides, non_boundary, delivery_seq) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        match_id, inn_num, inn["team"], ov["over"], bnum,
                        b["batter"], b["non_striker"], b["bowler"],
                        b["runs"]["batter"], b["runs"]["extras"], b["runs"]["total"],
                        ex.get("wides", 0), bool(b["runs"].get("non_boundary", False)), seq,
                    ),
                )
                for etype, eruns in ex.items():
                    cur.execute(
                        "INSERT INTO extras_breakdown (match_id, innings_number, over_number, ball_number, extra_type, extra_runs) "
                        "VALUES (%s,%s,%s,%s,%s,%s)",
                        (match_id, inn_num, ov["over"], bnum, etype, eruns),
                    )
                for w in b.get("wickets", []):
                    f_str = ", ".join(f["name"] for f in w.get("fielders", []))
                    cur.execute(
                        "INSERT INTO wickets (match_id, innings_number, batting_team, over_number, ball_number, "
                        "batter_out, bowler, fielder, kind_of_wicket) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        (match_id, inn_num, inn["team"], ov["over"], bnum, w["player_out"], b["bowler"], f_str, w["kind"]),
                    )
                if "wides" not in ex and "noballs" not in ex:
                    legal += 1


def _synthetic_match_with_edges():
    """Match containing 5.10-as-5.1 powerplay, sub-only fielder, unattributed run-out,
    noballs+byes, penalty+wides, caught and bowled, and 2-fielder run-out.
    """
    overs_1 = [_full_over(i) for i in range(5)]
    # 10 deliveries in over 5: 6 legal + 4 illegal (1 noballs+byes, 1 penalty+wides, 2 wides)
    over_5_balls = [
        _make_ball("5.1", extras={"noballs": 1, "byes": 3}),
        _make_ball("5.1"),
        _make_ball("5.2", extras={"penalty": 5, "wides": 2},
                   wickets=[{"player_out": "A", "kind": "run out"}]),  # unattributed run out
        _make_ball("5.2", extras={"wides": 1}),
        _make_ball("5.2", extras={"wides": 1}),
        _make_ball("5.2", wickets=[{"player_out": "B", "kind": "caught",
                                    "fielders": [{"name": "SubOnly", "substitute": True}]}]),
        _make_ball("5.3", wickets=[{"player_out": "C", "kind": "caught and bowled"}]),
        _make_ball("5.4", wickets=[{"player_out": "D", "kind": "run out",
                                    "fielders": [{"name": "X"}, {"name": "SubOnly", "substitute": True}]}]),
        _make_ball("5.5"),
        _make_ball("5.6"),
    ]
    overs_1.append(_make_over(5, over_5_balls))
    overs_1.extend(_full_over(i) for i in range(6, 20))
    return {
        "info": {
            "dates": ["2026-05-01"],
            "teams": ["T1", "T2"],
            "season": "2026",
            "overs": 20,
            "outcome": {"winner": "T1", "by": {"runs": 10}},
            "players": {"T1": ["A", "B", "C", "D"], "T2": ["X", "Y"]},
            "registry": {
                "people": {
                    "A": "id_a", "B": "id_b", "C": "id_c", "D": "id_d",
                    "X": "id_x", "Y": "id_y", "SubOnly": "id_sub", "Ump": "id_u",
                }
            },
        },
        "innings": [
            {
                "team": "T1",
                "overs": overs_1,
                "powerplays": [{"from": 0.1, "to": 5.1, "type": "mandatory"}],
            }
        ],
    }


def test_lossless_powerplay_5_10_vs_genuine_5_1_and_ambiguous_reject(tmp_path):
    # Literal 5.1 on a 10-delivery mandatory over 5 of a 20-over innings -> resolved to ball 10.
    p = tmp_path / "m.json"
    p.write_text('{"info":{"overs":20},"innings":[{"powerplays":[{"from":0.1,"to":5.1,"type":"mandatory"}]}]}')
    loaded = load_match_json(p)
    assert loaded["innings"][0]["powerplays"][0]["to"] == "5.1"

    overs_10 = {5: _full_over(5, extras_at=2, extra_count=4)["deliveries"], 6: _full_over(6)["deliveries"]}
    seq_map = {(ov, idx): ov * 100 + idx for ov, ds in overs_10.items() for idx in range(1, len(ds) + 1)}
    pp_res = resolve_powerplay_bounds(
        10, 1, {"from": "0.1", "to": "5.1", "type": "mandatory"},
        {0: _full_over(0)["deliveries"], **overs_10},
        [0, 5, 6],
        {(0, i): i for i in range(1, 7)} | seq_map,
        scheduled_overs=20,
        target_overs_raw=None,
    )
    assert pp_res["pp_to_raw_token"] == "5.1"
    assert pp_res["pp_to_over_num"] == 5
    assert pp_res["pp_to_ball_seq"] == 10
    assert pp_res["pp_to_resolution"] == "expanded_trailing_zero"

    # Genuine 5.1 when innings ends on ball 1 of over 5 (1 delivery) -> exact_token, ball_seq=1.
    pp_short = resolve_powerplay_bounds(
        11, 2, {"from": "0.1", "to": "5.1", "type": "mandatory"},
        {0: _full_over(0)["deliveries"], 5: [_make_ball("5.1")]},
        [0, 5],
        {(0, i): i for i in range(1, 7)} | {(5, 1): 7},
        scheduled_overs=20,
        target_overs_raw="20",
    )
    assert pp_short["pp_to_ball_seq"] == 1
    assert pp_short["pp_to_resolution"] == "exact_token"

    # Ambiguous: 10-delivery over 5 on a reduced 19-over target -> MUST fail loudly!
    with pytest.raises(ValueError, match="ambiguous powerplay to token"):
        resolve_powerplay_bounds(
            12, 2, {"from": "0.1", "to": "5.1", "type": "mandatory"},
            {0: _full_over(0)["deliveries"], **overs_10},
            [0, 5, 6],
            {(0, i): i for i in range(1, 7)} | seq_map,
            scheduled_overs=20,
            target_overs_raw="19",
        )


def test_parse_target_overs_and_extras_validation():
    assert parse_target_overs(1, 2, 20) == ("20", 120)
    assert parse_target_overs(1, 2, "9.2") == ("9.2", 56)
    for bad in ("9.6", "9.10", "0", "-5", 9.2, True):
        with pytest.raises(ValueError):
            parse_target_overs(1, 2, bad)

    assert validate_delivery_extras(
        1, 1, 1, _make_ball("0.1", extras={"noballs": 1, "byes": 3})
    ) == (0, 1, 3, 0, 0)
    bad_ball = _make_ball("0.1", extras={"wides": 1})
    bad_ball["runs"]["extras"] = 2
    with pytest.raises(ValueError, match="extras sum"):
        validate_delivery_extras(1, 1, 1, bad_ball)
    with pytest.raises(ValueError, match="unsupported extras"):
        validate_delivery_extras(1, 1, 1, _make_ball("0.1", extras={"mystery": 1}))


def test_innings_classification_edge_cases():
    # Early successful chase in over 5 (like 336021 inn 2): full_20
    chase_overs = [_full_over(i) for i in range(5)] + [_make_over(5, [_make_ball("5.1"), _make_ball("5.2"), _make_ball("5.3")])]
    meta_chase = extract_innings_metadata(
        1, 2,
        {"team": "T2", "overs": chase_overs, "target": {"overs": 20, "runs": 68},
         "powerplays": [{"from": "0.1", "to": "5.3", "type": "mandatory"}]},
        scheduled_overs=20, outcome_type="winner",
    )
    assert meta_chase["phase_eligibility"] == "full_20"

    # Shortened 19-over D/L chase ending PP partway through over 5 (like 1529293 inn 2): shortened
    dl_overs = [_full_over(i) for i in range(19)]
    meta_dl = extract_innings_metadata(
        2, 2,
        {"team": "T2", "overs": dl_overs, "target": {"overs": 19, "runs": 213},
         "powerplays": [{"from": "0.1", "to": "5.4", "type": "mandatory"}]},
        scheduled_overs=20, outcome_type="winner",
    )
    assert meta_dl["phase_eligibility"] == "shortened"
    assert meta_dl["pp_to_ball_seq"] == 4

    # Full 20-over 1st innings in a no-result match (like 1473481 inn 1): full_20
    full_20 = [_full_over(i) for i in range(20)]
    meta_nr_full = extract_innings_metadata(
        3, 1,
        {"team": "T1", "overs": full_20, "powerplays": [{"from": "0.1", "to": "5.6", "type": "mandatory"}]},
        scheduled_overs=20, outcome_type="no_result",
    )
    assert meta_nr_full["phase_eligibility"] == "full_20"

    # Abandoned incomplete 1st innings in no-result match: abandoned_no_result
    meta_nr_short = extract_innings_metadata(
        4, 1,
        {"team": "T1", "overs": [_full_over(i) for i in range(10)] + [_make_over(10, [_make_ball("10.1")])],
         "powerplays": [{"from": "0.1", "to": "5.6", "type": "mandatory"}]},
        scheduled_overs=20, outcome_type="no_result",
    )
    assert meta_nr_short["phase_eligibility"] == "abandoned_no_result"

    # Natural all-out in 15.2 overs (10 wickets): full_20
    allout_overs = [_full_over(i) for i in range(15)] + [_make_over(15, [_make_ball("15.1"), _make_ball("15.2")])]
    for i in range(10):
        allout_overs[i]["deliveries"][0]["wickets"] = [{"player_out": f"P{i}", "kind": "bowled"}]
    meta_ao = extract_innings_metadata(
        5, 1,
        {"team": "T1", "overs": allout_overs, "powerplays": [{"from": "0.1", "to": "5.6", "type": "mandatory"}]},
        scheduled_overs=20, outcome_type="winner",
    )
    assert meta_ao["is_all_out"] is True
    assert meta_ao["phase_eligibility"] == "full_20"

    # Miscounted over with 5 legal balls inside full 20-over innings (like 335987 inn 1): full_20
    mc_overs = [_full_over(i) for i in range(20)]
    mc_overs[7]["deliveries"] = mc_overs[7]["deliveries"][:5]
    meta_mc = extract_innings_metadata(
        6, 1,
        {"team": "T1", "overs": mc_overs, "miscounted_overs": {"7": {"balls": 5}},
         "powerplays": [{"from": "0.1", "to": "5.6", "type": "mandatory"}]},
        scheduled_overs=20, outcome_type="winner",
    )
    assert meta_mc["completed_legal_balls"] == 119
    assert meta_mc["has_miscounted_overs"] is True
    assert meta_mc["miscounted_over_numbers"] == [7]
    assert meta_mc["phase_eligibility"] == "full_20"

    # Non-boolean super_over flag fails loudly
    with pytest.raises(ValueError, match="non-boolean super_over"):
        extract_innings_metadata(7, 3, {"team": "T1", "overs": [_full_over(0)], "super_over": "yes"}, 20, "tie_eliminator")

    # Unsupported outcome fails loudly
    with pytest.raises(ValueError, match="unsupported outcome"):
        classify_match_outcome(8, {"teams": ["T1", "T2"], "overs": 20, "dates": ["2026-01-01"], "outcome": {"result": "draw"}})


def test_migrations_006_007_008_sequence_backfill_idempotency_and_rollback(tmp_path):
    conn, _url = _setup_post_005_db()
    try:
        conn.autocommit = True
        with conn.cursor() as cur:
            # 008 MUST reject out-of-sequence execution before 007.
            with pytest.raises(psycopg2.errors.RaiseException, match="Prerequisite migration 007"):
                cur.execute(MIGRATION_008.read_text())
            cur.execute("ROLLBACK")

            # Seed players first so FK order holds cleanly.
            data = _synthetic_match_with_edges()
            cur.execute("INSERT INTO players (player_id, player_name) VALUES "
                        "('id_a','A'),('id_b','B'),('id_c','C'),('id_d','D'),"
                        "('id_x','X'),('id_y','Y'),('id_sub','SubOnly')")
            raw_dir = tmp_path / "raw"
            _seed_single_match(cur, raw_dir, 9001, data)

            # Migration 006 + idempotent rerun
            cur.execute(MIGRATION_006.read_text())
            cur.execute(MIGRATION_006.read_text())

            # Transitional safety: extras must be NULL (unknown), NOT 0, and have NO DEFAULT.
            cur.execute("SELECT COUNT(*) FROM deliveries WHERE noballs IS NULL AND byes IS NULL AND legbyes IS NULL AND penalty IS NULL")
            assert cur.fetchone()[0] == 124
            cur.execute(
                "SELECT column_name, column_default FROM information_schema.columns "
                "WHERE table_name = 'deliveries' AND column_name IN ('noballs','byes','legbyes','penalty')"
            )
            assert all(default is None for _name, default in cur.fetchall())

            # Migration 007 MUST abort cleanly before backfill!
            with pytest.raises(psycopg2.errors.RaiseException, match="NULL extras"):
                cur.execute(MIGRATION_007.read_text())
            cur.execute("ROLLBACK")

        # Backfill dry-run rolls back cleanly
        conn.autocommit = False
        with conn.cursor() as cur:
            dry = backfill_phase3(cur, str(raw_dir))
            assert dry["deliveries"]["updated"] == 124
            assert dry["match_innings"]["inserted"] == 1
            assert dry["wicket_fielders"]["inserted"] == 3  # 1 sub catch + 2 run-out fielders (0 for c&b, 0 for unattributed run-out)
            assert dry["unattributed_run_outs"] == 1
            assert dry["substitute_events"] == 2
            assert dry["substitute_only_ids"] == ["id_sub"]
            assert dry["pp_resolutions"] == {"expanded_trailing_zero": 1}
        conn.rollback()

        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM match_innings")
            assert cur.fetchone()[0] == 0
            cur.execute("SELECT COUNT(*) FROM deliveries WHERE noballs IS NOT NULL")
            assert cur.fetchone()[0] == 0
        conn.rollback()

        # Backfill apply + idempotent rerun
        with conn.cursor() as cur:
            applied = backfill_phase3(cur, str(raw_dir))
            assert applied["deliveries"]["updated"] == 124
            conn.commit()
        with conn.cursor() as cur:
            rerun = backfill_phase3(cur, str(raw_dir))
            assert rerun["deliveries"] == {"updated": 0, "unchanged": 124, "conflicting": 0}
            assert rerun["match_innings"] == {"inserted": 0, "unchanged": 1, "conflicting": 0}
            assert rerun["wicket_fielders"] == {"inserted": 0, "unchanged": 3, "conflicting": 0}
            conn.commit()

        # Extra stale normalized record MUST fail backfill loudly
        with conn.cursor() as cur:
            cur.execute("SELECT MIN(wicket_id) FROM wickets")
            min_w = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO wicket_fielders (wicket_id, fielder_seq, fielder_id, fielder_name, is_substitute) "
                "VALUES (%s, 9, 'id_y', 'Y', false)",
                (min_w,),
            )
            with pytest.raises(RuntimeError, match="extra/stale wicket_fielders"):
                backfill_phase3(cur, str(raw_dir))
            conn.rollback()

        # Migration 007 + rerun + verify aggregate tables remain EMPTY
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute(MIGRATION_007.read_text())
            cur.execute(MIGRATION_007.read_text())
            for agg in ("player_bowling_match_stats", "player_bowling_career_stats", "player_fielding_career_stats"):
                cur.execute(f"SELECT COUNT(*) FROM {agg}")
                assert cur.fetchone()[0] == 0

            # Omitting new extras columns on INSERT MUST fail (no DEFAULT 0!)
            with pytest.raises(psycopg2.errors.NotNullViolation):
                cur.execute(
                    "INSERT INTO deliveries (match_id, innings_number, batting_team, over_number, ball_number, "
                    "batter, non_striker, bowler, delivery_seq) VALUES (9001, 1, 'T1', 99, 1, 'A', 'B', 'X', 999)"
                )

            # Migration 008 + idempotent rerun + incompatible index rejection
            cur.execute(MIGRATION_008.read_text())
            cur.execute(MIGRATION_008.read_text())

            # Incompatible pre-existing constraint/table rejected on 007 rerun
            cur.execute("DROP INDEX idx_wicket_fielders_fielder_id")
            cur.execute("CREATE INDEX idx_wicket_fielders_fielder_id ON wicket_fielders (fielder_name)")
            with pytest.raises(psycopg2.errors.RaiseException, match="incompatible definition"):
                cur.execute(MIGRATION_008.read_text())
            cur.execute("ROLLBACK")
    finally:
        conn.close()


def test_updated_extractors_preserve_sub_only_and_fail_loudly(tmp_path):
    raw_dir = tmp_path / "raw"
    out_dir = tmp_path / "out"
    raw_dir.mkdir()
    out_dir.mkdir()
    (raw_dir / "9001.json").write_text(json.dumps(_synthetic_match_with_edges()), encoding="utf-8")

    # Players retains SubOnly, excludes Umpire
    p_csv = out_dir / "players.csv"
    extract_players(str(raw_dir), str(p_csv))
    with p_csv.open() as fh:
        p_ids = {r["Player ID"] for r in csv.DictReader(fh)}
    assert "id_sub" in p_ids
    assert "id_u" not in p_ids

    # Deliveries includes all 5 explicit extras cols
    d_csv = out_dir / "deliveries.csv"
    extract_deliveries(str(raw_dir), str(d_csv))
    with d_csv.open() as fh:
        d_rows = list(csv.DictReader(fh))
    assert len(d_rows) == 124
    assert {"Wides", "Noballs", "Byes", "Legbyes", "Penalty"} <= set(d_rows[0])

    # Wickets emits both wickets.csv and normalized wicket_fielders.csv
    w_csv = out_dir / "wickets.csv"
    wf_csv = out_dir / "wicket_fielders.csv"
    extract_wickets(str(raw_dir), str(w_csv), str(wf_csv))
    with wf_csv.open() as fh:
        wf_rows = list(csv.DictReader(fh))
    assert len(wf_rows) == 3
    assert any(r["Fielder ID"] == "id_sub" and r["Is Substitute"] == "True" for r in wf_rows)

    # Matches emits outcome cols + match_innings.csv with lossless 5.1 -> ball_seq=10
    m_csv = out_dir / "matches.csv"
    mi_csv = out_dir / "match_innings.csv"
    extract_matches(str(raw_dir), str(m_csv), str(mi_csv))
    with mi_csv.open() as fh:
        mi_rows = list(csv.DictReader(fh))
    assert mi_rows[0]["PP To Raw Token"] == "5.1"
    assert mi_rows[0]["PP To Ball Seq"] == "10"
    assert mi_rows[0]["PP To Resolution"] == "expanded_trailing_zero"

    # Powerplays emits integer positions
    pp_csv = out_dir / "powerplays.csv"
    extract_powerplays(str(raw_dir), str(pp_csv))
    with pp_csv.open() as fh:
        pp_rows = list(csv.DictReader(fh))
    assert pp_rows[0]["To Over"] == "5.1"
    assert pp_rows[0]["To Ball Seq"] == "10"

    # Atomic preservation on failure: corrupt raw JSON must not overwrite existing valid CSV
    before = d_csv.read_text()
    (raw_dir / "9002.json").write_text("{broken json", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        extract_deliveries(str(raw_dir), str(d_csv))
    assert d_csv.read_text() == before
