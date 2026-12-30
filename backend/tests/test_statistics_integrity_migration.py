"""Regression tests for backend/migrations/004_statistics_integrity.sql.

Migration tests run exclusively against a disposable local database ending in _test.
"""
import psycopg2
import pytest

import stats_pipeline
from conftest import MIGRATION, MIGRATION_002, MIGRATION_003, MIGRATION_004, create_baseline, recreate

EXPECTED_FKS = {
    ("player_match_stats", "player_match_stats_match_id_fkey"): (
        "FOREIGN KEY (match_id) REFERENCES matches(match_id)"
    ),
    ("player_match_stats", "player_match_stats_player_id_fkey"): (
        "FOREIGN KEY (player_id) REFERENCES players(player_id)"
    ),
    ("player_career_stats", "player_career_stats_player_id_fkey"): (
        "FOREIGN KEY (player_id) REFERENCES players(player_id)"
    ),
    ("team_aliases", "team_aliases_canonical_name_fkey"): (
        "FOREIGN KEY (canonical_name) REFERENCES teams(team_name)"
    ),
    ("venue_aliases", "venue_aliases_canonical_name_fkey"): (
        "FOREIGN KEY (canonical_name) REFERENCES venues(venue_name)"
    ),
}

EXPECTED_PS_COLS = [
    ("player_id", "text"),
    ("batter", "text"),
    ("runs", "bigint"),
    ("balls_faced", "bigint"),
    ("fours", "bigint"),
    ("sixes", "bigint"),
    ("strike_rate", "numeric"),
]


@pytest.fixture
def post_003_cur():
    conn = psycopg2.connect(recreate("cricketiq_stats_integrity_test"))
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            for role in ("s_owner", "s_reader"):
                cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,))
                if not cur.fetchone():
                    cur.execute(f"CREATE ROLE {role}")
            create_baseline(cur)
            cur.execute(MIGRATION.read_text())
            cur.execute(MIGRATION_002.read_text())
            cur.execute(MIGRATION_003.read_text())

            cur.execute(
                "INSERT INTO matches (match_id, team_1, team_2, venue, season, match_date) "
                "VALUES (1, 'Team A', 'Team B', 'Old Ground', '2026', '2026-04-01')"
            )
            cur.execute(
                "INSERT INTO teams (team_id, team_name) VALUES (1, 'Team A'), (2, 'Team B')"
            )
            cur.execute(
                "INSERT INTO team_aliases (original_name, canonical_name) "
                "VALUES ('Team A', 'Team A'), ('Old Team B', 'Team B')"
            )
            cur.execute("INSERT INTO venues (venue_id, venue_name) VALUES (1, 'New Ground')")
            cur.execute(
                "INSERT INTO venue_aliases (original_name, canonical_name) "
                "VALUES ('Old Ground', 'New Ground')"
            )
            cur.execute(
                "INSERT INTO players (player_id, player_name) VALUES "
                "('p0000001', 'Alpha'), ('p0000002', 'Beta')"
            )
            cur.execute(
                "INSERT INTO match_squads (match_id, team_name, player_id, player_name) VALUES "
                "(1, 'Team A', 'p0000001', 'Alpha'), (1, 'Team B', 'p0000002', 'Beta')"
            )
            cur.execute(
                "INSERT INTO player_match_stats "
                "(match_id, player_id, player_name, season, venue, opponent, runs, balls_faced, "
                "fours, sixes, \"out\", dismissal_type, strike_rate, dot_balls, singles, doubles, triples) "
                "VALUES "
                "(1, 'p0000001', 'Alpha', '2026', 'Old Ground', 'Team B', 50, 25, 5, 2, true, 'bowled', 200.00, 5, 10, 4, 0), "
                "(1, 'p0000002', 'Beta', '2026', 'Old Ground', 'Team A', 10, 10, 1, 0, false, NULL, 100.00, 4, 6, 0, 0)"
            )
            cur.execute(
                "INSERT INTO player_career_stats "
                "(player_id, player_name, matches, innings, not_outs, runs, balls_faced, highest_score, "
                "average, strike_rate, hundreds, fifties, thirties, ducks, fours, sixes, dot_balls, "
                "singles, doubles, triples, boundary_percentage, balls_per_boundary, runs_per_match, runs_per_innings) "
                "VALUES "
                "('p0000001', 'Alpha', 1, 1, 0, 50, 25, 50, 50.00, 200.00, 0, 1, 0, 0, 5, 2, 5, 10, 4, 0, 28.00, 3.57, 50.00, 50.00)"
            )
            cur.execute("REFRESH MATERIALIZED VIEW player_stats")

            # Attach realistic owner, grants, relation/column/index comments, and a custom index.
            cur.execute("GRANT CREATE, USAGE ON SCHEMA public TO s_owner")
            cur.execute("GRANT SELECT ON player_match_stats, players TO s_owner")
            cur.execute("ALTER MATERIALIZED VIEW player_stats OWNER TO s_owner")
            cur.execute("GRANT SELECT ON player_stats TO s_reader")
            cur.execute("COMMENT ON MATERIALIZED VIEW player_stats IS 'leaderboard view'")
            cur.execute("COMMENT ON COLUMN player_stats.runs IS 'total batter runs'")
            cur.execute("CREATE INDEX idx_player_stats_runs ON player_stats (runs DESC)")
            cur.execute("COMMENT ON INDEX idx_player_stats_runs IS 'runs sort index'")
            yield cur
    finally:
        conn.close()


