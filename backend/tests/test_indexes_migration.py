"""Regression tests for backend/migrations/005_indexes.sql.

Runs exclusively against a disposable local database ending in _test.
"""
import psycopg2
import pytest

from conftest import (
    MIGRATION,
    MIGRATION_002,
    MIGRATION_003,
    MIGRATION_004,
    MIGRATION_005,
    create_baseline,
    recreate,
)

EXPECTED_INDEXES = {
    "idx_match_squads_player_id": (
        "match_squads",
        "CREATE INDEX idx_match_squads_player_id ON public.match_squads USING btree (player_id)",
    ),
    "idx_player_match_stats_player_match": (
        "player_match_stats",
        "CREATE INDEX idx_player_match_stats_player_match ON public.player_match_stats USING btree (player_id, match_id)",
    ),
    "idx_extras_breakdown_match_id": (
        "extras_breakdown",
        "CREATE INDEX idx_extras_breakdown_match_id ON public.extras_breakdown USING btree (match_id)",
    ),
    "idx_powerplays_match_id": (
        "powerplays",
        "CREATE INDEX idx_powerplays_match_id ON public.powerplays USING btree (match_id)",
    ),
    "idx_matches_date_match_id_desc": (
        "matches",
        "CREATE INDEX idx_matches_date_match_id_desc ON public.matches USING btree (match_date DESC, match_id DESC)",
    ),
    "idx_matches_season": (
        "matches",
        "CREATE INDEX idx_matches_season ON public.matches USING btree (season)",
    ),
}


@pytest.fixture
def post_004_cur():
    conn = psycopg2.connect(recreate("cricketiq_indexes_test"))
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            create_baseline(cur)
            cur.execute(MIGRATION.read_text())
            cur.execute(MIGRATION_002.read_text())
            cur.execute(MIGRATION_003.read_text())
            cur.execute(MIGRATION_004.read_text())

            cur.execute(
                "INSERT INTO matches (match_id, team_1, team_2, season, match_date) VALUES "
                "(1, 'Team A', 'Team B', '2025', '2025-04-01'), "
                "(2, 'Team A', 'Team B', '2026', '2026-04-01')"
            )
            cur.execute(
                "INSERT INTO players (player_id, player_name) VALUES ('p1', 'Alpha'), ('p2', 'Beta')"
            )
            cur.execute(
                "INSERT INTO match_squads (match_id, team_name, player_id, player_name) VALUES "
                "(1, 'Team A', 'p1', 'Alpha'), (2, 'Team B', 'p2', 'Beta')"
            )
            cur.execute(
                "INSERT INTO player_match_stats (match_id, player_id, player_name, runs) VALUES "
                "(1, 'p1', 'Alpha', 30), (2, 'p2', 'Beta', 40)"
            )
            cur.execute(
                "INSERT INTO extras_breakdown "
                "(match_id, innings_number, over_number, ball_number, extra_type, extra_runs) "
                "VALUES (1, 1, 0, 1, 'wides', 1)"
            )
            cur.execute(
                "INSERT INTO powerplays "
                "(match_id, innings_number, from_over, to_over, powerplay_type) "
                "VALUES (1, 1, 0.1, 5.9, 'mandatory')"
            )
            yield cur
    finally:
        conn.close()


def _index_meta(cur):
    names = sorted(EXPECTED_INDEXES)
    cur.execute(
        """
        SELECT ic.relname, ic.oid, tbl.relname, i.indisvalid, i.indisunique, pg_get_indexdef(ic.oid)
        FROM pg_index i
        JOIN pg_class ic ON ic.oid = i.indexrelid
        JOIN pg_class tbl ON tbl.oid = i.indrelid
        JOIN pg_namespace n ON n.oid = tbl.relnamespace
        WHERE n.nspname = 'public' AND ic.relname = ANY(%s)
        ORDER BY ic.relname
        """,
        (names,),
    )
    return {row[0]: row[1:] for row in cur.fetchall()}


def _snapshot_rows(cur):
    tables = {
        "matches": "match_id",
        "match_squads": "match_id, player_id",
        "player_match_stats": "match_id, player_id",
        "extras_breakdown": "extra_id",
        "powerplays": "powerplay_id",
    }
    snap = {}
    for tbl, order in tables.items():
        cur.execute(f"SELECT * FROM {tbl} ORDER BY {order}")
        snap[tbl] = cur.fetchall()
    return snap


