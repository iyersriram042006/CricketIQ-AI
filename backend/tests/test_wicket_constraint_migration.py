"""Regression tests for backend/migrations/003_wicket_constraint.sql.

Migration tests run exclusively against a disposable local database ending in _test.
Calculation exclusion tests use the rolled-back fixtures from conftest.py.
"""
import psycopg2
import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

import stats_pipeline
from app.api.analytics.stats import _bowler_table, dashboard
from app.api.player_profile import get_vs_bowler
from app.api.scorecard import scorecard
from app.api.team import get_team_bowlers
from app.db.database import engine
from conftest import MIGRATION, MIGRATION_002, MIGRATION_003, create_baseline, recreate

ALL_13_WICKET_KINDS = (
    "caught",
    "bowled",
    "lbw",
    "run out",
    "stumped",
    "hit wicket",
    "retired hurt",
    "retired out",
    "obstructing the field",
    "caught and bowled",
    "hit the ball twice",
    "timed out",
    "retired not out",
)


@pytest.fixture
def post_002_cur():
    conn = psycopg2.connect(recreate("cricketiq_wicket_test"))
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            create_baseline(cur)
            cur.execute(MIGRATION.read_text())
            cur.execute(MIGRATION_002.read_text())
            cur.execute(
                "INSERT INTO matches (match_id, team_1, team_2) VALUES (1, 'Team A', 'Team B')"
            )
            cur.execute(
                "INSERT INTO wickets "
                "(match_id, innings_number, batting_team, over_number, ball_number, "
                "batter_out, bowler, kind_of_wicket) VALUES "
                "(1, 1, 'Team A', 1, 1, 'Alpha', 'Bowler X', 'bowled'), "
                "(1, 1, 'Team A', 2, 1, 'Beta', 'Bowler X', 'retired hurt')"
            )
            yield cur
    finally:
        conn.close()


def _wicket_check_meta(cur):
    cur.execute(
        """
        SELECT con.oid, con.convalidated, pg_get_constraintdef(con.oid)
        FROM pg_constraint con
        JOIN pg_class c ON c.oid = con.conrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relname = 'wickets'
          AND con.conname = 'wickets_kind_of_wicket_check'
        """
    )
    return cur.fetchone()


def _non_check_constraints(cur):
    cur.execute(
        """
        SELECT con.conname, con.contype, pg_get_constraintdef(con.oid)
        FROM pg_constraint con
        JOIN pg_class c ON c.oid = con.conrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relname = 'wickets'
          AND con.conname <> 'wickets_kind_of_wicket_check'
        ORDER BY con.contype, con.conname
        """
    )
    return cur.fetchall()


def _wicket_rows(cur):
    cur.execute(
        "SELECT wicket_id, match_id, innings_number, batting_team, over_number, "
        "ball_number, batter_out, bowler, fielder, kind_of_wicket "
        "FROM wickets ORDER BY wicket_id"
    )
    return cur.fetchall()


def test_widens_constraint_preserves_rows_constraints_and_is_idempotent(post_002_cur):
    cur = post_002_cur
    rows_before = _wicket_rows(cur)
    other_constraints_before = _non_check_constraints(cur)
    oid_before, validated_before, def_before = _wicket_check_meta(cur)
    assert validated_before is True
    assert "retired not out" not in def_before

    # Before migration 003, 'retired not out' is rejected.
    with pytest.raises(psycopg2.errors.CheckViolation):
        cur.execute(
            "INSERT INTO wickets "
            "(match_id, innings_number, batting_team, over_number, ball_number, "
            "batter_out, bowler, kind_of_wicket) "
            "VALUES (1, 1, 'Team A', 3, 1, 'Gamma', 'Bowler X', 'retired not out')"
        )

    cur.execute(MIGRATION_003.read_text())

    oid_after, validated_after, def_after = _wicket_check_meta(cur)
    assert oid_after != oid_before
    assert validated_after is True
    assert "retired not out" in def_after
    assert _non_check_constraints(cur) == other_constraints_before
    assert _wicket_rows(cur) == rows_before

    # Second run is a clean no-op with the exact same constraint OID.
    cur.execute(MIGRATION_003.read_text())
    assert _wicket_check_meta(cur) == (oid_after, validated_after, def_after)
    assert _non_check_constraints(cur) == other_constraints_before
    assert _wicket_rows(cur) == rows_before