def _ps_metadata(cur):
    cur.execute(
        """
        SELECT c.oid,
               pg_get_userbyid(c.relowner),
               c.relispopulated,
               obj_description(c.oid, 'pg_class'),
               (SELECT array_agg(concat_ws(':', a.grantee, a.privilege_type, a.is_grantable) ORDER BY 1)
                  FROM aclexplode(c.relacl) a),
               (SELECT array_agg(att.attname || ':' || col_description(c.oid, att.attnum) ORDER BY att.attnum)
                  FROM pg_attribute att
                  WHERE att.attrelid = c.oid AND att.attnum > 0 AND NOT att.attisdropped
                    AND col_description(c.oid, att.attnum) IS NOT NULL),
               (SELECT array_agg(concat_ws('|', idx.relname, pg_get_indexdef(idx.oid), obj_description(idx.oid, 'pg_class'))
                                 ORDER BY idx.relname)
                  FROM pg_index i JOIN pg_class idx ON idx.oid = i.indexrelid
                  WHERE i.indrelid = c.oid)
        FROM pg_class c
        WHERE c.oid = to_regclass('public.player_stats')
        """
    )
    return cur.fetchone()


def _ps_cols(cur):
    cur.execute(
        """
        SELECT attname, format_type(atttypid, atttypmod)
        FROM pg_attribute
        WHERE attrelid = to_regclass('public.player_stats')
          AND attnum > 0 AND NOT attisdropped
        ORDER BY attnum
        """
    )
    return cur.fetchall()


def _pms_id_type(cur):
    cur.execute(
        """
        SELECT format_type(atttypid, atttypmod)
        FROM pg_attribute
        WHERE attrelid = to_regclass('public.player_match_stats')
          AND attname = 'player_id' AND NOT attisdropped
        """
    )
    return cur.fetchone()[0]


def _fk_state(cur):
    cur.execute(
        """
        SELECT c.relname, con.conname, con.convalidated, pg_get_constraintdef(con.oid)
        FROM pg_constraint con
        JOIN pg_class c ON c.oid = con.conrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND con.contype = 'f'
          AND c.relname IN ('player_match_stats', 'player_career_stats', 'team_aliases', 'venue_aliases')
        ORDER BY c.relname, con.conname
        """
    )
    return cur.fetchall()


def _snapshot_rows(cur):
    tables = {
        "player_match_stats": "match_id, player_id",
        "player_career_stats": "player_id",
        "team_aliases": "original_name",
        "venue_aliases": "original_name",
    }
    snap = {}
    for tbl, order in tables.items():
        cur.execute(f"SELECT * FROM {tbl} ORDER BY {order}")
        snap[tbl] = cur.fetchall()
    return snap


