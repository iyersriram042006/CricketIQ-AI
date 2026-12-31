"""Exact wicket-event identity, multi-event extraction, and safe CSV loading."""

import csv
import json
import sys

import psycopg2
import pytest

from conftest import (
    BACKEND, MIGRATION_009, MIGRATION_010, MIGRATION_011,
    build_database, create_baseline, recreate,
)

sys.path.insert(0, str(BACKEND / "scripts" / "Extraction"))
sys.path.insert(0, str(BACKEND / "scripts" / "Verification"))
from backfill_wicket_identity_from_raw import backfill, validate_target_url
from extract_wickets import FIELDER_HEADERS, WICKET_HEADERS, extract_wickets
from load_wickets_identity_csv import load_identity_csv
from local_readonly import verified_readonly_url


def _event_raw():
    people = {"Alpha": "a1", "Bravo": "a2", "Charlie": "a3", "Xavier": "b1"}
    def ball(label, batter, other, *, extras=None, wickets=None):
        extra = sum((extras or {}).values())
        row = {
            "actual_delivery": label, "batter": batter, "non_striker": other,
            "bowler": "Xavier", "runs": {"batter": 0, "extras": extra, "total": extra},
        }
        if extras:
            row["extras"] = extras
        if wickets:
            row["wickets"] = wickets
        return row
    return {
        "info": {
            "registry": {"people": people},
            "players": {"Reds": ["Alpha", "Bravo", "Charlie"], "Blues": ["Xavier"]},
        },
        "innings": [{"team": "Reds", "overs": [{"over": 0, "deliveries": [
            ball("0.1", "Alpha", "Charlie", extras={"wides": 1}),
            ball("0.1", "Alpha", "Charlie", wickets=[
                {"player_out": "Alpha", "kind": "run out", "fielders": [
                    {"name": "Bravo"}, {"name": "Xavier"}]},
                {"player_out": "Charlie", "kind": "retired out"},
            ]),
            ball("0.2", "Bravo", "Charlie", extras={"noballs": 1}),
            ball("0.2", "Bravo", "Charlie", wickets=[
                {"player_out": "Bravo", "kind": "bowled"}]),
        ]}]}],
    }


@pytest.fixture
def identity_csv(tmp_path):
    raw = tmp_path / "raw"
    out = tmp_path / "out"
    raw.mkdir()
    out.mkdir()
    (raw / "777001.json").write_text(json.dumps(_event_raw()), encoding="utf-8")
    result = extract_wickets(raw, out / "wickets.csv", out / "wicket_fielders.csv")
    assert result == {"files": 1, "wickets": 3, "fielders": 2}
    return out


def _seed_delivery_positions(cur):
    cur.execute(
        "INSERT INTO matches (match_id, team_1, team_2, scheduled_overs, outcome_type) "
        "VALUES (777001, 'Reds', 'Blues', 20, 'no_result')"
    )
    cur.execute(
        "INSERT INTO match_squads (match_id, team_name, player_id, player_name) VALUES "
        "(777001,'Reds','a1','Alpha'),(777001,'Reds','a2','Bravo'),"
        "(777001,'Reds','a3','Charlie'),(777001,'Blues','b1','Xavier')"
    )
    cur.execute(
        "INSERT INTO deliveries (match_id, innings_number, batting_team, over_number, ball_number, "
        "batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides, "
        "noballs, byes, legbyes, penalty, non_boundary, delivery_seq) VALUES "
        "(777001,1,'Reds',0,1,'Alpha','Charlie','Xavier',0,1,1,1,0,0,0,0,FALSE,1),"
        "(777001,1,'Reds',0,1,'Alpha','Charlie','Xavier',0,0,0,0,0,0,0,0,FALSE,2),"
        "(777001,1,'Reds',0,2,'Bravo','Charlie','Xavier',0,1,1,0,1,0,0,0,FALSE,3),"
        "(777001,1,'Reds',0,2,'Bravo','Charlie','Xavier',0,0,0,0,0,0,0,0,FALSE,4)"
    )


