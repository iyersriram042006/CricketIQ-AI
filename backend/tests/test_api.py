import psycopg2
import pytest

from app.api.scorecard import overs_notation


def test_overs_notation():
    full = {over: 6 for over in range(19)}
    assert overs_notation({**full, 19: 5}) == "19.5"
    assert overs_notation({**full, 19: 6}) == "20.0"


def test_scorecard(client):
    body = client.get("/matches/1/scorecard").json()
    first, second, third = body["innings"][:3]
    # Wicket after a wide on the same ball number is counted once; retired hurt is not a wicket.
    assert (first["runs"], first["wickets"], first["overs"]) == (6, 2, "0.5")
    assert (second["runs"], second["overs"]) == (8, "0.2")     # no-ball is not a legal ball
    assert third["super_over"] is True
    assert {"innings_number": 1, "batter": "Charlie", "runs": 0, "balls": 0} in body["batting"]


def test_scorecard_unknown_match(client):
    assert client.get("/matches/999/scorecard").status_code == 404


def test_bowling_tables(client):
    top = client.get("/analytics/top-bowlers").json()
    # Two bowled. Run out, retired hurt and the Super Over catch are not credited.
    assert top[0] == {"bowler": "Xavier", "wickets": 2, "matches": 2}
    assert client.get("/analytics/purple-cap").json()[0] == {"bowler": "Xavier", "wickets": 2}
    assert client.get("/teams/Blues/bowlers").json()[0] == {"bowler": "Xavier", "wickets": 2}


def test_vs_bowler(client):
    body = client.get("/players/a1/vs-bowler", params={"bowler": "Xavier"}).json()
    assert (body["balls"], body["runs"], body["fours"], body["dismissals"]) == (3, 4, 0, 1)


def test_leaderboard_profile_and_career_agree(client):
    top = {r["batter"]: r["runs"] for r in client.get("/analytics/top-batters?limit=50").json()}
    cap = {r["batter"]: r["runs"] for r in client.get("/analytics/orange-cap").json()}
    profile = client.get("/players/a1/profile").json()
    career = client.get("/players/a1/career").json()
    seasons = client.get("/players/a1/season-stats").json()
    team = {r["batter"]: r["runs"] for r in client.get("/teams/Reds/stats").json()}
    assert top["Alpha"] == cap["Alpha"] == profile["runs"] == career["runs"] == seasons[0]["runs"] == team["Alpha"] == 4


def test_season_venue_opponent_average_uses_dismissals(client):
    for path in ("season-stats", "venues", "opponents"):
        row = client.get(f"/players/a1/{path}").json()[0]
        assert (row["innings"], float(row["average"])) == (2, 4.0), path


def test_recent_innings_ordered_by_date_not_match_id(client):
    rows = client.get("/players/a1/recent-innings").json()
    assert [r["runs"] for r in rows] == [4, 0]      # match 1 is the later date
    progression = client.get("/players/a1/career-progression").json()
    assert [r["match_id"] for r in progression] == [2, 1]


def test_team_results(client):
    team = client.get("/teams/Reds").json()
    assert (team["matches"], team["wins"], team["no_results"], float(team["win_percentage"])) == (2, 1, 1, 100.0)
    assert [r["result"] for r in client.get("/teams/Reds/recent-form").json()] == ["W", "NR"]
    assert client.get("/teams/Nobody").status_code == 404


def test_compare_teams_with_no_meetings(client):
    body = client.get("/teams/compare", params={"team1": "Reds", "team2": "Nobody"}).json()
    assert body == {"matches": 0, "team1_wins": 0, "team2_wins": 0}


def test_dashboard_and_player_lists_exclude_non_players_and_non_dismissals(client):
    body = client.get("/analytics/dashboard").json()
    assert body["players"] == 8          # umpire excluded
    assert body["wickets"] == 3          # not retired hurt, not Super Over
    assert "Umpire" not in [p["player_name"] for p in client.get("/players").json()]
    assert client.get("/players/search", params={"q": "Umpire"}).json() == []


def test_venue_aliases(client):
    assert client.get("/venue-analytics/top-venues").json() == [{"venue": "New Ground", "matches": 2}]


def test_missing_career_is_404(client):
    assert client.get("/players/nobody/career").status_code == 404


def test_vs_bowler_resolves_bowler_identity(client):
    by_id = client.get("/players/a1/vs-bowler", params={"bowler": "b1"}).json()
    assert (by_id["balls"], by_id["dismissals"]) == (3, 1)
    ambiguous = client.get("/players/a1/vs-bowler", params={"bowler": "Harmeet"})
    assert ambiguous.status_code == 409
    assert ambiguous.json()["detail"]["player_ids"] == ["h1", "h2"]
    assert client.get("/players/a1/vs-bowler", params={"bowler": "Nobody"}).status_code == 404