def test_widens_player_id_preserves_matview_metadata_rows_fks_and_is_idempotent(post_003_cur):
    cur = post_003_cur
    assert _pms_id_type(cur) == "character varying(20)"
    assert _fk_state(cur) == []

    rows_before = _snapshot_rows(cur)
    cur.execute("SELECT * FROM player_stats ORDER BY player_id")
    ps_rows_before = cur.fetchall()
    meta_before = _ps_metadata(cur)
    assert meta_before[2] is True

    cur.execute(MIGRATION_004.read_text())

    assert _pms_id_type(cur) == "text"
    assert _ps_cols(cur) == EXPECTED_PS_COLS
    meta_after = _ps_metadata(cur)
    assert meta_after[0] != meta_before[0]       # recreated cleanly
    assert meta_after[1:] == meta_before[1:]     # owner, populated, comments, grants, indexes preserved

    # Viewdef no longer relies on the implicit s.player_id::text cast.
    cur.execute("SELECT pg_get_viewdef(to_regclass('public.player_stats'), true)")
    assert "s.player_id::text" not in cur.fetchone()[0]

    # Exact rows and matview results preserved.
    assert _snapshot_rows(cur) == rows_before
    cur.execute("SELECT * FROM player_stats ORDER BY player_id")
    assert cur.fetchall() == ps_rows_before

    # All five single-column foreign keys exist, are validated, and have no cascade.
    fk_map = {(tbl, name): (validated, defn) for tbl, name, validated, defn in _fk_state(cur)}
    assert fk_map == {key: (True, defn) for key, defn in EXPECTED_FKS.items()}

    # Second run is a clean no-op with identical player_stats OID and metadata.
    cur.execute(MIGRATION_004.read_text())
    assert _ps_metadata(cur) == meta_after
    assert _pms_id_type(cur) == "text"
    assert _snapshot_rows(cur) == rows_before
    assert {(tbl, name): (validated, defn) for tbl, name, validated, defn in _fk_state(cur)} == {
        key: (True, defn) for key, defn in EXPECTED_FKS.items()
    }


def test_preserves_unpopulated_matview_and_blocks_default_privilege_widening(post_003_cur):
    cur = post_003_cur
    cur.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO PUBLIC")
    cur.execute("DROP INDEX idx_player_stats_runs")
    cur.execute("ALTER MATERIALIZED VIEW player_stats OWNER TO s_owner")
    cur.execute("REFRESH MATERIALIZED VIEW player_stats WITH NO DATA")
    meta_before = _ps_metadata(cur)
    assert meta_before[2] is False

    cur.execute(MIGRATION_004.read_text())
    meta_after = _ps_metadata(cur)
    assert meta_after[2] is False
    assert meta_after[4] == meta_before[4]       # exact grants, no PUBLIC widening


def test_foreign_keys_reject_orphans_and_do_not_cascade_deletes(post_003_cur):
    cur = post_003_cur
    cur.execute(MIGRATION_004.read_text())

    orphan_inserts = [
        "INSERT INTO player_match_stats (match_id, player_id) VALUES (99999, 'p0000001')",
        "INSERT INTO player_match_stats (match_id, player_id) VALUES (1, 'missing_p')",
        "INSERT INTO player_career_stats (player_id) VALUES ('missing_p')",
        "INSERT INTO team_aliases (original_name, canonical_name) VALUES ('Ghost Raw', 'Ghost Canon')",
        "INSERT INTO venue_aliases (original_name, canonical_name) VALUES ('Ghost Venue', 'Ghost Canon Venue')",
    ]
    for sql in orphan_inserts:
        with pytest.raises(psycopg2.errors.ForeignKeyViolation):
            cur.execute(sql)

    # Confirm default NO ACTION (no cascading delete).
    with pytest.raises(psycopg2.errors.ForeignKeyViolation):
        cur.execute("DELETE FROM players WHERE player_id = 'p0000001'")
    with pytest.raises(psycopg2.errors.ForeignKeyViolation):
        cur.execute("DELETE FROM matches WHERE match_id = 1")
    with pytest.raises(psycopg2.errors.ForeignKeyViolation):
        cur.execute("DELETE FROM teams WHERE team_name = 'Team B'")
    with pytest.raises(psycopg2.errors.ForeignKeyViolation):
        cur.execute("DELETE FROM venues WHERE venue_name = 'New Ground'")