def test_extractor_and_identity_csv_loader_multi_event(cur, identity_csv):
    with (identity_csv / "wickets.csv").open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert list(rows[0]) == WICKET_HEADERS
    assert [(r["Delivery Sequence"], r["Wicket Event Sequence"]) for r in rows] == [
        ("2", "1"), ("2", "2"), ("4", "1")
    ]
    with (identity_csv / "wicket_fielders.csv").open(newline="") as handle:
        fielders = list(csv.DictReader(handle))
    assert list(fielders[0]) == FIELDER_HEADERS
    assert [(r["Delivery Sequence"], r["Wicket Event Sequence"], r["Fielder Seq"]) for r in fielders] == [
        ("2", "1", "1"), ("2", "1", "2")
    ]
    _seed_delivery_positions(cur)
    assert load_identity_csv(cur, identity_csv / "wickets.csv", identity_csv / "wicket_fielders.csv") == {
        "wickets": 3, "fielders": 2
    }
    cur.execute("SELECT delivery_seq, wicket_event_seq, kind_of_wicket FROM wickets "
                "WHERE match_id=777001 ORDER BY delivery_seq, wicket_event_seq")
    assert cur.fetchall() == [(2, 1, "run out"), (2, 2, "retired out"), (4, 1, "bowled")]
    cur.execute("SELECT w.delivery_seq, w.wicket_event_seq, wf.fielder_seq FROM wicket_fielders wf "
                "JOIN wickets w ON w.wicket_id=wf.wicket_id WHERE w.match_id=777001 ORDER BY wf.fielder_seq")
    assert cur.fetchall() == [(2, 1, 1), (2, 1, 2)]


def test_identity_csv_rejects_stale_and_conflicting_exports_atomically(cur, identity_csv):
    _seed_delivery_positions(cur)
    wickets = identity_csv / "wickets.csv"
    fielders = identity_csv / "wicket_fielders.csv"
    original = wickets.read_text()
    wickets.write_text(original.replace(",Delivery Sequence,Wicket Event Sequence", "", 1))
    with pytest.raises(ValueError, match="re-run"):
        load_identity_csv(cur, wickets, fielders)
    wickets.write_text(original)
    with wickets.open("a") as handle:
        handle.write(original.splitlines()[1] + "\n")
    with pytest.raises(ValueError, match="Duplicate wicket event identity"):
        load_identity_csv(cur, wickets, fielders)
    wickets.write_text(original)
    with fielders.open() as handle:
        fielder_original = handle.read()
    fielders.write_text(fielder_original.replace(",Delivery Sequence,Wicket Event Sequence", "", 1))
    with pytest.raises(ValueError, match="re-run"):
        load_identity_csv(cur, wickets, fielders)
    fielders.write_text(fielder_original)
    wickets.write_text(original.replace(",4,1\n", ",999,1\n", 1))
    with pytest.raises(ValueError, match="Missing exact delivery reference"):
        load_identity_csv(cur, wickets, fielders)
    cur.execute("SELECT COUNT(*) FROM wickets WHERE match_id=777001")
    assert cur.fetchone()[0] == 0


def test_identity_constraints_reject_invalid_and_duplicate_positions(cur, identity_csv):
    _seed_delivery_positions(cur)
    load_identity_csv(cur, identity_csv / "wickets.csv", identity_csv / "wicket_fielders.csv")
    for seq, event, error in [
        (999, 1, psycopg2.errors.ForeignKeyViolation),
        (2, 1, psycopg2.errors.UniqueViolation),
        (0, 1, psycopg2.errors.CheckViolation),
        (2, 0, psycopg2.errors.CheckViolation),
        (None, 1, psycopg2.errors.NotNullViolation),
    ]:
        cur.execute("SAVEPOINT invalid_event")
        with pytest.raises(error):
            cur.execute(
                "INSERT INTO wickets (match_id, innings_number, batting_team, over_number, ball_number, "
                "batter_out, bowler, kind_of_wicket, delivery_seq, wicket_event_seq) "
                "VALUES (777001,1,'Reds',0,1,'Alpha','Xavier','run out',%s,%s)",
                (seq, event),
            )
        cur.execute("ROLLBACK TO SAVEPOINT invalid_event")
        cur.execute("RELEASE SAVEPOINT invalid_event")


def test_backfill_rerun_is_noop_and_bad_mapping_rolls_back(cur, project, monkeypatch):
    import backfill_wicket_identity_from_raw as module
    before = backfill(cur, project / "data" / "raw")
    assert before["updated"] == 0
    def bad_raw(files):
        deliveries, wickets = module.read_raw_original(files)
        deliveries.pop(next(iter(deliveries)))
        return deliveries, wickets
    module.read_raw_original = module.read_raw
    monkeypatch.setattr(module, "read_raw", bad_raw)
    try:
        with pytest.raises(RuntimeError, match="Delivery coverage mismatch"):
            backfill(cur, project / "data" / "raw")
    finally:
        del module.read_raw_original
    cur.execute("SELECT COUNT(*) FROM wickets WHERE delivery_seq IS NULL")
    assert cur.fetchone()[0] == 0


