import psycopg2
import pytest

import stats_pipeline
from backfill_from_raw import backfill


def match_row(cur, player_id, match_id=1):
    cur.execute('SELECT runs, balls_faced, fours, sixes, "out", dismissal_type FROM player_match_stats '
                "WHERE match_id = %s AND player_id = %s", (match_id, player_id))
    return cur.fetchone()


def career(cur, player_id):
    cur.execute("SELECT matches, innings, runs, average::float, ducks, not_outs "
                "FROM player_career_stats WHERE player_id = %s", (player_id,))
    return cur.fetchone()


def snapshot(cur):
    rows = {}
    tables = {
        "player_match_stats": "match_id, player_id",
        "player_career_stats": "player_id",
        "player_stats": "player_id",
        "player_bowling_match_stats": "match_id, player_id",
        "player_bowling_career_stats": "player_id",
        "player_fielding_career_stats": "player_id",
    }
    for table, order in tables.items():
        cur.execute(f"SELECT * FROM {table} ORDER BY {order}")
        cols = [desc.name for desc in cur.description]
        data = cur.fetchall()
        if "last_updated" in cols:
            ts_idx = cols.index("last_updated")
            data = [r[:ts_idx] + r[ts_idx + 1:] for r in data]  # exclude timestamp by name, keep highest_score_not_out
        rows[table] = data
    return rows


def test_super_over_wicket_does_not_double_or_add_runs(cur):
    # 4 all-run + a bowled delivery; the Super Over six and dismissal are excluded.
    assert match_row(cur, "a1") == (4, 2, 0, 0, True, "bowled")


def test_two_wicket_rows_never_multiply_runs(cur):
    cur.execute("INSERT INTO wickets (match_id, innings_number, batting_team, over_number, ball_number, "
                "batter_out, bowler, kind_of_wicket, delivery_seq, wicket_event_seq) "
                "SELECT 1, 1, 'Reds', 0, 1, 'Alpha', 'Xavier', 'retired hurt', d.delivery_seq, "
                "COALESCE((SELECT MAX(wicket_event_seq) + 1 FROM wickets w WHERE w.match_id=1 "
                "AND w.innings_number=1 AND w.delivery_seq=d.delivery_seq), 1) "
                "FROM deliveries d WHERE d.match_id=1 AND d.innings_number=1 "
                "AND d.over_number=0 AND d.ball_number=1 ORDER BY d.delivery_seq LIMIT 1")
    stats_pipeline.rebuild(cur)
    assert match_row(cur, "a1")[:2] == (4, 2)


def test_retired_hurt_is_not_out(cur):
    assert match_row(cur, "a2") == (1, 3, 0, 0, False, None)


def test_retired_out_is_out(cur):
    cur.execute("UPDATE wickets SET kind_of_wicket = 'retired out' WHERE kind_of_wicket = 'retired hurt'")
    stats_pipeline.rebuild(cur)
    assert match_row(cur, "a2")[4:] == (True, "retired out")


def test_non_striker_run_out_without_facing(cur):
    assert match_row(cur, "a3") == (0, 0, 0, 0, True, "run out")


def test_not_out_non_striker_has_an_innings(cur):
    assert match_row(cur, "a4") == (0, 0, 0, 0, False, None)
    assert match_row(cur, "b1") == (0, 0, 0, 0, False, None)


def test_non_boundary_is_not_a_four_but_a_real_four_on_a_no_ball_is(cur):
    assert match_row(cur, "a1")[2] == 0
    assert match_row(cur, "b2")[:3] == (4, 2, 1)


def test_career_average_and_ducks(cur):
    assert career(cur, "a1") == (2, 2, 4, 4.0, 0, 1)    # 0 not out is not a duck
    assert career(cur, "a2") == (2, 2, 1, 1.0, 1, 1)
    assert career(cur, "a3") == (1, 1, 0, 0.0, 1, 0)


def test_never_dismissed_average_is_null(cur):
    assert career(cur, "b1")[3] is None


def test_squad_member_who_never_batted(cur):
    cur.execute("UPDATE deliveries SET non_striker = 'Alpha' WHERE non_striker = 'Delta'")
    stats_pipeline.rebuild(cur)
    assert career(cur, "a4") == (1, 0, 0, None, 0, 0)


def test_same_name_different_ids_stay_separate(cur):
    cur.execute("SELECT player_id, runs FROM player_stats WHERE batter = 'Harmeet' ORDER BY 1")
    assert cur.fetchall() == [("h1", 2), ("h2", 3)]


def test_officials_are_not_extracted_as_players(cur):
    cur.execute("SELECT COUNT(*) FROM players WHERE player_id = 'u1'")
    assert cur.fetchone()[0] == 0


def test_backfill_sets_date_winner_and_non_boundary(cur, project):
    cur.execute("UPDATE matches SET match_winner = 'No Result', match_date = NULL")
    cur.execute("UPDATE deliveries SET non_boundary = false")
    for _ in range(2):   # safe to rerun
        backfill(cur, str(project / "data" / "raw"))
    cur.execute("SELECT match_winner, match_date::text FROM matches ORDER BY match_id")
    assert cur.fetchall() == [("Reds", "2026-04-01"), ("No Result", "2026-03-01")]
    cur.execute("SELECT COUNT(*) FROM deliveries WHERE non_boundary")
    assert cur.fetchone()[0] == 1


def test_rebuild_is_idempotent(cur):
    stats_pipeline.rebuild(cur)
    first = snapshot(cur)
    stats_pipeline.rebuild(cur)
    assert snapshot(cur) == first


@pytest.mark.parametrize("failure", ["reconciliation", "unresolved_name"])
def test_failed_run_leaves_old_statistics(database, monkeypatch, failure):
    conn = psycopg2.connect(database)
    with conn.cursor() as cur:
        before = snapshot(cur)
        conn.rollback()
        if failure == "reconciliation":     # fails after the rows were replaced
            monkeypatch.setitem(stats_pipeline.RECONCILIATIONS, "forced", ("SELECT 1", "SELECT 2"))
        else:
            cur.execute("DELETE FROM match_squads WHERE player_name = 'Alpha'")
        with pytest.raises(stats_pipeline.ReconciliationError):
            stats_pipeline.rebuild(cur)
        conn.rollback()
        assert snapshot(cur) == before
    conn.close()


def test_duplicate_squad_name_is_rejected(cur):
    with pytest.raises(psycopg2.errors.UniqueViolation):
        cur.execute("INSERT INTO match_squads VALUES (1, 'Reds', 'b2', 'Alpha')")


@pytest.mark.parametrize("apply", [False, True])
def test_command_is_dry_run_unless_apply(database, monkeypatch, capsys, apply):
    monkeypatch.setenv("STATS_DATABASE_URL", database)
    monkeypatch.setattr("sys.argv", ["x", "--apply"] if apply else ["x"])
    conn = psycopg2.connect(database)
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("SELECT max(last_updated) FROM player_career_stats")
        before = cur.fetchone()[0]
        stats_pipeline.main()
        cur.execute("SELECT max(last_updated) FROM player_career_stats")
        assert (cur.fetchone()[0] > before) is apply
    conn.close()
    assert ("COMMITTED" if apply else "DRY RUN") in capsys.readouterr().out