def test_accepts_all_13_wicket_kinds_and_rejects_unknown(post_002_cur):
    cur = post_002_cur
    cur.execute(MIGRATION_003.read_text())

    for idx, kind in enumerate(ALL_13_WICKET_KINDS, start=1):
        cur.execute(
            "INSERT INTO wickets "
            "(match_id, innings_number, batting_team, over_number, ball_number, "
            "batter_out, bowler, kind_of_wicket) "
            "VALUES (1, 1, 'Team A', %s, 1, %s, 'Bowler X', %s)",
            (idx + 3, f"Batter {idx}", kind),
        )

    cur.execute("SELECT DISTINCT kind_of_wicket FROM wickets")
    stored = {row[0] for row in cur.fetchall()}
    assert stored == set(ALL_13_WICKET_KINDS)

    for bad_kind in ("retired_not_out", "mankad", "unknown", "", "CAUGHT"):
        with pytest.raises(psycopg2.errors.CheckViolation):
            cur.execute(
                "INSERT INTO wickets "
                "(match_id, innings_number, batting_team, over_number, ball_number, "
                "batter_out, bowler, kind_of_wicket) "
                "VALUES (1, 1, 'Team A', 19, 1, 'Bad', 'Bowler X', %s)",
                (bad_kind,),
            )


@pytest.mark.parametrize(
    ("setup_sql", "error_fragment"),
    [
        (
            "ALTER TABLE wickets DROP CONSTRAINT wickets_kind_of_wicket_check",
            "wickets_kind_of_wicket_check does not exist",
        ),
        (
            "ALTER TABLE wickets DROP CONSTRAINT wickets_kind_of_wicket_check; "
            "ALTER TABLE wickets ADD CONSTRAINT wickets_kind_of_wicket_check "
            "CHECK (kind_of_wicket IN ('caught', 'bowled', 'retired hurt'))",
            "Unexpected wickets_kind_of_wicket_check values",
        ),
        (
            "ALTER TABLE wickets DROP CONSTRAINT wickets_kind_of_wicket_check; "
            "ALTER TABLE wickets ADD CONSTRAINT wickets_kind_of_wicket_check "
            "CHECK (kind_of_wicket IN ('caught', 'bowled', 'retired hurt', 'extra'))",
            "Unexpected wickets_kind_of_wicket_check values",
        ),
        (
            "ALTER TABLE wickets DROP CONSTRAINT wickets_kind_of_wicket_check; "
            "ALTER TABLE wickets ADD CONSTRAINT wickets_kind_of_wicket_check "
            "CHECK (kind_of_wicket IN ('caught', 'bowled') OR length(kind_of_wicket) > 0)",
            "Unexpected wickets_kind_of_wicket_check definition",
        ),
        (
            "ALTER TABLE wickets DROP CONSTRAINT wickets_kind_of_wicket_check; "
            "ALTER TABLE wickets ADD CONSTRAINT wickets_kind_of_wicket_check "
            "CHECK (kind_of_wicket IN ("
            "'caught', 'bowled', 'lbw', 'run out', 'stumped', 'hit wicket', "
            "'retired hurt', 'retired out', 'obstructing the field', "
            "'caught and bowled', 'hit the ball twice', 'timed out', 'retired not out'"
            ")) NOT VALID",
            "wickets_kind_of_wicket_check is not validated",
        ),
        (
            "ALTER TABLE wickets DROP CONSTRAINT wickets_kind_of_wicket_check; "
            "ALTER TABLE wickets ADD CONSTRAINT wickets_kind_of_wicket_check "
            "CHECK (kind_of_wicket IN ("
            "'caught', 'bowled', 'lbw', 'run out', 'stumped', 'hit wicket', "
            "'retired hurt', 'retired out', 'obstructing the field', "
            "'caught and bowled', 'hit the ball twice', 'timed out'"
            ")) NOT VALID",
            "wickets_kind_of_wicket_check is not validated",
        ),
    ],
)
def test_rejects_unexpected_constraint_definitions_and_rolls_back(post_002_cur, setup_sql, error_fragment):
    cur = post_002_cur
    cur.execute(setup_sql)
    rows_before = _wicket_rows(cur)
    meta_before = _wicket_check_meta(cur)
    other_constraints_before = _non_check_constraints(cur)

    with pytest.raises(psycopg2.errors.RaiseException, match=error_fragment):
        cur.execute(MIGRATION_003.read_text())
    cur.execute("ROLLBACK")

    assert _wicket_check_meta(cur) == meta_before
    assert _non_check_constraints(cur) == other_constraints_before
    assert _wicket_rows(cur) == rows_before