def test_backfill_refuses_unapproved_targets():
    for url in (
        "postgresql://sriram@localhost:5432/cricketiq_phase3_acceptance",
        "postgresql://sriram@localhost:5432/cricketiq_phase3_clone",
        "postgresql://sriram@localhost:5432/cricketiq_rehearsal_test",
        "postgresql://sriram@neon.example:5432/cricketiq_wicket_identity_rehearsal_3g2b",
        "postgresql://sriram@localhost:5432/cricketiq_wicket_identity_rehearsal_3g2b?sslmode=require",
    ):
        with pytest.raises(ValueError):
            validate_target_url(url)


def test_readonly_verifier_target_allowlist(monkeypatch):
    for name in ("cricketiq_phase3_acceptance", "cricketiq_wicket_identity_rehearsal_3g2b"):
        monkeypatch.setenv("VERIFY_DATABASE_URL", f"postgresql://sriram@localhost:5432/{name}")
        assert "default_transaction_read_only" in verified_readonly_url()
    for name in ("cricketiq_phase3_clone", "cricketiq_rehearsal_test", "cricketiq_phase3_test"):
        monkeypatch.setenv("VERIFY_DATABASE_URL", f"postgresql://sriram@localhost:5432/{name}")
        with pytest.raises(SystemExit):
            verified_readonly_url()


def test_exact_phase_join_at_repeated_wide_noball_powerplay_boundary(database, client):
    """A complete 20-over synthetic innings places a non-striker run-out on a no-ball.

    The wide, no-ball and legal delivery share a label and batter/bowler. The
    powerplay ends on the no-ball, so a latest-candidate heuristic is wrong.
    """
    conn = psycopg2.connect(database)
    conn.autocommit = True
    mid = 777003
    def cleanup():
        with conn.cursor() as cur:
            cur.execute("DELETE FROM wickets WHERE match_id=%s", (mid,))
            cur.execute("DELETE FROM deliveries WHERE match_id=%s", (mid,))
            cur.execute("DELETE FROM match_innings WHERE match_id=%s", (mid,))
            cur.execute("DELETE FROM match_squads WHERE match_id=%s", (mid,))
            cur.execute("DELETE FROM matches WHERE match_id=%s", (mid,))
    cleanup()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO matches (match_id,team_1,team_2,season,scheduled_overs,outcome_type) "
                        "VALUES (%s,'Reds','Blues','2026',20,'no_result')", (mid,))
            cur.execute(
                "INSERT INTO match_squads (match_id,team_name,player_id,player_name) VALUES "
                "(%s,'Reds','a1','Alpha'),(%s,'Reds','a2','Bravo'),"
                "(%s,'Reds','a3','Charlie'),(%s,'Reds','a4','Delta'),"
                "(%s,'Blues','b1','Xavier')", (mid,)*5,
            )
            cur.execute(
                "INSERT INTO match_innings (match_id,innings_number,batting_team,is_super_over,"
                "completed_legal_balls,wickets_fallen,is_all_out,has_miscounted_overs,"
                "miscounted_over_numbers,pp_type,pp_from_raw_token,pp_to_raw_token,"
                "pp_from_over_num,pp_from_ball_seq,pp_to_over_num,pp_to_ball_seq,"
                "pp_to_resolution,phase_eligibility) VALUES "
                "(%s,1,'Reds',FALSE,120,2,FALSE,FALSE,'{}','mandatory','0.1','5.2',"
                "0,1,5,2,'exact_token','full_20')", (mid,),
            )
            rows = []
            sequence = 0
            for over in range(20):
                for ball in range(1, 7):
                    if over == 5 and ball == 1:
                        for wides, noballs in ((1, 0), (0, 1)):
                            sequence += 1
                            rows.append((mid, 1, 'Reds', over, ball, 'Alpha', 'Charlie',
                                         'Xavier', 0, wides+noballs, wides+noballs,
                                         wides, noballs, 0, 0, 0, False, sequence))
                    sequence += 1
                    if sequence <= 33:
                        batter, other = 'Alpha', 'Bravo' if sequence == 33 else 'Charlie'
                    else:
                        batter, other = 'Bravo', 'Delta'
                    rows.append((mid, 1, 'Reds', over, ball, batter, other, 'Xavier',
                                 0, 0, 0, 0, 0, 0, 0, 0, False, sequence))
            cur.executemany(
                "INSERT INTO deliveries (match_id,innings_number,batting_team,over_number,ball_number,"
                "batter,non_striker,bowler,batter_runs,extras_runs,total_runs,wides,noballs,byes,"
                "legbyes,penalty,non_boundary,delivery_seq) VALUES "
                "(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", rows,
            )
            assert sequence == 122
            cur.execute(
                "INSERT INTO wickets (match_id,innings_number,batting_team,over_number,ball_number,"
                "batter_out,bowler,kind_of_wicket,delivery_seq,wicket_event_seq) VALUES "
                "(%s,1,'Reds',5,1,'Charlie','Xavier','run out',32,1),"
                "(%s,1,'Reds',5,1,'Alpha','Xavier','bowled',33,1)", (mid, mid),
            )
        charlie = client.get('/players/a3/batting/phases').json()['phases']
        alpha = client.get('/players/a1/batting/phases').json()['phases']
        xavier = client.get('/players/b1/bowling/phases').json()['phases']
        assert next(p for p in charlie if p['phase'] == 'powerplay')['dismissals'] == 1
        assert next(p for p in alpha if p['phase'] == 'middle')['dismissals'] == 1
        assert next(p for p in xavier if p['phase'] == 'middle')['wickets'] == 1
        assert next(p for p in xavier if p['phase'] == 'powerplay')['wickets'] == 0
    finally:
        cleanup()
        conn.close()


