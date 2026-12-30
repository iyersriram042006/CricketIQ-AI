"""Regression tests for backend/migrations/002_schema_integrity.sql.

Runs exclusively against a disposable local database ending in _test.
"""
import psycopg2
import pytest

from conftest import MIGRATION, MIGRATION_002, create_baseline, recreate


@pytest.fixture
def post_001_cur():
    conn = psycopg2.connect(recreate("cricketiq_integrity_test"))
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            create_baseline(cur)
            cur.execute(MIGRATION.read_text())
            cur.execute(
                "INSERT INTO matches (match_id, team_1, team_2) VALUES (1, 'Team A', 'Team B')"
            )
            cur.execute(
                "INSERT INTO players (player_id, player_name) VALUES "
                "('p0000001', 'Alpha'), ('p0000002', 'Beta'), ('p0000003', 'Gamma')"
            )
            cur.execute(
                "INSERT INTO match_squads (match_id, team_name, player_id, player_name) VALUES "
                "(1, 'Team A', 'p0000001', 'Alpha'), "
                "(1, 'Team B', 'p0000002', 'Beta')"
            )
            cur.execute(
                "INSERT INTO player_of_match (match_id, player_id, player_name) VALUES "
                "(1, 'p0000001', 'Alpha')"
            )
            yield cur
    finally:
        conn.close()


def _snapshot_constraints(cur, table_name):
    cur.execute(
        """
        SELECT con.conname, con.contype, pg_get_constraintdef(con.oid)
        FROM pg_constraint con
        JOIN pg_class c ON c.oid = con.conrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND c.relname = %s
        ORDER BY con.contype, con.conname
        """,
        (table_name,),
    )
    return cur.fetchall()


def _index_oid(cur, name):
    cur.execute("SELECT to_regclass(%s)::oid", (f"public.{name}",))
    return cur.fetchone()[0]


def _pk_oid(cur, name):
    cur.execute(
        """
        SELECT con.conindid
        FROM pg_constraint con
        JOIN pg_namespace n ON n.oid = con.connamespace
        WHERE n.nspname = 'public' AND con.conname = %s AND con.contype = 'p'
        """,
        (name,),
    )
    row = cur.fetchone()
    return row[0] if row else None


def _nullable_map(cur, table_name):
    cur.execute(
        """
        SELECT a.attname, NOT a.attnotnull
        FROM pg_attribute a
        JOIN pg_class c ON c.oid = a.attrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relname = %s
          AND a.attnum > 0
          AND NOT a.attisdropped
        ORDER BY a.attnum
        """,
        (table_name,),
    )
    return dict(cur.fetchall())


def _table_rows(cur, table_name, order_by):
    cur.execute(f"SELECT * FROM {table_name} ORDER BY {order_by}")
    return cur.fetchall()


def _fks(cur, table_name):
    return [(n, d) for n, t, d in _snapshot_constraints(cur, table_name) if t == "f"]


def test_reuses_index_preserves_rows_fks_and_is_idempotent(post_001_cur):
    cur = post_001_cur
    squad_rows_before = _table_rows(cur, "match_squads", "match_id, player_id")
    potm_rows_before = _table_rows(cur, "player_of_match", "match_id, player_id")
    squad_fks_before = _fks(cur, "match_squads")
    potm_fks_before = _fks(cur, "player_of_match")
    reused_oid_before = _index_oid(cur, "uq_match_squads_match_player")
    match_name_oid_before = _index_oid(cur, "uq_match_squads_match_name")

    cur.execute("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'wickets_kind_of_wicket_check'")
    wicket_check_before = cur.fetchone()[0]
    cur.execute(
        "SELECT format_type(atttypid, atttypmod) FROM pg_attribute "
        "WHERE attrelid = to_regclass('public.player_match_stats') AND attname = 'player_id'"
    )
    pms_type_before = cur.fetchone()[0]

    assert reused_oid_before is not None
    assert match_name_oid_before is not None
    assert _pk_oid(cur, "match_squads_pkey") is None
    assert _pk_oid(cur, "player_of_match_pkey") is None

    cur.execute(MIGRATION_002.read_text())

    # Index reused and renamed to match_squads_pkey; uq_match_squads_match_name untouched.
    assert _pk_oid(cur, "match_squads_pkey") == reused_oid_before
    assert _index_oid(cur, "uq_match_squads_match_player") is None
    assert _index_oid(cur, "uq_match_squads_match_name") == match_name_oid_before
    assert _pk_oid(cur, "player_of_match_pkey") is not None

    assert _nullable_map(cur, "match_squads") == {
        "match_id": False,
        "team_name": False,
        "player_id": False,
        "player_name": False,
    }
    assert _nullable_map(cur, "player_of_match") == {
        "match_id": False,
        "player_id": False,
        "player_name": False,
    }
    assert _fks(cur, "match_squads") == squad_fks_before
    assert _fks(cur, "player_of_match") == potm_fks_before
    assert _table_rows(cur, "match_squads", "match_id, player_id") == squad_rows_before
    assert _table_rows(cur, "player_of_match", "match_id, player_id") == potm_rows_before

    # Out-of-scope objects remain untouched.
    cur.execute("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'wickets_kind_of_wicket_check'")
    assert cur.fetchone()[0] == wicket_check_before
    assert "retired not out" not in wicket_check_before
    cur.execute(
        "SELECT format_type(atttypid, atttypmod) FROM pg_attribute "
        "WHERE attrelid = to_regclass('public.player_match_stats') AND attname = 'player_id'"
    )
    assert cur.fetchone()[0] == pms_type_before

    # Second run is a clean no-op with identical OIDs.
    squad_pk_oid = _pk_oid(cur, "match_squads_pkey")
    potm_pk_oid = _pk_oid(cur, "player_of_match_pkey")
    cur.execute(MIGRATION_002.read_text())
    assert _pk_oid(cur, "match_squads_pkey") == squad_pk_oid
    assert _pk_oid(cur, "player_of_match_pkey") == potm_pk_oid
    assert _index_oid(cur, "uq_match_squads_match_name") == match_name_oid_before
    assert _table_rows(cur, "match_squads", "match_id, player_id") == squad_rows_before
    assert _table_rows(cur, "player_of_match", "match_id, player_id") == potm_rows_before