def test_match_detail_found_and_404(client):
    found = client.get("/matches/1")
    assert found.status_code == 200
    assert found.json()["match_id"] == 1
    missing = client.get("/matches/999999")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Match not found"


def test_venue_detail_404(client):
    missing = client.get("/venues/999999")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Venue not found"


def test_delivery_detail_found_and_404(client):
    delivery_id = client.get("/deliveries", params={"limit": 1}).json()[0]["delivery_id"]
    found = client.get(f"/deliveries/{delivery_id}")
    assert found.status_code == 200
    assert found.json()["delivery_id"] == delivery_id
    missing = client.get("/deliveries/999999")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Delivery not found"


def test_wicket_detail_found_and_404(client):
    wicket_id = client.get("/wickets", params={"limit": 1}).json()[0]["wicket_id"]
    found = client.get(f"/wickets/{wicket_id}")
    assert found.status_code == 200
    assert found.json()["wicket_id"] == wicket_id
    missing = client.get("/wickets/999999")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Wicket not found"


def test_vs_bowler_missing_player_and_no_encounters(client):
    missing = client.get("/players/nobody/vs-bowler", params={"bowler": "b1"})
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Player not found"

    # Player existence is checked before bowler resolution (avoids 409 for unknown player).
    missing_vs_ambiguous = client.get("/players/nobody/vs-bowler", params={"bowler": "Harmeet"})
    assert missing_vs_ambiguous.status_code == 404
    assert missing_vs_ambiguous.json()["detail"] == "Player not found"

    # Delta (a4) and Xavier (b1) both exist but have no regular-innings encounters.
    no_encounters = client.get("/players/a4/vs-bowler", params={"bowler": "b1"})
    assert no_encounters.status_code == 200
    assert no_encounters.json() == {
        "bowler": "b1",
        "balls": 0,
        "runs": 0,
        "fours": 0,
        "sixes": 0,
        "dismissals": 0,
        "average": None,
        "strike_rate": None,
    }