def test_retired_not_out_excluded_from_dismissals_and_bowler_wickets(cur):
    # Verify stats_pipeline treats 'retired not out' identically to 'retired hurt'.
    cur.execute("SELECT wickets FROM (SELECT COUNT(*) AS wickets FROM wickets WHERE kind_of_wicket = 'retired hurt') x")
    assert cur.fetchone()[0] >= 1

    cur.execute("UPDATE wickets SET kind_of_wicket = 'retired not out' WHERE kind_of_wicket = 'retired hurt'")
    stats_pipeline.rebuild(cur)
    cur.execute(
        'SELECT runs, balls_faced, fours, sixes, "out", dismissal_type '
        "FROM player_match_stats WHERE match_id = 1 AND player_id = 'a2'"
    )
    assert cur.fetchone() == (1, 3, 0, 0, False, None)


def test_retired_not_out_excluded_from_api_dismissal_and_bowler_queries(database):
    # Verify API endpoints exclude 'retired not out' using a rolled-back SQLAlchemy transaction.
    with engine.connect() as conn:
        trans = conn.begin()
        db = Session(bind=conn)
        try:
            before_dashboard = dashboard(db=db)
            before_bowlers = _bowler_table(db)
            before_scorecard = scorecard(1, db=db)
            before_vs = get_vs_bowler("a2", bowler="b1", db=db)
            before_team_bowlers = get_team_bowlers("Blues", db=db)
            assert before_vs["dismissals"] == 1
            assert any(r["player_id"] == "b1" and r["wickets"] == 2 for r in before_team_bowlers)

            db.execute(
                text(
                    "INSERT INTO wickets "
                    "(match_id, innings_number, batting_team, over_number, ball_number, "
                    "batter_out, bowler, kind_of_wicket, delivery_seq, wicket_event_seq) "
                    "SELECT 1, 1, 'Reds', 0, 2, 'Bravo', 'Xavier', 'retired not out', "
                    "d.delivery_seq, 2 FROM deliveries d WHERE d.match_id=1 "
                    "AND d.innings_number=1 AND d.over_number=0 AND d.ball_number=2 LIMIT 1"
                )
            )
            db.flush()

            assert dashboard(db=db)["wickets"] == before_dashboard["wickets"]
            assert _bowler_table(db) == before_bowlers
            after_scorecard = scorecard(1, db=db)
            assert after_scorecard["innings"] == before_scorecard["innings"]
            assert any(w["kind_of_wicket"] == "retired not out" for w in after_scorecard["wickets"])
            assert get_vs_bowler("a2", bowler="b1", db=db)["dismissals"] == before_vs["dismissals"]
            assert get_team_bowlers("Blues", db=db) == before_team_bowlers
        finally:
            db.close()
            trans.rollback()