def test_enforces_not_null_uniqueness_and_joint_potm_awards(post_001_cur):
    cur = post_001_cur
    cur.execute(MIGRATION_002.read_text())

    # match_squads rejects NULLs, duplicate (match_id, player_id), and duplicate (match_id, player_name).
    with pytest.raises(psycopg2.errors.NotNullViolation):
        cur.execute(
            "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
            "VALUES (NULL, 'Team A', 'p0000003', 'Gamma')"
        )
    with pytest.raises(psycopg2.errors.NotNullViolation):
        cur.execute(
            "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
            "VALUES (1, 'Team A', NULL, 'Gamma')"
        )
    with pytest.raises(psycopg2.errors.UniqueViolation):
        cur.execute(
            "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
            "VALUES (1, 'Team A', 'p0000001', 'Alpha Alt')"
        )
    with pytest.raises(psycopg2.errors.UniqueViolation):
        cur.execute(
            "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
            "VALUES (1, 'Team A', 'p0000003', 'Alpha')"
        )

    # player_of_match rejects NULLs and duplicate (match_id, player_id), allows joint awards.
    with pytest.raises(psycopg2.errors.NotNullViolation):
        cur.execute(
            "INSERT INTO player_of_match (match_id, player_id, player_name) "
            "VALUES (NULL, 'p0000002', 'Beta')"
        )
    with pytest.raises(psycopg2.errors.NotNullViolation):
        cur.execute(
            "INSERT INTO player_of_match (match_id, player_id, player_name) "
            "VALUES (1, NULL, 'Beta')"
        )
    with pytest.raises(psycopg2.errors.UniqueViolation):
        cur.execute(
            "INSERT INTO player_of_match (match_id, player_id, player_name) "
            "VALUES (1, 'p0000001', 'Alpha')"
        )

    cur.execute(
        "INSERT INTO player_of_match (match_id, player_id, player_name) "
        "VALUES (1, 'p0000002', 'Beta')"
    )
    assert _table_rows(cur, "player_of_match", "match_id, player_id") == [
        (1, "p0000001", "Alpha"),
        (1, "p0000002", "Beta"),
    ]