def test_matches_ordering(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            # Insert out of order so passing requires explicit ORDER BY match_id ASC.
            cur.execute("INSERT INTO matches (match_id, team_1, team_2) VALUES (900002, 'Reds', 'Blues')")
            cur.execute("INSERT INTO matches (match_id, team_1, team_2) VALUES (900001, 'Reds', 'Blues')")
        response = client.get("/matches")
        assert response.status_code == 200
        assert [m["match_id"] for m in response.json()] == [1, 2, 900001, 900002]
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM matches WHERE match_id IN (900001, 900002)")
        conn.close()


def test_venues_ordering(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            # Insert out of order so passing requires explicit ORDER BY venue_id ASC.
            cur.execute("INSERT INTO venues (venue_id, venue_name, city) VALUES (20, 'Zeta Ground', 'Town')")
            cur.execute("INSERT INTO venues (venue_id, venue_name, city) VALUES (10, 'Alpha Ground', 'Town')")
        response = client.get("/venues")
        assert response.status_code == 200
        assert [v["venue_id"] for v in response.json()] == [10, 20]
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM venues WHERE venue_id IN (10, 20)")
        conn.close()


def test_players_ordering_duplicate_names_and_search_limit(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    tie_ids = [f"t{i:02d}" for i in range(11, 0, -1)]
    tie_matches = [900010 + i for i in range(len(tie_ids))]
    try:
        with conn.cursor() as cur:
            # Add an earlier-ID Harmeet last (plus an official not in match_squads).
            cur.execute("INSERT INTO matches (match_id, team_1, team_2) VALUES (900003, 'Reds', 'Blues')")
            cur.execute("INSERT INTO players (player_id, player_name) VALUES ('h0', 'Harmeet')")
            cur.execute("INSERT INTO players (player_id, player_name) VALUES ('h_off', 'Harmeet')")
            cur.execute(
                "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
                "VALUES (900003, 'Reds', 'h0', 'Harmeet')"
            )
            # Insert 11 same-name players in reverse ID order to verify LIMIT 10 tie-breaking.
            for match_id, player_id in zip(tie_matches, tie_ids):
                cur.execute(
                    "INSERT INTO matches (match_id, team_1, team_2) VALUES (%s, 'Reds', 'Blues')",
                    (match_id,),
                )
                cur.execute(
                    "INSERT INTO players (player_id, player_name) VALUES (%s, 'LimitTie')",
                    (player_id,),
                )
                cur.execute(
                    "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
                    "VALUES (%s, 'Reds', %s, 'LimitTie')",
                    (match_id, player_id),
                )

        all_players = client.get("/players").json()
        assert [(p["player_name"], p["player_id"]) for p in all_players] == sorted(
            (p["player_name"], p["player_id"]) for p in all_players
        )
        assert [p["player_id"] for p in all_players if p["player_name"] == "Harmeet"] == [
            "h0",
            "h1",
            "h2",
        ]
        assert "h_off" not in [p["player_id"] for p in all_players]

        search_q = client.get("/players/search", params={"q": "harmeet"}).json()
        assert [(p["player_name"], p["player_id"]) for p in search_q] == [
            ("Harmeet", "h0"),
            ("Harmeet", "h1"),
            ("Harmeet", "h2"),
        ]

        search_path = client.get("/players/search/harmeet").json()
        assert [(p["player_name"], p["player_id"]) for p in search_path] == [
            ("Harmeet", "h0"),
            ("Harmeet", "h1"),
            ("Harmeet", "h2"),
        ]

        limited = client.get("/players/search", params={"q": "limittie"}).json()
        assert len(limited) == 10
        assert [p["player_id"] for p in limited] == [f"t{i:02d}" for i in range(1, 11)]
    finally:
        all_match_ids = [900003, *tie_matches]
        all_player_ids = ["h0", "h_off", *tie_ids]
        with conn.cursor() as cur:
            cur.execute("DELETE FROM match_squads WHERE match_id = ANY(%s)", (all_match_ids,))
            cur.execute("DELETE FROM matches WHERE match_id = ANY(%s)", (all_match_ids,))
            cur.execute("DELETE FROM players WHERE player_id = ANY(%s)", (all_player_ids,))
        conn.close()


def test_player_comparison_preserves_requested_order(client):
    forward = client.get("/player-comparison", params={"player1": "a1", "player2": "b2"})
    assert forward.status_code == 200
    assert [p["player_id"] for p in forward.json()] == ["a1", "b2"]

    reversed_req = client.get("/player-comparison", params={"player1": "b2", "player2": "a1"})
    assert reversed_req.status_code == 200
    assert [p["player_id"] for p in reversed_req.json()] == ["b2", "a1"]


def test_player_opponents_and_venues_tie_breaking_uses_canonical_alias(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO players (player_id, player_name) VALUES ('tie_p', 'Tie Batter')")
            cur.execute(
                "INSERT INTO team_aliases (original_name, canonical_name) "
                "VALUES ('AA Raw Opp', 'Zeta Opp'), ('Beta Opp', 'Beta Opp'), ('Alpha Opp', 'Alpha Opp')"
            )
            cur.execute(
                "INSERT INTO venue_aliases (original_name, canonical_name) "
                "VALUES ('AA Raw Ground', 'Zeta Ground'), ('Mid Ground', 'Mid Ground')"
            )
            # Insert equal runs across aliased and unaliased opponents/venues.
            cur.execute(
                "INSERT INTO player_match_stats "
                "(match_id, player_id, player_name, season, venue, opponent, runs, balls_faced, "
                "fours, sixes, \"out\", strike_rate, dot_balls, singles, doubles, triples) VALUES "
                "(900201, 'tie_p', 'Tie Batter', '2026', 'AA Raw Ground', 'AA Raw Opp', 10, 5, 1, 0, true, 200.00, 0, 2, 0, 0), "
                "(900202, 'tie_p', 'Tie Batter', '2026', 'Mid Ground', 'Beta Opp', 10, 5, 1, 0, true, 200.00, 0, 2, 0, 0), "
                "(900203, 'tie_p', 'Tie Batter', '2026', 'Zeta Ground', 'Alpha Opp', 10, 5, 1, 0, true, 200.00, 0, 2, 0, 0)"
            )
        opponents = client.get("/players/tie_p/opponents").json()
        assert [row["opponent"] for row in opponents] == ["Alpha Opp", "Beta Opp", "Zeta Opp"]

        venues = client.get("/players/tie_p/venues").json()
        assert [row["venue"] for row in venues] == ["Zeta Ground", "Mid Ground"]
        assert [(row["venue"], row["runs"]) for row in venues] == [("Zeta Ground", 20), ("Mid Ground", 10)]

        # Equal runs at two venues: AA Raw Ground (alias Zeta Ground) must sort after Alpha Ground.
        with conn.cursor() as cur:
            cur.execute("DELETE FROM player_match_stats WHERE player_id = 'tie_p' AND match_id = 900203")
        tied_venues = client.get("/players/tie_p/venues").json()
        assert [row["venue"] for row in tied_venues] == ["Mid Ground", "Zeta Ground"]
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM player_match_stats WHERE player_id = 'tie_p'")
            cur.execute(
                "DELETE FROM team_aliases WHERE original_name IN ('AA Raw Opp', 'Beta Opp', 'Alpha Opp')"
            )
            cur.execute(
                "DELETE FROM venue_aliases WHERE original_name IN ('AA Raw Ground', 'Mid Ground')"
            )
            cur.execute("DELETE FROM players WHERE player_id = 'tie_p'")
        conn.close()


def test_leaderboards_and_team_rankings_tie_breaking(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    # Names are reversed relative to player_id so passing requires player_id ASC tie-breaking.
    oc_rows = [(f"oc_{i:02d}", f"{chr(ord('K') - (i - 1))}_Bat{i:02d}") for i in range(1, 12)]
    tb_rows = [(f"tb_{i:02d}", f"{chr(ord('F') - (i - 1))}_Bowl{i:02d}") for i in range(1, 7)]
    ts_rows = [(f"ts_{i:02d}", f"{chr(ord('F') - (i - 1))}_TeamBat{i:02d}") for i in range(1, 7)]
    team_names = [f"TieTeam_{chr(ord('A') + i)}" for i in range(11)]
    venue_pairs = [("AA Raw Venue", "Venue_K")] + [
        (f"Venue_{chr(ord('J') - i)}", f"Venue_{chr(ord('J') - i)}") for i in range(10)
    ]
    match_ids = []
    player_ids = [pid for pid, _ in oc_rows + tb_rows + ts_rows] + ["dup_b2", "dup_b1"]
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO team_aliases (original_name, canonical_name) VALUES "
                "('TieTeam', 'TieTeam'), ('OppTeam', 'OppTeam')"
            )
            for tname in team_names:
                cur.execute(
                    "INSERT INTO team_aliases (original_name, canonical_name) VALUES (%s, %s)",
                    (tname, tname),
                )
            cur.execute(
                "INSERT INTO venue_aliases (original_name, canonical_name) VALUES ('AA Raw Venue', 'Venue_K')"
            )

            # 11 tied batters for orange-cap (inserted in reverse player_id order).
            for pid, pname in reversed(oc_rows):
                cur.execute("INSERT INTO players (player_id, player_name) VALUES (%s, %s)", (pid, pname))
                cur.execute(
                    "INSERT INTO player_match_stats "
                    "(match_id, player_id, player_name, season, venue, opponent, runs, balls_faced, "
                    "fours, sixes, \"out\", strike_rate, dot_balls, singles, doubles, triples) "
                    "VALUES (900300, %s, %s, '2026', 'New Ground', 'OppTeam', 500, 300, 0, 0, true, 166.67, 0, 0, 0, 0)",
                    (pid, pname),
                )
            cur.execute("REFRESH MATERIALIZED VIEW player_stats")

            # Matches for top-teams (11 teams x 5 wins each, inserted reverse) and top-venues (11 x 5).
            next_match = 900301
            for tname in reversed(team_names):
                for _ in range(5):
                    match_ids.append(next_match)
                    cur.execute(
                        "INSERT INTO matches (match_id, team_1, team_2, venue, match_winner) "
                        "VALUES (%s, %s, 'OppTeam', %s, %s)",
                        (next_match, tname, f"MiscVenue_{next_match}", tname),
                    )
                    next_match += 1
            for raw_venue, _ in venue_pairs:
                for _ in range(5):
                    match_ids.append(next_match)
                    cur.execute(
                        "INSERT INTO matches (match_id, team_1, team_2, venue, match_winner) "
                        "VALUES (%s, 'Reds', 'Blues', %s, NULL)",
                        (next_match, raw_venue),
                    )
                    next_match += 1

            # 6 tied bowlers and 6 tied batters on TieTeam (reverse player_id insertion order).
            for pid, pname in reversed(tb_rows):
                cur.execute("INSERT INTO players (player_id, player_name) VALUES (%s, %s)", (pid, pname))
                mid = next_match
                next_match += 1
                match_ids.append(mid)
                cur.execute(
                    "INSERT INTO matches (match_id, team_1, team_2, venue, match_winner) "
                    "VALUES (%s, 'TieTeam', 'OppTeam', %s, NULL)",
                    (mid, f"MiscVenue_{mid}"),
                )
                cur.execute(
                    "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
                    "VALUES (%s, 'TieTeam', %s, %s)",
                    (mid, pid, pname),
                )
                cur.execute(
                    "INSERT INTO deliveries (match_id, innings_number, batting_team, over_number, ball_number, "
                    "batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides) "
                    "VALUES (%s, 1, 'OppTeam', 0, 1, 'Opp', 'Opp2', %s, 0, 0, 0, 0)",
                    (mid, pname),
                )
                for wnum in range(1, 4):
                    cur.execute(
                        "INSERT INTO wickets (match_id, innings_number, batting_team, over_number, ball_number, "
                        "batter_out, bowler, kind_of_wicket) "
                        "VALUES (%s, 1, 'OppTeam', 0, %s, 'Opp', %s, 'bowled')",
                        (mid, wnum, pname),
                    )

            for pid, pname in reversed(ts_rows):
                cur.execute("INSERT INTO players (player_id, player_name) VALUES (%s, %s)", (pid, pname))
                mid = next_match
                next_match += 1
                match_ids.append(mid)
                cur.execute(
                    "INSERT INTO matches (match_id, team_1, team_2, venue, match_winner) "
                    "VALUES (%s, 'TieTeam', 'OppTeam', %s, NULL)",
                    (mid, f"MiscVenue_{mid}"),
                )
                cur.execute(
                    "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
                    "VALUES (%s, 'TieTeam', %s, %s)",
                    (mid, pid, pname),
                )
                cur.execute(
                    "INSERT INTO deliveries (match_id, innings_number, batting_team, over_number, ball_number, "
                    "batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides) "
                    "VALUES (%s, 1, 'TieTeam', 0, 1, %s, 'NS', 'OppB', 10, 0, 10, 0)",
                    (mid, pname),
                )

            # Duplicate-name bowlers tied at 10 wickets (plus AlphaBowler at 10 wickets).
            for pid, pname in [("dup_b2", "SameBowler"), ("dup_b1", "SameBowler")]:
                cur.execute("INSERT INTO players (player_id, player_name) VALUES (%s, %s)", (pid, pname))
                mid = next_match
                next_match += 1
                match_ids.append(mid)
                cur.execute(
                    "INSERT INTO matches (match_id, team_1, team_2, venue, match_winner) "
                    "VALUES (%s, 'Reds', 'Blues', %s, NULL)",
                    (mid, f"MiscVenue_{mid}"),
                )
                cur.execute(
                    "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
                    "VALUES (%s, 'Reds', %s, %s)",
                    (mid, pid, pname),
                )
                cur.execute(
                    "INSERT INTO deliveries (match_id, innings_number, batting_team, over_number, ball_number, "
                    "batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides) "
                    "VALUES (%s, 1, 'Blues', 0, 1, 'X', 'Y', %s, 0, 0, 0, 0)",
                    (mid, pname),
                )
                for wnum in range(1, 11):
                    cur.execute(
                        "INSERT INTO wickets (match_id, innings_number, batting_team, over_number, ball_number, "
                        "batter_out, bowler, kind_of_wicket) "
                        "VALUES (%s, 1, 'Blues', 0, %s, 'X', %s, 'bowled')",
                        (mid, wnum, pname),
                    )

        # Orange cap uses player_id ASC (names are reversed relative to player_id).
        orange = client.get("/analytics/orange-cap").json()
        assert len(orange) == 10
        assert [row["batter"] for row in orange] == [pname for _, pname in oc_rows[:10]]

        # Top teams uses wins DESC, canonical_name ASC.
        top_teams = client.get("/analytics/top-teams").json()
        assert len(top_teams) == 10
        assert [row["team"] for row in top_teams] == team_names[:10]

        # Top venues uses matches DESC, canonical venue ASC (AA Raw Venue -> Venue_K excluded).
        top_venues = client.get("/venue-analytics/top-venues").json()
        assert len(top_venues) == 10
        assert [row["venue"] for row in top_venues] == [f"Venue_{chr(ord('A') + i)}" for i in range(10)]

        # Top bowlers and purple cap sort by wickets DESC, player_name ASC, player_id ASC.
        top_bowlers = client.get("/analytics/top-bowlers").json()
        purple = client.get("/analytics/purple-cap").json()
        assert len(top_bowlers) == 9
        assert [row["bowler"] for row in top_bowlers[:8]] == [
            "SameBowler",
            "SameBowler",
            *sorted(pname for _, pname in tb_rows),
        ]
        assert top_bowlers[8]["bowler"] == "Xavier"
        assert [row["bowler"] for row in purple] == [row["bowler"] for row in top_bowlers]

        # Team batting stats and bowlers use player_id ASC (LIMIT 5 drops the 6th reversed name).
        team_bat = client.get("/teams/TieTeam/stats").json()
        assert [row["batter"] for row in team_bat] == [pname for _, pname in ts_rows[:5]]

        team_bowl = client.get("/teams/TieTeam/bowlers").json()
        assert [row["bowler"] for row in team_bowl] == [pname for _, pname in tb_rows[:5]]
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM wickets WHERE match_id = ANY(%s)", (match_ids,))
            cur.execute("DELETE FROM deliveries WHERE match_id = ANY(%s)", (match_ids,))
            cur.execute("DELETE FROM match_squads WHERE match_id = ANY(%s)", (match_ids,))
            cur.execute("DELETE FROM player_match_stats WHERE match_id = 900300")
            cur.execute("DELETE FROM matches WHERE match_id = ANY(%s)", (match_ids,))
            cur.execute("DELETE FROM players WHERE player_id = ANY(%s)", (player_ids,))
            cur.execute("DELETE FROM venue_aliases WHERE original_name = 'AA Raw Venue'")
            cur.execute(
                "DELETE FROM team_aliases WHERE original_name = ANY(%s)",
                (["TieTeam", "OppTeam", *team_names],),
            )
            cur.execute("REFRESH MATERIALIZED VIEW player_stats")
        conn.close()


def test_match_squad_by_match_ordering(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO matches (match_id, team_1, team_2) VALUES (900401, 'Alpha', 'Blues')")
            cur.execute(
                "INSERT INTO match_squads (match_id, team_name, player_id, player_name) VALUES "
                "(900401, 'Blues', 'a2', 'Bravo'), "
                "(900401, 'Alpha', 'b2', 'Yankee'), "
                "(900401, 'Blues', 'a1', 'Alpha'), "
                "(900401, 'Alpha', 'b1', 'Xavier')"
            )
        rows = client.get("/match-squads/900401").json()
        assert [(r["team_name"], r["player_id"]) for r in rows] == [
            ("Alpha", "b1"),
            ("Alpha", "b2"),
            ("Blues", "a1"),
            ("Blues", "a2"),
        ]
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM match_squads WHERE match_id = 900401")
            cur.execute("DELETE FROM matches WHERE match_id = 900401")
        conn.close()


def test_extras_breakdown_by_match_ordering(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO matches (match_id, team_1, team_2) VALUES (900402, 'Reds', 'Blues')")
            cur.execute(
                "INSERT INTO extras_breakdown "
                "(extra_id, match_id, innings_number, over_number, ball_number, extra_type, extra_runs) VALUES "
                "(900403, 900402, 1, 0, 1, 'wides', 1), "
                "(900401, 900402, 2, 0, 1, 'byes', 2), "
                "(900402, 900402, 1, 0, 2, 'legbyes', 1)"
            )
        rows = client.get("/extras-breakdown/900402").json()
        assert [r["extra_id"] for r in rows] == [900401, 900402, 900403]
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM extras_breakdown WHERE match_id = 900402")
            cur.execute("DELETE FROM matches WHERE match_id = 900402")
        conn.close()


def test_player_of_match_ordering(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO matches (match_id, team_1, team_2) VALUES "
                "(900404, 'Reds', 'Blues'), (900403, 'Reds', 'Blues')"
            )
            cur.execute(
                "INSERT INTO player_of_match (match_id, player_id, player_name) VALUES "
                "(900404, 'b1', 'Xavier'), "
                "(900403, 'a2', 'Bravo'), "
                "(900403, 'a1', 'Alpha')"
            )
        all_rows = client.get("/player-of-match").json()
        assert [(r["match_id"], r["player_id"]) for r in all_rows] == [
            (900403, "a1"),
            (900403, "a2"),
            (900404, "b1"),
        ]
        by_match = client.get("/player-of-match/900403").json()
        assert [r["player_id"] for r in by_match] == ["a1", "a2"]
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM player_of_match WHERE match_id IN (900403, 900404)")
            cur.execute("DELETE FROM matches WHERE match_id IN (900403, 900404)")
        conn.close()


def test_powerplays_ordering(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO matches (match_id, team_1, team_2) VALUES "
                "(900406, 'Reds', 'Blues'), (900405, 'Reds', 'Blues')"
            )
            cur.execute(
                "INSERT INTO powerplays "
                "(powerplay_id, match_id, innings_number, from_over, to_over, powerplay_type) VALUES "
                "(900406, 900406, 1, 0.1, 5.6, 'mandatory'), "
                "(900403, 900405, 2, 0.1, 5.6, 'mandatory'), "
                "(900402, 900405, 1, 10.1, 12.0, 'batting'), "
                "(900405, 900405, 1, 0.1, 5.6, 'mandatory'), "
                "(900401, 900405, 1, 0.1, 5.6, 'bowling')"
            )
        all_rows = client.get("/powerplays").json()
        assert [r["powerplay_id"] for r in all_rows] == [
            900401,
            900405,
            900402,
            900403,
            900406,
        ]
        by_match = client.get("/powerplays/900405").json()
        assert [r["powerplay_id"] for r in by_match] == [900401, 900405, 900402, 900403]
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM powerplays WHERE match_id IN (900405, 900406)")
            cur.execute("DELETE FROM matches WHERE match_id IN (900405, 900406)")
        conn.close()


@pytest.mark.parametrize(
    "template, missing_status",
    [
        ("/matches/{id}", 404),
        ("/matches/{id}/scorecard", 404),
        ("/venues/{id}", 404),
        ("/wickets/{id}", 404),
        ("/match-squads/{id}", 200),
        ("/extras-breakdown/{id}", 200),
        ("/player-of-match/{id}", 200),
        ("/powerplays/{id}", 200),
    ],
)
@pytest.mark.parametrize("bad_id", ["0", "-1", "abc", "2147483648"])
def test_int4_path_id_rejects_invalid_values(client, template, missing_status, bad_id):
    assert client.get(template.format(id=bad_id)).status_code == 422


@pytest.mark.parametrize(
    "template, missing_status",
    [
        ("/matches/{id}", 404),
        ("/matches/{id}/scorecard", 404),
        ("/venues/{id}", 404),
        ("/wickets/{id}", 404),
        ("/match-squads/{id}", 200),
        ("/extras-breakdown/{id}", 200),
        ("/player-of-match/{id}", 200),
        ("/powerplays/{id}", 200),
    ],
)
def test_int4_path_id_accepts_max_valid_missing_id(client, template, missing_status):
    response = client.get(template.format(id="2147483647"))
    assert response.status_code == missing_status
    if missing_status == 200:
        assert response.json() == []


@pytest.mark.parametrize("bad_id", ["0", "-1", "abc", "9223372036854775808"])
def test_delivery_id_rejects_invalid_values(client, bad_id):
    assert client.get(f"/deliveries/{bad_id}").status_code == 422


@pytest.mark.parametrize("valid_missing_id", ["2147483648", "9223372036854775807"])
def test_delivery_id_accepts_bigint_missing_values(client, valid_missing_id):
    response = client.get(f"/deliveries/{valid_missing_id}")
    assert response.status_code == 404
    assert response.json()["detail"] == "Delivery not found"


@pytest.mark.parametrize(
    "path",
    ["/deliveries", "/wickets", "/match-squads", "/extras-breakdown"],
)
@pytest.mark.parametrize(
    "params",
    [
        {"skip": -1},
        {"skip": 1000001},
        {"skip": "abc"},
        {"limit": 0},
        {"limit": -1},
        {"limit": 1001},
        {"limit": "abc"},
    ],
)
def test_pagination_rejects_invalid_bounds(client, path, params):
    assert client.get(path, params=params).status_code == 422


@pytest.mark.parametrize(
    "path",
    ["/deliveries", "/wickets", "/match-squads", "/extras-breakdown"],
)
def test_pagination_accepts_valid_boundaries_and_defaults(client, path):
    default_resp = client.get(path)
    assert default_resp.status_code == 200
    assert isinstance(default_resp.json(), list)
    assert len(default_resp.json()) <= 100

    min_resp = client.get(path, params={"skip": 0, "limit": 1})
    assert min_resp.status_code == 200
    assert len(min_resp.json()) <= 1

    max_resp = client.get(path, params={"skip": 1000000, "limit": 1000})
    assert max_resp.status_code == 200
    assert max_resp.json() == []


@pytest.mark.parametrize("path", ["/players/search", "/teams/search"])
@pytest.mark.parametrize("bad_q", ["", "   ", "\t\n", "x" * 101])
def test_search_query_rejects_invalid_strings(client, path, bad_q):
    assert client.get(path, params={"q": bad_q}).status_code == 422


@pytest.mark.parametrize("path", ["/players/search", "/teams/search"])
@pytest.mark.parametrize("valid_q", ["a", "x" * 100])
def test_search_query_accepts_length_boundaries(client, path, valid_q):
    assert client.get(path, params={"q": valid_q}).status_code == 200


@pytest.mark.parametrize("bad_name", ["%20", "%20%20%20", "%09", "x" * 101])
def test_players_search_path_rejects_invalid_strings(client, bad_name):
    assert client.get(f"/players/search/{bad_name}").status_code == 422


@pytest.mark.parametrize("valid_name", ["a", "x" * 100])
def test_players_search_path_accepts_length_boundaries(client, valid_name):
    assert client.get(f"/players/search/{valid_name}").status_code == 200


@pytest.mark.parametrize("param", ["player1", "player2"])
@pytest.mark.parametrize("bad_value", ["", "   ", "\t\n", "x" * 65])
def test_player_comparison_rejects_invalid_strings(client, param, bad_value):
    params = {"player1": "a1", "player2": "b2"}
    params[param] = bad_value
    assert client.get("/player-comparison", params=params).status_code == 422


@pytest.mark.parametrize("param", ["player1", "player2"])
@pytest.mark.parametrize("valid_value", ["a", "x" * 64])
def test_player_comparison_accepts_length_boundaries(client, param, valid_value):
    params = {"player1": "a1", "player2": "b2"}
    params[param] = valid_value
    assert client.get("/player-comparison", params=params).status_code == 200


@pytest.mark.parametrize("bad_bowler", ["", "   ", "\t\n", "x" * 101])
def test_vs_bowler_rejects_invalid_bowler_strings(client, bad_bowler):
    assert client.get("/players/a1/vs-bowler", params={"bowler": bad_bowler}).status_code == 422


@pytest.mark.parametrize("valid_bowler", ["a", "x" * 100])
def test_vs_bowler_accepts_bowler_length_boundaries(client, valid_bowler):
    response = client.get("/players/a1/vs-bowler", params={"bowler": valid_bowler})
    assert response.status_code == 404
    assert response.json()["detail"] == "Bowler not found"


@pytest.mark.parametrize("param", ["team1", "team2"])
@pytest.mark.parametrize("bad_team", ["", "   ", "\t\n", "x" * 101])
def test_team_comparison_rejects_invalid_strings(client, param, bad_team):
    params = {"team1": "Reds", "team2": "Blues"}
    params[param] = bad_team
    assert client.get("/teams/compare", params=params).status_code == 422


@pytest.mark.parametrize("param", ["team1", "team2"])
@pytest.mark.parametrize("valid_team", ["a", "x" * 100])
def test_team_comparison_accepts_length_boundaries(client, param, valid_team):
    params = {"team1": "Reds", "team2": "Blues"}
    params[param] = valid_team
    response = client.get("/teams/compare", params=params)
    assert response.status_code == 200
    assert response.json() == {"matches": 0, "team1_wins": 0, "team2_wins": 0}


def test_string_validation_preserves_whitespace_wildcards_and_self_comparisons(client):
    # Leading/trailing whitespace is not trimmed.
    assert client.get("/players/search", params={"q": " Harmeet "}).json() == []
    assert client.get("/teams/search", params={"q": " Reds "}).json() == []
    assert client.get("/players/search/%20Harmeet%20").json() == []
    assert client.get("/players/a1/vs-bowler", params={"bowler": " b1 "}).status_code == 404

    # SQL LIKE/ILIKE wildcard behavior is preserved.
    assert len(client.get("/players/search", params={"q": "%"}).json()) > 0
    assert len(client.get("/teams/search", params={"q": "%"}).json()) > 0

    # Same-player and same-team comparisons remain allowed.
    same_player = client.get("/player-comparison", params={"player1": "a1", "player2": "a1"})
    assert same_player.status_code == 200
    assert [p["player_id"] for p in same_player.json()] == ["a1"]

    same_team = client.get("/teams/compare", params={"team1": "Reds", "team2": "Reds"})
    assert same_team.status_code == 200
    assert same_team.json() == {"matches": 0, "team1_wins": 0, "team2_wins": 0}


PLAYER_ID_ROUTES = [
    ("/players/{id}", {}, 404),
    ("/players/{id}/profile", {}, 404),
    ("/player/{id}", {}, 404),
    ("/players/{id}/career", {}, 404),
    ("/players/{id}/recent-innings", {}, 200),
    ("/players/{id}/career-progression", {}, 200),
    ("/players/{id}/opponents", {}, 200),
    ("/players/{id}/season-stats", {}, 200),
    ("/players/{id}/venues", {}, 200),
    ("/players/{id}/vs-bowler", {"bowler": "b1"}, 404),
]

TEAM_NAME_ROUTES = [
    ("/teams/{team}", 404, None),
    ("/teams/{team}/stats", 200, []),
    ("/teams/{team}/bowlers", 200, []),
    ("/teams/{team}/recent-form", 200, []),
    ("/teams/{team}/records", 200, {"highest_successful_chase": None}),
]


@pytest.mark.parametrize("template, params, missing_status", PLAYER_ID_ROUTES)
@pytest.mark.parametrize("bad_id", ["%20", "%20%20%20", "%09", "x" * 65])
def test_player_id_path_rejects_invalid_values(client, template, params, missing_status, bad_id):
    assert client.get(template.format(id=bad_id), params=params).status_code == 422


@pytest.mark.parametrize("template, params, missing_status", PLAYER_ID_ROUTES)
@pytest.mark.parametrize("valid_missing_id", ["a", "x" * 64])
def test_player_id_path_accepts_length_boundaries(client, template, params, missing_status, valid_missing_id):
    response = client.get(template.format(id=valid_missing_id), params=params)
    assert response.status_code == missing_status
    if missing_status == 200:
        assert response.json() == []


@pytest.mark.parametrize("template, params, missing_status", PLAYER_ID_ROUTES)
def test_player_id_path_accepts_existing_non_hex_id(client, template, params, missing_status):
    assert client.get(template.format(id="a1"), params=params).status_code == 200


@pytest.mark.parametrize("template, missing_status, missing_body", TEAM_NAME_ROUTES)
@pytest.mark.parametrize("bad_team", ["%20", "%20%20%20", "%09", "x" * 101])
def test_team_name_path_rejects_invalid_values(client, template, missing_status, missing_body, bad_team):
    assert client.get(template.format(team=bad_team)).status_code == 422


@pytest.mark.parametrize("template, missing_status, missing_body", TEAM_NAME_ROUTES)
@pytest.mark.parametrize("valid_missing_team", ["a", "x" * 100])
def test_team_name_path_accepts_length_boundaries(client, template, missing_status, missing_body, valid_missing_team):
    response = client.get(template.format(team=valid_missing_team))
    assert response.status_code == missing_status
    if missing_body is not None:
        assert response.json() == missing_body


@pytest.mark.parametrize("template, missing_status, missing_body", TEAM_NAME_ROUTES)
def test_team_name_path_accepts_existing_team(client, template, missing_status, missing_body):
    assert client.get(template.format(team="Reds")).status_code == 200


def test_path_params_are_not_trimmed(client):
    assert client.get("/players/%20a1%20").status_code == 404
    assert client.get("/teams/%20Reds%20").status_code == 404