def test_wicket_identity_migration_reruns_and_incompatible_constraint(project, monkeypatch):
    url = build_database(recreate("cricketiq_phase3_mig_test"), project, final_identity=False)
    conn = psycopg2.connect(url)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute("DROP INDEX uq_deliveries_position")
            cur.execute("CREATE UNIQUE INDEX uq_deliveries_position ON deliveries "
                        "(match_id, delivery_seq, innings_number)")
            with pytest.raises(psycopg2.errors.RaiseException, match="uq_deliveries_position"):
                cur.execute(MIGRATION_009.read_text())
            cur.execute("ROLLBACK")
            cur.execute("DROP INDEX uq_deliveries_position")
            cur.execute("CREATE UNIQUE INDEX uq_deliveries_position ON deliveries "
                        "(match_id, innings_number, delivery_seq)")
            cur.execute("ALTER TABLE wickets ADD COLUMN delivery_seq integer")
            with pytest.raises(psycopg2.errors.RaiseException, match="Partially applied"):
                cur.execute(MIGRATION_009.read_text())
            cur.execute("ROLLBACK")
            cur.execute("ALTER TABLE wickets DROP COLUMN delivery_seq")
            cur.execute(MIGRATION_009.read_text())
            conn.autocommit = False
            dry = backfill(cur, project / "data" / "raw")
            assert dry["updated"] > 0
            conn.rollback()
            cur.execute("SELECT COUNT(*) FROM wickets WHERE delivery_seq IS NOT NULL")
            assert cur.fetchone()[0] == 0
            import backfill_wicket_identity_from_raw as module
            original_stage = module.execute_values
            def fail_after_staging(*args, **kwargs):
                original_stage(*args, **kwargs)
                raise RuntimeError("forced backfill failure after staging")
            monkeypatch.setattr(module, "execute_values", fail_after_staging)
            with pytest.raises(RuntimeError, match="forced backfill failure"):
                backfill(cur, project / "data" / "raw")
            conn.rollback()
            monkeypatch.setattr(module, "execute_values", original_stage)
            cur.execute("SELECT COUNT(*) FROM wickets WHERE delivery_seq IS NOT NULL")
            assert cur.fetchone()[0] == 0
            applied = backfill(cur, project / "data" / "raw")
            assert applied["updated"] == dry["updated"]
            conn.commit()
            assert backfill(cur, project / "data" / "raw")["updated"] == 0
            conn.rollback()
            conn.autocommit = True
            for migration in (MIGRATION_010, MIGRATION_011,
                              MIGRATION_009, MIGRATION_010, MIGRATION_011):
                cur.execute(migration.read_text())
            cur.execute("ALTER TABLE wickets DROP CONSTRAINT wickets_event_identity_check")
            cur.execute("ALTER TABLE wickets ADD CONSTRAINT wickets_event_identity_check "
                        "CHECK (delivery_seq > 0 OR wicket_event_seq > 0)")
            with pytest.raises(psycopg2.errors.RaiseException, match="incompatible"):
                cur.execute(MIGRATION_010.read_text())
            conn.rollback()
    finally:
        conn.close()


def test_migration_009_rejects_missing_prerequisites():
    url = recreate("cricketiq_phase3_mig_test")
    conn = psycopg2.connect(url)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            create_baseline(cur)
            with pytest.raises(psycopg2.errors.RaiseException, match="Prerequisite"):
                cur.execute(MIGRATION_009.read_text())
            cur.execute("ROLLBACK")
    finally:
        conn.close()