def test_creates_all_six_indexes_preserves_rows_and_is_idempotent(post_004_cur):
    cur = post_004_cur
    assert _index_meta(cur) == {}
    rows_before = _snapshot_rows(cur)

    cur.execute(MIGRATION_005.read_text())

    meta_after = _index_meta(cur)
    assert set(meta_after) == set(EXPECTED_INDEXES)
    for name, (expected_table, expected_def) in EXPECTED_INDEXES.items():
        _oid, tbl, is_valid, is_unique, indexdef = meta_after[name]
        assert tbl == expected_table
        assert is_valid is True
        assert is_unique is False
        assert indexdef == expected_def

    assert _snapshot_rows(cur) == rows_before

    # Second run is a clean no-op with identical OIDs for all six indexes.
    cur.execute(MIGRATION_005.read_text())
    assert _index_meta(cur) == meta_after
    assert _snapshot_rows(cur) == rows_before


@pytest.mark.parametrize(
    ("setup_sql", "idx_name"),
    [
        (
            "CREATE INDEX idx_match_squads_player_id ON match_squads (team_name)",
            "idx_match_squads_player_id",
        ),
        (
            "CREATE INDEX idx_player_match_stats_player_match ON player_match_stats (match_id, player_id)",
            "idx_player_match_stats_player_match",
        ),
        (
            "CREATE UNIQUE INDEX idx_extras_breakdown_match_id ON extras_breakdown (match_id)",
            "idx_extras_breakdown_match_id",
        ),
        (
            "CREATE INDEX idx_powerplays_match_id ON extras_breakdown (match_id)",
            "idx_powerplays_match_id",
        ),
        (
            "CREATE INDEX idx_matches_date_match_id_desc ON matches (match_date ASC, match_id ASC)",
            "idx_matches_date_match_id_desc",
        ),
        (
            "CREATE INDEX idx_matches_season ON matches (season) WHERE season IS NOT NULL",
            "idx_matches_season",
        ),
        (
            "CREATE INDEX idx_matches_season ON matches (lower(season))",
            "idx_matches_season",
        ),
    ],
)
def test_aborts_and_rolls_back_atomically_on_incompatible_index(post_004_cur, setup_sql, idx_name):
    cur = post_004_cur
    cur.execute(setup_sql)
    rows_before = _snapshot_rows(cur)
    meta_before = _index_meta(cur)

    with pytest.raises(psycopg2.errors.RaiseException, match=f"Index {idx_name} exists with incompatible definition"):
        cur.execute(MIGRATION_005.read_text())
    cur.execute("ROLLBACK")

    # Atomically rolled back: no extra indexes created and rows unchanged.
    assert _index_meta(cur) == meta_before
    assert _snapshot_rows(cur) == rows_before


def test_explain_confirms_indexes_are_plannable_for_query_patterns(post_004_cur):
    """Force index plans on tiny fixtures solely to verify query-to-index compatibility."""
    cur = post_004_cur
    cur.execute(MIGRATION_005.read_text())
    cur.execute("BEGIN")
    cur.execute("SET LOCAL enable_seqscan = off")
    checks = [
        (
            "EXPLAIN SELECT 1 FROM match_squads WHERE player_id = 'p1'",
            "idx_match_squads_player_id",
        ),
        (
            "EXPLAIN SELECT runs FROM player_match_stats WHERE player_id = 'p1' ORDER BY match_id DESC",
            "idx_player_match_stats_player_match",
        ),
        (
            "EXPLAIN SELECT * FROM extras_breakdown WHERE match_id = 1",
            "idx_extras_breakdown_match_id",
        ),
        (
            "EXPLAIN SELECT * FROM powerplays WHERE match_id = 1 ORDER BY innings_number ASC, from_over ASC, powerplay_id ASC",
            "idx_powerplays_match_id",
        ),
        (
            "EXPLAIN SELECT match_id FROM matches ORDER BY match_date DESC, match_id DESC LIMIT 5",
            "idx_matches_date_match_id_desc",
        ),
        (
            "EXPLAIN SELECT match_id FROM matches WHERE season = '2026'",
            "idx_matches_season",
        ),
    ]
    try:
        for sql, expected_idx in checks:
            cur.execute(sql)
            plan = "\n".join(row[0] for row in cur.fetchall())
            assert expected_idx in plan, f"{expected_idx} not used in plan:\n{plan}"
    finally:
        cur.execute("ROLLBACK")
