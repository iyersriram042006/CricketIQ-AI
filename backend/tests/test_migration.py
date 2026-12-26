"""The migration must keep owner, grants and comment, and refuse to break dependents."""
import psycopg2
import pytest

from conftest import MIGRATION, create_baseline, recreate

STATE = """
    SELECT c.oid, pg_get_userbyid(c.relowner), obj_description(c.oid, 'pg_class'),
           (SELECT array_agg(concat_ws(':', a.grantee, a.privilege_type, a.is_grantable) ORDER BY 1)
              FROM aclexplode(c.relacl) a)
    FROM pg_class c WHERE c.oid = to_regclass('public.player_stats')
"""


@pytest.fixture
def old_db():
    conn = psycopg2.connect(recreate("cricketiq_migration_test"))
    conn.autocommit = True
    with conn.cursor() as cur:
        for role in ("t_owner", "t_reader"):
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,))
            if not cur.fetchone():
                cur.execute(f"CREATE ROLE {role}")
        create_baseline(cur)
        cur.execute("GRANT CREATE, USAGE ON SCHEMA public TO t_owner")
        cur.execute("GRANT SELECT ON player_match_stats, players TO t_owner")
        cur.execute("ALTER MATERIALIZED VIEW player_stats OWNER TO t_owner")
        cur.execute("GRANT SELECT ON player_stats TO t_reader")
        cur.execute("COMMENT ON MATERIALIZED VIEW player_stats IS 'leaderboard'")
        yield cur
    conn.close()


def state(cur):
    cur.execute(STATE)
    return cur.fetchone()


def test_keeps_owner_grants_comment_and_runs_twice(old_db):
    before = state(old_db)
    old_db.execute(MIGRATION.read_text())
    first = state(old_db)
    old_db.execute(MIGRATION.read_text())
    assert state(old_db) == first                 # same oid: not dropped again
    assert first[0] != before[0]
    assert first[1:] == before[1:]


def test_default_privileges_do_not_widen_access(old_db):
    old_db.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO PUBLIC")
    before = state(old_db)
    old_db.execute(MIGRATION.read_text())
    assert state(old_db)[3] == before[3]


@pytest.mark.parametrize("blocker", [
    "CREATE VIEW leaders AS SELECT * FROM player_stats",
    "CREATE INDEX custom_idx ON player_stats (batter)",
    "GRANT SELECT (batter) ON player_stats TO t_reader",
])
def test_stops_without_changing_anything(old_db, blocker):
    old_db.execute(blocker)
    before = state(old_db)
    with pytest.raises(psycopg2.errors.RaiseException):
        old_db.execute(MIGRATION.read_text())
    old_db.execute("ROLLBACK")
    assert state(old_db) == before
    old_db.execute("SELECT count(*) FROM information_schema.columns "
                   "WHERE table_name = 'deliveries' AND column_name = 'delivery_seq'")
    assert old_db.fetchone()[0] == 0