@pytest.mark.parametrize(
    ("setup_sql", "error_fragment"),
    [
        (
            "INSERT INTO player_match_stats (match_id, player_id) VALUES (99999, 'p0000001')",
            "player_match_stats.match_id has 1 orphaned reference",
        ),
        (
            "INSERT INTO player_match_stats (match_id, player_id) VALUES (1, 'missing_p')",
            "player_match_stats.player_id has 1 orphaned reference",
        ),
        (
            "INSERT INTO player_career_stats (player_id) VALUES ('missing_p')",
            "player_career_stats.player_id has 1 orphaned reference",
        ),
        (
            "INSERT INTO team_aliases (original_name, canonical_name) VALUES ('Bad Raw', 'Bad Canon')",
            "team_aliases.canonical_name has 1 orphaned reference",
        ),
        (
            "INSERT INTO venue_aliases (original_name, canonical_name) VALUES ('Bad Raw', 'Bad Canon')",
            "venue_aliases.canonical_name has 1 orphaned reference",
        ),
        (
            "CREATE VIEW dep_on_pms AS SELECT player_id FROM player_match_stats",
            "player_match_stats.player_id has unexpected view/rule dependents",
        ),
        (
            "CREATE VIEW dep_on_ps AS SELECT * FROM player_stats",
            "player_stats has dependent objects",
        ),
        (
            "DROP INDEX uq_player_stats_player",
            "uq_player_stats_player .* missing or incompatible",
        ),
        (
            "ALTER TABLE player_career_stats ADD CONSTRAINT player_career_stats_player_id_fkey "
            "FOREIGN KEY (player_id) REFERENCES players (player_id) ON DELETE CASCADE",
            "Unexpected definition for player_career_stats_player_id_fkey",
        ),
        (
            "ALTER TABLE team_aliases ADD CONSTRAINT custom_ta_fk "
            "FOREIGN KEY (canonical_name) REFERENCES teams (team_name)",
            "already has unexpected foreign key custom_ta_fk",
        ),
    ],
)
def test_aborts_and_rolls_back_atomically_on_invalid_data_or_dependencies(post_003_cur, setup_sql, error_fragment):
    cur = post_003_cur
    cur.execute(setup_sql)
    rows_before = _snapshot_rows(cur)
    meta_before = _ps_metadata(cur)
    pms_type_before = _pms_id_type(cur)
    fks_before = _fk_state(cur)

    with pytest.raises(psycopg2.errors.RaiseException, match=error_fragment):
        cur.execute(MIGRATION_004.read_text())
    cur.execute("ROLLBACK")

    assert _pms_id_type(cur) == pms_type_before
    assert _ps_metadata(cur) == meta_before
    assert _fk_state(cur) == fks_before
    assert _snapshot_rows(cur) == rows_before


def test_stats_pipeline_rebuild_works_after_migration(cur):
    stats_pipeline.rebuild(cur)
    cur.execute("SELECT player_id, runs FROM player_stats ORDER BY player_id")
    assert len(cur.fetchall()) >= 1


def test_analytics_api_compatible_after_migration(client):
    assert client.get("/analytics/top-batters").status_code == 200
    assert client.get("/analytics/orange-cap").status_code == 200
    assert client.get("/analytics/dashboard").status_code == 200
    assert client.get("/players/a1/career").status_code == 200
    assert client.get("/players/a1/opponents").status_code == 200
    assert client.get("/players/a1/venues").status_code == 200