@pytest.mark.parametrize(
    ("setup_sql", "error_fragment"),
    [
        (
            "INSERT INTO match_squads VALUES (NULL, 'Team A', 'p0000003', 'Gamma')",
            "match_squads has 1 row(s) with NULL match_id or player_id",
        ),
        (
            "INSERT INTO match_squads VALUES (1, 'Team A', NULL, 'Gamma')",
            "match_squads has 1 row(s) with NULL match_id or player_id",
        ),
        (
            "DROP INDEX uq_match_squads_match_player; "
            "INSERT INTO match_squads VALUES (1, 'Team A', 'p0000001', 'Alpha Duplicate')",
            "match_squads has 1 duplicate (match_id, player_id) group(s)",
        ),
        (
            "INSERT INTO player_of_match VALUES (NULL, 'p0000002', 'Beta')",
            "player_of_match has 1 row(s) with NULL match_id or player_id",
        ),
        (
            "INSERT INTO player_of_match VALUES (1, NULL, 'Beta')",
            "player_of_match has 1 row(s) with NULL match_id or player_id",
        ),
        (
            "INSERT INTO player_of_match VALUES (1, 'p0000001', 'Alpha')",
            "player_of_match has 1 duplicate (match_id, player_id) group(s)",
        ),
    ],
)
def test_aborts_and_rolls_back_atomically_on_invalid_data(post_001_cur, setup_sql, error_fragment):
    cur = post_001_cur
    cur.execute(setup_sql)
    squad_rows_before = _table_rows(cur, "match_squads", "match_id NULLS LAST, player_id NULLS LAST, player_name")
    potm_rows_before = _table_rows(cur, "player_of_match", "match_id NULLS LAST, player_id NULLS LAST, player_name")

    with pytest.raises(psycopg2.errors.RaiseException, match=error_fragment.replace("(", r"\(").replace(")", r"\)")):
        cur.execute(MIGRATION_002.read_text())
    cur.execute("ROLLBACK")

    # Neither table is altered, and zero rows were deleted or modified.
    assert _pk_oid(cur, "match_squads_pkey") is None
    assert _pk_oid(cur, "player_of_match_pkey") is None
    assert _nullable_map(cur, "match_squads")["match_id"] is True
    assert _nullable_map(cur, "match_squads")["player_id"] is True
    assert _nullable_map(cur, "player_of_match")["match_id"] is True
    assert _nullable_map(cur, "player_of_match")["player_id"] is True
    assert _table_rows(cur, "match_squads", "match_id NULLS LAST, player_id NULLS LAST, player_name") == squad_rows_before
    assert _table_rows(cur, "player_of_match", "match_id NULLS LAST, player_id NULLS LAST, player_name") == potm_rows_before


def test_aborts_when_match_name_index_missing(post_001_cur):
    cur = post_001_cur
    cur.execute("DROP INDEX uq_match_squads_match_name")
    with pytest.raises(psycopg2.errors.RaiseException, match="uq_match_squads_match_name does not exist"):
        cur.execute(MIGRATION_002.read_text())
    cur.execute("ROLLBACK")
    assert _pk_oid(cur, "match_squads_pkey") is None


@pytest.mark.parametrize(
    ("setup_sql", "error_fragment"),
    [
        (
            "DROP INDEX uq_match_squads_match_name; "
            "CREATE UNIQUE INDEX uq_match_squads_match_name ON match_squads (match_id, player_name) WHERE match_id > 1",
            "Index uq_match_squads_match_name is incompatible",
        ),
        (
            "DROP INDEX uq_match_squads_match_player; "
            "CREATE UNIQUE INDEX uq_match_squads_match_player ON match_squads (player_id, match_id)",
            "Index uq_match_squads_match_player is incompatible",
        ),
        (
            "DROP INDEX uq_match_squads_match_player; "
            "CREATE UNIQUE INDEX uq_match_squads_match_player ON match_squads (match_id, player_id) WHERE match_id IS NOT NULL",
            "Index uq_match_squads_match_player is incompatible",
        ),
        (
            "DROP INDEX uq_match_squads_match_player; "
            "CREATE INDEX uq_match_squads_match_player ON match_squads (match_id, player_id)",
            "Index uq_match_squads_match_player is incompatible",
        ),
        (
            "ALTER TABLE match_squads ADD CONSTRAINT match_squads_pkey PRIMARY KEY (match_id, player_name)",
            "match_squads has unexpected primary key",
        ),
        (
            "ALTER TABLE player_of_match ADD CONSTRAINT player_of_match_pkey PRIMARY KEY (match_id)",
            "player_of_match has unexpected primary key",
        ),
    ],
)
def test_aborts_on_unexpected_schema_definitions(post_001_cur, setup_sql, error_fragment):
    cur = post_001_cur
    cur.execute(setup_sql)
    with pytest.raises(psycopg2.errors.RaiseException, match=error_fragment):
        cur.execute(MIGRATION_002.read_text())
    cur.execute("ROLLBACK")


def test_creates_match_squads_pk_when_reusable_index_absent(post_001_cur):
    cur = post_001_cur
    cur.execute("DROP INDEX uq_match_squads_match_player")
    cur.execute(MIGRATION_002.read_text())
    assert _pk_oid(cur, "match_squads_pkey") is not None
    assert _pk_oid(cur, "player_of_match_pkey") is not None
    assert _index_oid(cur, "uq_match_squads_match_name") is not None
