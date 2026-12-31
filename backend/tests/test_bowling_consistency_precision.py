"""Economy distributions use unrounded spell rates, with final values rounded."""

from decimal import Decimal

import psycopg2
import pytest


@pytest.fixture
def economy_examples(database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    ids = ("g2_ma", "g2_std", "g2_single", "g2_illegal")
    matches = (998220, 998221, 998222, 998223, 998224, 998225, 998226)
    rows = (
        # MA Khote's two-spell arithmetic: exact median 10.333333 -> 10.33.
        (998220, "g2_ma", 18, 29, Decimal("9.67"), False),
        (998221, "g2_ma", 12, 22, Decimal("11.00"), True),
        # H Sharma's two-spell arithmetic: exact population SD 2.583333 -> 2.58.
        (998222, "g2_std", 18, 28, Decimal("9.33"), False),
        (998223, "g2_std", 12, 29, Decimal("14.50"), False),
        (998224, "g2_single", 6, 10, Decimal("10.00"), False),
        (998225, "g2_single", 0, 5, None, True),
        (998226, "g2_illegal", 0, 7, None, False),
    )
    with conn.cursor() as cur:
        for pid in ids:
            cur.execute("INSERT INTO players (player_id, player_name) VALUES (%s, %s)", (pid, pid))
        for mid, pid, legal, runs, economy, shortened in rows:
            cur.execute(
                "INSERT INTO matches (match_id, team_1, team_2, season, match_date, "
                "scheduled_overs, outcome_type) VALUES (%s, 'Reds', 'Blues', '2024', %s, 20, 'winner')",
                (mid, f"2024-04-{mid - 998219:02d}"),
            )
            cur.execute(
                "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
                "VALUES (%s, 'Blues', %s, %s)", (mid, pid, pid),
            )
            cur.execute(
                "INSERT INTO player_bowling_match_stats "
                "(match_id, player_id, player_name, innings_number, season, opponent, "
                "is_shortened_innings, legal_balls, total_deliveries, runs_conceded, wickets, "
                "maidens, dot_balls, strict_dot_balls, fours_conceded, sixes_conceded, "
                "wides_balls, wides_runs, noballs_balls, noballs_runs, economy) "
                "VALUES (%s, %s, %s, 1, '2024', 'Reds', %s, %s, %s, %s, 0, "
                "0, 0, 0, 0, 0, %s, %s, 0, 0, %s)",
                (mid, pid, pid, shortened, legal, max(legal, 1), runs,
                 1 if legal == 0 else 0, runs if legal == 0 else 0, economy),
            )
    try:
        yield
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM player_bowling_match_stats WHERE match_id = ANY(%s)", (list(matches),))
            cur.execute("DELETE FROM match_squads WHERE match_id = ANY(%s)", (list(matches),))
            cur.execute("DELETE FROM matches WHERE match_id = ANY(%s)", (list(matches),))
            cur.execute("DELETE FROM players WHERE player_id = ANY(%s)", (list(ids),))
        conn.close()


def test_full_precision_median_and_filters(client, economy_examples, cur):
    response = client.get("/players/g2_ma/bowling/consistency")
    assert response.status_code == 200
    assert response.json()["median_economy"] == 10.33
    assert response.json()["aggregate_economy"] == 10.2  # 6 * (29 + 22) / (18 + 12)
    assert client.get(
        "/players/g2_ma/bowling/consistency", params={"recent_innings": 1}
    ).json()["median_economy"] == 11.0
    assert client.get(
        "/players/g2_ma/bowling/consistency", params={"include_shortened": False}
    ).json()["median_economy"] == 9.67
    assert client.get(
        "/players/g2_ma/bowling/consistency",
        params={"recent_innings": 2, "include_shortened": True},
    ).json()["median_economy"] == 10.33
    cur.execute(
        "SELECT economy FROM player_bowling_match_stats WHERE player_id = 'g2_ma' ORDER BY match_id"
    )
    assert [row[0] for row in cur.fetchall()] == [Decimal("9.67"), Decimal("11.00")]


def test_full_precision_population_standard_deviation(client, economy_examples):
    result = client.get("/players/g2_std/bowling/consistency").json()
    assert result["sample_size"] == result["economy_sample_size"] == 2
    assert result["stddev_economy_pop"] == 2.58


def test_single_zero_ball_and_undefined_economies(client, economy_examples):
    single = client.get("/players/g2_single/bowling/consistency").json()
    assert single["sample_size"] == 2
    assert single["economy_sample_size"] == 1
    assert single["median_economy"] == 10.0
    assert single["stddev_economy_pop"] == 0.0

    recent = client.get(
        "/players/g2_single/bowling/consistency", params={"recent_innings": 1}
    ).json()
    assert recent["sample_size"] == 1
    assert recent["economy_sample_size"] == 0
    assert recent["median_economy"] is recent["stddev_economy_pop"] is None

    full_only = client.get(
        "/players/g2_single/bowling/consistency", params={"include_shortened": False}
    ).json()
    assert full_only["sample_size"] == 1 and full_only["median_economy"] == 10.0

    illegal = client.get("/players/g2_illegal/bowling/consistency").json()
    assert illegal["sample_size"] == 1 and illegal["economy_sample_size"] == 0
    assert illegal["aggregate_economy"] is None
    assert illegal["median_economy"] is illegal["stddev_economy_pop"] is None
