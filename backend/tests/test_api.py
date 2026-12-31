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
    assert {"innings_number": 1, "player_id": "a3", "batter": "Charlie", "runs": 0, "balls": 0} in body["batting"]


def test_scorecard_unknown_match(client):
    assert client.get("/matches/999/scorecard").status_code == 404


def test_bowling_tables(client):
    top = client.get("/analytics/top-bowlers").json()
    # Two bowled. Run out, retired hurt and the Super Over catch are not credited.
    assert top[0] == {"player_id": "b1", "bowler": "Xavier", "wickets": 2, "matches": 2}
    assert client.get("/analytics/purple-cap").json()[0] == {"player_id": "b1", "bowler": "Xavier", "wickets": 2}
    assert client.get("/teams/Blues/bowlers").json()[0] == {"player_id": "b1", "bowler": "Xavier", "wickets": 2}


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
        "bowler_id": "b1",
        "bowler": "Xavier",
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
            cur.execute("INSERT INTO matches (match_id, team_1, team_2, scheduled_overs, outcome_type) VALUES (900002, 'Reds', 'Blues', 20, 'no_result')")
            cur.execute("INSERT INTO matches (match_id, team_1, team_2, scheduled_overs, outcome_type) VALUES (900001, 'Reds', 'Blues', 20, 'no_result')")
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
        assert [v["venue_id"] for v in response.json()] == [1, 10, 20]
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
            cur.execute("INSERT INTO matches (match_id, team_1, team_2, scheduled_overs, outcome_type) VALUES (900003, 'Reds', 'Blues', 20, 'no_result')")
            cur.execute("INSERT INTO players (player_id, player_name) VALUES ('h0', 'Harmeet')")
            cur.execute("INSERT INTO players (player_id, player_name) VALUES ('h_off', 'Harmeet')")
            cur.execute(
                "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
                "VALUES (900003, 'Reds', 'h0', 'Harmeet')"
            )
            # Insert 11 same-name players in reverse ID order to verify LIMIT 10 tie-breaking.
            for match_id, player_id in zip(tie_matches, tie_ids):
                cur.execute(
                    "INSERT INTO matches (match_id, team_1, team_2, scheduled_overs, outcome_type) VALUES (%s, 'Reds', 'Blues', 20, 'no_result')",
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
                "INSERT INTO matches (match_id, team_1, team_2, scheduled_overs, outcome_type) VALUES "
                "(900201, 'Reds', 'Blues', 20, 'no_result'), (900202, 'Reds', 'Blues', 20, 'no_result'), (900203, 'Reds', 'Blues', 20, 'no_result')"
            )
            cur.execute(
                "INSERT INTO teams (team_id, team_name) VALUES "
                "(900201, 'Zeta Opp'), (900202, 'Beta Opp'), (900203, 'Alpha Opp')"
            )
            cur.execute(
                "INSERT INTO venues (venue_id, venue_name) VALUES "
                "(900201, 'Zeta Ground'), (900202, 'Mid Ground')"
            )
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
            cur.execute("DELETE FROM venues WHERE venue_id IN (900201, 900202)")
            cur.execute("DELETE FROM teams WHERE team_id IN (900201, 900202, 900203)")
            cur.execute("DELETE FROM matches WHERE match_id IN (900201, 900202, 900203)")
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
                "INSERT INTO teams (team_id, team_name) VALUES (900301, 'TieTeam'), (900302, 'OppTeam')"
            )
            for offset, tname in enumerate(team_names, start=3):
                cur.execute(
                    "INSERT INTO teams (team_id, team_name) VALUES (%s, %s)",
                    (900300 + offset, tname),
                )
            cur.execute("INSERT INTO venues (venue_id, venue_name) VALUES (900301, 'Venue_K')")
            cur.execute(
                "INSERT INTO matches (match_id, team_1, team_2, scheduled_overs, outcome_type) VALUES (900300, 'TieTeam', 'OppTeam', 20, 'no_result')"
            )
            match_ids.append(900300)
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
                        "INSERT INTO matches (match_id, team_1, team_2, venue, match_winner, scheduled_overs, outcome_type) "
                        "VALUES (%s, %s, 'OppTeam', %s, %s, 20, 'winner')",
                        (next_match, tname, f"MiscVenue_{next_match}", tname),
                    )
                    next_match += 1
            for raw_venue, _ in venue_pairs:
                for _ in range(5):
                    match_ids.append(next_match)
                    cur.execute(
                        "INSERT INTO matches (match_id, team_1, team_2, venue, match_winner, scheduled_overs, outcome_type) "
                        "VALUES (%s, 'Reds', 'Blues', %s, NULL, 20, 'no_result')",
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
                    "INSERT INTO matches (match_id, team_1, team_2, venue, match_winner, scheduled_overs, outcome_type) "
                    "VALUES (%s, 'TieTeam', 'OppTeam', %s, NULL, 20, 'no_result')",
                    (mid, f"MiscVenue_{mid}"),
                )
                cur.execute(
                    "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
                    "VALUES (%s, 'TieTeam', %s, %s)",
                    (mid, pid, pname),
                )
                cur.execute(
                    "INSERT INTO deliveries (match_id, innings_number, batting_team, over_number, ball_number, "
                    "batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides, noballs, byes, legbyes, penalty, delivery_seq) "
                    "VALUES (%s, 1, 'OppTeam', 0, 1, 'Opp', 'Opp2', %s, 0, 0, 0, 0, 0, 0, 0, 0, 1)",
                    (mid, pname),
                )
                for wnum in range(1, 4):
                    if wnum > 1:
                        cur.execute(
                            "INSERT INTO deliveries (match_id, innings_number, batting_team, over_number, ball_number, "
                            "batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides, noballs, byes, legbyes, penalty, delivery_seq) "
                            "VALUES (%s,1,'OppTeam',0,%s,'Opp','Opp2',%s,0,0,0,0,0,0,0,0,%s)",
                            (mid, wnum, pname, wnum),
                        )
                    cur.execute(
                        "INSERT INTO wickets (match_id, innings_number, batting_team, over_number, ball_number, "
                        "batter_out, bowler, kind_of_wicket, delivery_seq, wicket_event_seq) "
                        "VALUES (%s, 1, 'OppTeam', 0, %s, 'Opp', %s, 'bowled', %s, 1)",
                        (mid, wnum, pname, wnum),
                    )

            for pid, pname in reversed(ts_rows):
                cur.execute("INSERT INTO players (player_id, player_name) VALUES (%s, %s)", (pid, pname))
                mid = next_match
                next_match += 1
                match_ids.append(mid)
                cur.execute(
                    "INSERT INTO matches (match_id, team_1, team_2, venue, match_winner, scheduled_overs, outcome_type) "
                    "VALUES (%s, 'TieTeam', 'OppTeam', %s, NULL, 20, 'no_result')",
                    (mid, f"MiscVenue_{mid}"),
                )
                cur.execute(
                    "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
                    "VALUES (%s, 'TieTeam', %s, %s)",
                    (mid, pid, pname),
                )
                cur.execute(
                    "INSERT INTO deliveries (match_id, innings_number, batting_team, over_number, ball_number, "
                    "batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides, noballs, byes, legbyes, penalty, delivery_seq) "
                    "VALUES (%s, 1, 'TieTeam', 0, 1, %s, 'NS', 'OppB', 10, 0, 10, 0, 0, 0, 0, 0, 1)",
                    (mid, pname),
                )

            # Duplicate-name bowlers tied at 10 wickets (plus AlphaBowler at 10 wickets).
            for pid, pname in [("dup_b2", "SameBowler"), ("dup_b1", "SameBowler")]:
                cur.execute("INSERT INTO players (player_id, player_name) VALUES (%s, %s)", (pid, pname))
                mid = next_match
                next_match += 1
                match_ids.append(mid)
                cur.execute(
                    "INSERT INTO matches (match_id, team_1, team_2, venue, match_winner, scheduled_overs, outcome_type) "
                    "VALUES (%s, 'Reds', 'Blues', %s, NULL, 20, 'no_result')",
                    (mid, f"MiscVenue_{mid}"),
                )
                cur.execute(
                    "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
                    "VALUES (%s, 'Reds', %s, %s)",
                    (mid, pid, pname),
                )
                cur.execute(
                    "INSERT INTO deliveries (match_id, innings_number, batting_team, over_number, ball_number, "
                    "batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides, noballs, byes, legbyes, penalty, delivery_seq) "
                    "VALUES (%s, 1, 'Blues', 0, 1, 'X', 'Y', %s, 0, 0, 0, 0, 0, 0, 0, 0, 1)",
                    (mid, pname),
                )
                for wnum in range(1, 11):
                    if wnum > 1:
                        cur.execute(
                            "INSERT INTO deliveries (match_id, innings_number, batting_team, over_number, ball_number, "
                            "batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides, noballs, byes, legbyes, penalty, delivery_seq) "
                            "VALUES (%s,1,'Blues',0,%s,'X','Y',%s,0,0,0,0,0,0,0,0,%s)",
                            (mid, wnum, pname, wnum),
                        )
                    cur.execute(
                        "INSERT INTO wickets (match_id, innings_number, batting_team, over_number, ball_number, "
                        "batter_out, bowler, kind_of_wicket, delivery_seq, wicket_event_seq) "
                        "VALUES (%s, 1, 'Blues', 0, %s, 'X', %s, 'bowled', %s, 1)",
                        (mid, wnum, pname, wnum),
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
            cur.execute(
                "DELETE FROM team_aliases WHERE original_name = ANY(%s)",
                (["TieTeam", "OppTeam", *team_names],),
            )
            cur.execute("DELETE FROM venue_aliases WHERE original_name = 'AA Raw Venue'")
            cur.execute("DELETE FROM venues WHERE venue_id = 900301")
            cur.execute(
                "DELETE FROM teams WHERE team_id = ANY(%s)",
                ([900301, 900302, *(900303 + i for i in range(len(team_names)))],),
            )
            cur.execute("REFRESH MATERIALIZED VIEW player_stats")
        conn.close()


def test_match_squad_by_match_ordering(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO matches (match_id, team_1, team_2, scheduled_overs, outcome_type) VALUES (900401, 'Alpha', 'Blues', 20, 'no_result')")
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
            cur.execute("INSERT INTO matches (match_id, team_1, team_2, scheduled_overs, outcome_type) VALUES (900402, 'Reds', 'Blues', 20, 'no_result')")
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
                "INSERT INTO matches (match_id, team_1, team_2, scheduled_overs, outcome_type) VALUES "
                "(900404, 'Reds', 'Blues', 20, 'no_result'), (900403, 'Reds', 'Blues', 20, 'no_result')"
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
                "INSERT INTO matches (match_id, team_1, team_2, scheduled_overs, outcome_type) VALUES "
                "(900406, 'Reds', 'Blues', 20, 'no_result'), (900405, 'Reds', 'Blues', 20, 'no_result')"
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
        ("/match-squads/{id}", 404),
        ("/extras-breakdown/{id}", 404),
        ("/player-of-match/{id}", 404),
        ("/powerplays/{id}", 404),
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
        ("/match-squads/{id}", 404),
        ("/extras-breakdown/{id}", 404),
        ("/player-of-match/{id}", 404),
        ("/powerplays/{id}", 404),
    ],
)
def test_int4_path_id_accepts_max_valid_missing_id(client, template, missing_status):
    response = client.get(template.format(id="2147483647"))
    assert response.status_code == missing_status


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
    response = client.get("/player-comparison", params=params)
    assert response.status_code == 404
    assert response.json() == {"detail": "Player not found"}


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
    ("/players/{id}/recent-innings", {}, 404),
    ("/players/{id}/career-progression", {}, 404),
    ("/players/{id}/opponents", {}, 404),
    ("/players/{id}/season-stats", {}, 404),
    ("/players/{id}/venues", {}, 404),
    ("/players/{id}/vs-bowler", {"bowler": "b1"}, 404),
]

TEAM_NAME_ROUTES = [
    ("/teams/{team}", 404, {"detail": "Team not found"}),
    ("/teams/{team}/stats", 404, {"detail": "Team not found"}),
    ("/teams/{team}/bowlers", 404, {"detail": "Team not found"}),
    ("/teams/{team}/recent-form", 404, {"detail": "Team not found"}),
    ("/teams/{team}/records", 404, {"detail": "Team not found"}),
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


@pytest.mark.parametrize(
    "path, max_limit",
    [
        ("/players/search/a", 100),
        ("/venues", 500),
        ("/player-of-match", 1000),
        ("/powerplays", 1000),
    ],
)
@pytest.mark.parametrize("kind", ["skip_neg", "skip_over", "skip_str", "limit_zero", "limit_neg", "limit_over", "limit_str"])
def test_step4a_pagination_rejects_invalid_bounds(client, path, max_limit, kind):
    params = {
        "skip_neg": {"skip": -1},
        "skip_over": {"skip": 1000001},
        "skip_str": {"skip": "abc"},
        "limit_zero": {"limit": 0},
        "limit_neg": {"limit": -1},
        "limit_over": {"limit": max_limit + 1},
        "limit_str": {"limit": "abc"},
    }[kind]
    assert client.get(path, params=params).status_code == 422


def test_players_search_path_pagination(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    player_ids = [f"pp_{i:02d}" for i in range(1, 56)]
    match_ids = [910000 + i for i in range(1, 56)]
    try:
        with conn.cursor() as cur:
            for mid, pid in reversed(list(zip(match_ids, player_ids))):
                cur.execute(
                    "INSERT INTO matches (match_id, team_1, team_2, scheduled_overs, outcome_type) VALUES (%s, 'Reds', 'Blues', 20, 'no_result')",
                    (mid,),
                )
                cur.execute(
                    "INSERT INTO players (player_id, player_name) VALUES (%s, 'PagPly')",
                    (pid,),
                )
                cur.execute(
                    "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
                    "VALUES (%s, 'Reds', %s, 'PagPly')",
                    (mid, pid),
                )

        default_page = client.get("/players/search/pagply").json()
        assert len(default_page) == 50
        assert [p["player_id"] for p in default_page] == player_ids[:50]

        assert [p["player_id"] for p in client.get("/players/search/pagply", params={"limit": 1}).json()] == ["pp_01"]
        assert [p["player_id"] for p in client.get("/players/search/pagply", params={"limit": 100}).json()] == player_ids

        p1 = [p["player_id"] for p in client.get("/players/search/pagply", params={"skip": 0, "limit": 20}).json()]
        p2 = [p["player_id"] for p in client.get("/players/search/pagply", params={"skip": 20, "limit": 20}).json()]
        p3 = [p["player_id"] for p in client.get("/players/search/pagply", params={"skip": 40, "limit": 20}).json()]
        assert (len(p1), len(p2), len(p3)) == (20, 20, 15)
        assert not (set(p1) & set(p2)) and not (set(p2) & set(p3)) and not (set(p1) & set(p3))
        assert p1 + p2 + p3 == player_ids

        assert client.get("/players/search/pagply", params={"skip": 55, "limit": 10}).json() == []
        assert client.get("/players/search/pagply", params={"skip": 1000000, "limit": 100}).json() == []
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM match_squads WHERE match_id = ANY(%s)", (match_ids,))
            cur.execute("DELETE FROM matches WHERE match_id = ANY(%s)", (match_ids,))
            cur.execute("DELETE FROM players WHERE player_id = ANY(%s)", (player_ids,))
        conn.close()


def test_venues_pagination(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    venue_ids = [910000 + i for i in range(1, 106)]
    all_venue_ids = [1, *venue_ids]
    try:
        with conn.cursor() as cur:
            for vid in reversed(venue_ids):
                cur.execute(
                    "INSERT INTO venues (venue_id, venue_name, city) VALUES (%s, %s, 'City')",
                    (vid, f"Venue_{vid}"),
                )

        default_page = client.get("/venues").json()
        assert len(default_page) == 100
        assert [v["venue_id"] for v in default_page] == all_venue_ids[:100]

        assert [v["venue_id"] for v in client.get("/venues", params={"limit": 1}).json()] == [all_venue_ids[0]]
        assert [v["venue_id"] for v in client.get("/venues", params={"limit": 500}).json()] == all_venue_ids

        p1 = [v["venue_id"] for v in client.get("/venues", params={"skip": 0, "limit": 40}).json()]
        p2 = [v["venue_id"] for v in client.get("/venues", params={"skip": 40, "limit": 40}).json()]
        p3 = [v["venue_id"] for v in client.get("/venues", params={"skip": 80, "limit": 40}).json()]
        assert (len(p1), len(p2), len(p3)) == (40, 40, 26)
        assert not (set(p1) & set(p2)) and not (set(p2) & set(p3)) and not (set(p1) & set(p3))
        assert p1 + p2 + p3 == all_venue_ids

        assert client.get("/venues", params={"skip": 106, "limit": 10}).json() == []
        assert client.get("/venues", params={"skip": 1000000, "limit": 500}).json() == []
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM venues WHERE venue_id = ANY(%s)", (venue_ids,))
        conn.close()


def test_player_of_match_pagination(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    match_ids = [920000 + i for i in range(1, 106)]
    try:
        with conn.cursor() as cur:
            for mid in reversed(match_ids):
                cur.execute(
                    "INSERT INTO matches (match_id, team_1, team_2, scheduled_overs, outcome_type) VALUES (%s, 'Reds', 'Blues', 20, 'no_result')",
                    (mid,),
                )
                cur.execute(
                    "INSERT INTO player_of_match (match_id, player_id, player_name) "
                    "VALUES (%s, 'a1', 'Alpha')",
                    (mid,),
                )

        default_page = client.get("/player-of-match").json()
        assert len(default_page) == 100
        assert [r["match_id"] for r in default_page] == match_ids[:100]

        assert [r["match_id"] for r in client.get("/player-of-match", params={"limit": 1}).json()] == [match_ids[0]]
        assert [r["match_id"] for r in client.get("/player-of-match", params={"limit": 1000}).json()] == match_ids

        p1 = [r["match_id"] for r in client.get("/player-of-match", params={"skip": 0, "limit": 40}).json()]
        p2 = [r["match_id"] for r in client.get("/player-of-match", params={"skip": 40, "limit": 40}).json()]
        p3 = [r["match_id"] for r in client.get("/player-of-match", params={"skip": 80, "limit": 40}).json()]
        assert (len(p1), len(p2), len(p3)) == (40, 40, 25)
        assert not (set(p1) & set(p2)) and not (set(p2) & set(p3)) and not (set(p1) & set(p3))
        assert p1 + p2 + p3 == match_ids

        assert client.get("/player-of-match", params={"skip": 105, "limit": 10}).json() == []
        assert client.get("/player-of-match", params={"skip": 1000000, "limit": 1000}).json() == []
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM player_of_match WHERE match_id = ANY(%s)", (match_ids,))
            cur.execute("DELETE FROM matches WHERE match_id = ANY(%s)", (match_ids,))
        conn.close()


def test_powerplays_pagination(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    match_ids = [930000 + i for i in range(1, 106)]
    pp_ids = [930000 + i for i in range(1, 106)]
    try:
        with conn.cursor() as cur:
            for mid, pid in reversed(list(zip(match_ids, pp_ids))):
                cur.execute(
                    "INSERT INTO matches (match_id, team_1, team_2, scheduled_overs, outcome_type) VALUES (%s, 'Reds', 'Blues', 20, 'no_result')",
                    (mid,),
                )
                cur.execute(
                    "INSERT INTO powerplays "
                    "(powerplay_id, match_id, innings_number, from_over, to_over, powerplay_type) "
                    "VALUES (%s, %s, 1, 0.1, 5.6, 'mandatory')",
                    (pid, mid),
                )

        default_page = client.get("/powerplays").json()
        assert len(default_page) == 100
        assert [r["powerplay_id"] for r in default_page] == pp_ids[:100]

        assert [r["powerplay_id"] for r in client.get("/powerplays", params={"limit": 1}).json()] == [pp_ids[0]]
        assert [r["powerplay_id"] for r in client.get("/powerplays", params={"limit": 1000}).json()] == pp_ids

        p1 = [r["powerplay_id"] for r in client.get("/powerplays", params={"skip": 0, "limit": 40}).json()]
        p2 = [r["powerplay_id"] for r in client.get("/powerplays", params={"skip": 40, "limit": 40}).json()]
        p3 = [r["powerplay_id"] for r in client.get("/powerplays", params={"skip": 80, "limit": 40}).json()]
        assert (len(p1), len(p2), len(p3)) == (40, 40, 25)
        assert not (set(p1) & set(p2)) and not (set(p2) & set(p3)) and not (set(p1) & set(p3))
        assert p1 + p2 + p3 == pp_ids

        assert client.get("/powerplays", params={"skip": 105, "limit": 10}).json() == []
        assert client.get("/powerplays", params={"skip": 1000000, "limit": 1000}).json() == []
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM powerplays WHERE match_id = ANY(%s)", (match_ids,))
            cur.execute("DELETE FROM matches WHERE match_id = ANY(%s)", (match_ids,))
        conn.close()


@pytest.mark.parametrize(
    "path, params",
    [
        ("/players", {"skip": -1}),
        ("/players", {"skip": 1000001}),
        ("/players", {"limit": 0}),
        ("/players", {"limit": 501}),
        ("/players", {"q": ""}),
        ("/players", {"q": "   "}),
        ("/players", {"q": "x" * 101}),
        ("/players", {"sort": "invalid"}),
        ("/matches", {"skip": -1}),
        ("/matches", {"skip": 1000001}),
        ("/matches", {"limit": 0}),
        ("/matches", {"limit": 201}),
        ("/matches", {"q": ""}),
        ("/matches", {"q": "   "}),
        ("/matches", {"q": "x" * 101}),
        ("/matches", {"season": "20"}),
        ("/matches", {"season": "2026/2026"}),
        ("/matches", {"season": "abcd"}),
        ("/matches", {"season": "   "}),
        ("/matches", {"team": ""}),
        ("/matches", {"team": "   "}),
        ("/matches", {"team": "x" * 101}),
        ("/matches", {"venue": ""}),
        ("/matches", {"venue": "   "}),
        ("/matches", {"venue": "x" * 201}),
    ],
)
def test_step4b_players_and_matches_reject_invalid_params(client, path, params):
    assert client.get(path, params=params).status_code == 422


def test_players_filter_sort_paginate_and_total_count(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    # Seed 6 matching players (including duplicate names) plus 1 unsquaded official.
    seeded = [
        ("sp_03", "Step4B_Beta"),
        ("sp_01", "Step4B_Alpha"),
        ("sp_04", "Step4B_Beta"),
        ("sp_02", "Step4B_Alpha"),
        ("sp_05", "Step4B_Gamma"),
        ("sp_06", "Step4B_Delta"),
    ]
    match_ids = [940001 + i for i in range(len(seeded))]
    player_ids = [pid for pid, _ in seeded] + ["sp_off"]
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO players (player_id, player_name) VALUES ('sp_off', 'Step4B_Official')"
            )
            for mid, (pid, pname) in zip(match_ids, seeded):
                cur.execute(
                    "INSERT INTO matches (match_id, team_1, team_2, scheduled_overs, outcome_type) VALUES (%s, 'Reds', 'Blues', 20, 'no_result')",
                    (mid,),
                )
                cur.execute(
                    "INSERT INTO players (player_id, player_name) VALUES (%s, %s)",
                    (pid, pname),
                )
                cur.execute(
                    "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
                    "VALUES (%s, 'Reds', %s, %s)",
                    (mid, pid, pname),
                )

        # Unpaginated backward-compatible response returns complete eligible set + header.
        full_resp = client.get("/players")
        assert full_resp.status_code == 200
        full_rows = full_resp.json()
        assert int(full_resp.headers["X-Total-Count"]) == len(full_rows)
        assert "sp_off" not in [p["player_id"] for p in full_rows]

        # Valid pagination boundaries.
        assert client.get("/players", params={"limit": 1}).status_code == 200
        assert client.get("/players", params={"limit": 500}).status_code == 200
        empty_max = client.get("/players", params={"skip": 1000000, "limit": 500})
        assert empty_max.status_code == 200
        assert empty_max.json() == []
        assert int(empty_max.headers["X-Total-Count"]) == len(full_rows)

        # Search filters before pagination and excludes official from both rows and X-Total-Count.
        expected_asc = [pid for pid, _ in sorted(seeded, key=lambda item: (item[1], item[0]))]
        expected_desc = [pid for pid, _ in sorted(seeded, key=lambda item: (item[1], item[0]), reverse=True)]

        p1 = client.get("/players", params={"q": "step4b_", "sort": "asc", "skip": 0, "limit": 4})
        p2 = client.get("/players", params={"q": "step4b_", "sort": "asc", "skip": 4, "limit": 4})
        p3 = client.get("/players", params={"q": "step4b_", "sort": "asc", "skip": 6, "limit": 4})
        assert p1.headers["X-Total-Count"] == "6"
        assert p2.headers["X-Total-Count"] == "6"
        assert p3.headers["X-Total-Count"] == "6"
        ids1 = [p["player_id"] for p in p1.json()]
        ids2 = [p["player_id"] for p in p2.json()]
        assert (len(ids1), len(ids2), p3.json()) == (4, 2, [])
        assert not (set(ids1) & set(ids2))
        assert ids1 + ids2 == expected_asc

        desc_resp = client.get("/players", params={"q": "step4b_", "sort": "desc"})
        assert desc_resp.headers["X-Total-Count"] == "6"
        assert [p["player_id"] for p in desc_resp.json()] == expected_desc

        # CORS exposes X-Total-Count.
        cors_resp = client.get("/players", headers={"Origin": "http://localhost:5173"})
        assert cors_resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
        assert "x-total-count" in cors_resp.headers.get("access-control-expose-headers", "").lower()
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM match_squads WHERE match_id = ANY(%s)", (match_ids,))
            cur.execute("DELETE FROM matches WHERE match_id = ANY(%s)", (match_ids,))
            cur.execute("DELETE FROM players WHERE player_id = ANY(%s)", (player_ids,))
        conn.close()


def test_matches_filters_null_venue_pagination_and_total_count(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    match_ids = [950001, 950002, 950003, 950004]
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO teams (team_id, team_name) VALUES (950001, 'NewCanonicalTeam')")
            cur.execute(
                "INSERT INTO team_aliases (original_name, canonical_name) "
                "VALUES ('OldAliasTeam', 'NewCanonicalTeam')"
            )
            cur.execute(
                "INSERT INTO matches (match_id, team_1, team_2, venue, season, scheduled_overs, outcome_type) VALUES "
                "(950004, 'OldAliasTeam', 'Kings', NULL, '2007/08', 20, 'no_result'), "
                "(950002, 'Kings', 'Lions', 'Eden Alpha', '2007/08', 20, 'no_result'), "
                "(950003, 'Lions', 'Kings', 'Wankhede Beta', '2025', 20, 'no_result'), "
                "(950001, 'NewCanonicalTeam', 'Lions', 'Eden Alpha', '2025', 20, 'no_result')"
            )

        # Unpaginated backward-compatible request returns complete ordered set + header.
        full_resp = client.get("/matches")
        assert full_resp.status_code == 200
        full_ids = [m["match_id"] for m in full_resp.json()]
        assert full_ids == [1, 2, 950001, 950002, 950003, 950004]
        assert full_resp.headers["X-Total-Count"] == "6"

        # Pagination boundaries and consecutive non-overlapping pages.
        assert client.get("/matches", params={"limit": 1}).status_code == 200
        assert client.get("/matches", params={"limit": 200}).status_code == 200
        p1 = client.get("/matches", params={"skip": 0, "limit": 4})
        p2 = client.get("/matches", params={"skip": 4, "limit": 4})
        p3 = client.get("/matches", params={"skip": 1000000, "limit": 200})
        assert p1.headers["X-Total-Count"] == p2.headers["X-Total-Count"] == p3.headers["X-Total-Count"] == "6"
        ids1 = [m["match_id"] for m in p1.json()]
        ids2 = [m["match_id"] for m in p2.json()]
        assert not (set(ids1) & set(ids2))
        assert ids1 + ids2 == full_ids
        assert p3.json() == []

        # q searches team_1, team_2, venue (NULL-safe), and season.
        assert [m["match_id"] for m in client.get("/matches", params={"q": "oldalias"}).json()] == [950004]
        assert [m["match_id"] for m in client.get("/matches", params={"q": "kings"}).json()] == [950002, 950003, 950004]
        assert [m["match_id"] for m in client.get("/matches", params={"q": "eden alpha"}).json()] == [950001, 950002]
        assert [m["match_id"] for m in client.get("/matches", params={"q": "2007/08"}).json()] == [950002, 950004]

        # Independent season (YYYY and YYYY/YY), raw team (no alias expansion), venue combined with AND.
        assert [m["match_id"] for m in client.get("/matches", params={"season": "2007/08"}).json()] == [950002, 950004]
        assert [m["match_id"] for m in client.get("/matches", params={"season": "2025"}).json()] == [950001, 950003]
        assert [m["match_id"] for m in client.get("/matches", params={"team": "NewCanonicalTeam"}).json()] == [950001]
        assert [m["match_id"] for m in client.get("/matches", params={"team": "OldAliasTeam"}).json()] == [950004]
        assert [m["match_id"] for m in client.get("/matches", params={"venue": "Eden Alpha"}).json()] == [950001, 950002]

        combined = client.get(
            "/matches",
            params={"q": "kings", "season": "2007/08", "team": "Kings", "venue": "Eden Alpha"},
        )
        assert combined.status_code == 200
        assert [m["match_id"] for m in combined.json()] == [950002]
        assert combined.headers["X-Total-Count"] == "1"

        # Empty page still exposes accurate filtered X-Total-Count.
        empty_filtered = client.get("/matches", params={"season": "2007/08", "skip": 2, "limit": 5})
        assert empty_filtered.json() == []
        assert empty_filtered.headers["X-Total-Count"] == "2"

        # CORS exposes X-Total-Count.
        cors_resp = client.get("/matches", headers={"Origin": "http://localhost:5173"})
        assert cors_resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
        assert "x-total-count" in cors_resp.headers.get("access-control-expose-headers", "").lower()
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM matches WHERE match_id = ANY(%s)", (match_ids,))
            cur.execute("DELETE FROM team_aliases WHERE original_name = 'OldAliasTeam'")
            cur.execute("DELETE FROM teams WHERE team_id = 950001")
        conn.close()


def test_players_and_matches_q_escapes_sql_wildcards(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    player_rows = [
        ("lit_pct", "Play%er"),
        ("lit_und", "Play_er"),
        ("lit_bsl", "Play\\er"),
        ("lit_pln", "PlayXer"),
    ]
    player_match_ids = [960001, 960002, 960003, 960004]
    match_ids = [960001, 960002, 960003, 960004]
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO matches (match_id, team_1, team_2, venue, season, scheduled_overs, outcome_type) VALUES "
                "(960001, 'Team%One', 'Neutral', 'Plain Ground', '2026', 20, 'no_result'), "
                "(960002, 'Neutral', 'Team_Two', 'Plain Ground', '2026', 20, 'no_result'), "
                "(960003, 'Neutral', 'Neutral', 'Ground\\Three', '2026', 20, 'no_result'), "
                "(960004, 'TeamXOne', 'TeamYTwo', 'GroundZThree', '2026', 20, 'no_result')"
            )
            for mid, (pid, pname) in zip(player_match_ids, player_rows):
                cur.execute(
                    "INSERT INTO players (player_id, player_name) VALUES (%s, %s)",
                    (pid, pname),
                )
                cur.execute(
                    "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
                    "VALUES (%s, 'Reds', %s, %s)",
                    (mid, pid, pname),
                )

        # GET /players treats %, _, and \ as literal case-insensitive substrings.
        for q_val, expected_id in [
            ("%", "lit_pct"),
            ("_", "lit_und"),
            ("\\", "lit_bsl"),
            ("play%e", "lit_pct"),
            ("play_e", "lit_und"),
            ("play\\e", "lit_bsl"),
        ]:
            resp = client.get("/players", params={"q": q_val})
            assert resp.status_code == 200
            assert resp.headers["X-Total-Count"] == "1"
            assert [p["player_id"] for p in resp.json()] == [expected_id]

        # GET /matches treats %, _, and \ as literal case-insensitive substrings.
        for q_val, expected_mid in [
            ("%", 960001),
            ("_", 960002),
            ("\\", 960003),
            ("team%o", 960001),
            ("team_t", 960002),
            ("ground\\t", 960003),
        ]:
            resp = client.get("/matches", params={"q": q_val})
            assert resp.status_code == 200
            assert resp.headers["X-Total-Count"] == "1"
            assert [m["match_id"] for m in resp.json()] == [expected_mid]

        # Older search endpoint retains SQL wildcard behavior.
        assert len(client.get("/players/search", params={"q": "%"}).json()) > 1
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM match_squads WHERE match_id = ANY(%s)", (player_match_ids,))
            cur.execute("DELETE FROM matches WHERE match_id = ANY(%s)", (match_ids,))
            cur.execute("DELETE FROM players WHERE player_id = ANY(%s)", ([pid for pid, _ in player_rows],))
        conn.close()


def test_players_default_limit_50_with_larger_dataset(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    player_ids = [f"dp_{i:02d}" for i in range(1, 56)]
    match_ids = [970000 + i for i in range(1, 56)]
    try:
        with conn.cursor() as cur:
            for mid, pid in reversed(list(zip(match_ids, player_ids))):
                cur.execute(
                    "INSERT INTO matches (match_id, team_1, team_2, scheduled_overs, outcome_type) VALUES (%s, 'Reds', 'Blues', 20, 'no_result')",
                    (mid,),
                )
                cur.execute(
                    "INSERT INTO players (player_id, player_name) VALUES (%s, %s)",
                    (pid, f"DefPly_{pid}"),
                )
                cur.execute(
                    "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
                    "VALUES (%s, 'Reds', %s, %s)",
                    (mid, pid, f"DefPly_{pid}"),
                )

        # No params: capped at default limit 50, X-Total-Count reports full eligible count (8 + 55 = 63).
        default_resp = client.get("/players")
        assert default_resp.status_code == 200
        assert len(default_resp.json()) == 50
        assert default_resp.headers["X-Total-Count"] == "63"

        # Filtered without explicit limit: still capped at 50, X-Total-Count reports 55.
        filtered_default = client.get("/players", params={"q": "DefPly_"})
        assert filtered_default.status_code == 200
        assert len(filtered_default.json()) == 50
        assert filtered_default.headers["X-Total-Count"] == "55"
        assert [p["player_id"] for p in filtered_default.json()] == player_ids[:50]

        # Explicit larger limit and second page continue working.
        explicit_resp = client.get("/players", params={"q": "DefPly_", "limit": 100})
        assert explicit_resp.status_code == 200
        assert [p["player_id"] for p in explicit_resp.json()] == player_ids
        assert explicit_resp.headers["X-Total-Count"] == "55"

        second_page = client.get("/players", params={"q": "DefPly_", "skip": 50})
        assert second_page.status_code == 200
        assert [p["player_id"] for p in second_page.json()] == player_ids[50:]
        assert second_page.headers["X-Total-Count"] == "55"
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM match_squads WHERE match_id = ANY(%s)", (match_ids,))
            cur.execute("DELETE FROM matches WHERE match_id = ANY(%s)", (match_ids,))
            cur.execute("DELETE FROM players WHERE player_id = ANY(%s)", (player_ids,))
        conn.close()


def test_matches_default_limit_50_with_larger_dataset(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    match_ids = [980000 + i for i in range(1, 56)]
    try:
        with conn.cursor() as cur:
            for mid in reversed(match_ids):
                cur.execute(
                    "INSERT INTO matches (match_id, team_1, team_2, venue, season, scheduled_overs, outcome_type) "
                    "VALUES (%s, 'Reds', 'Blues', 'Def Venue', '2025', 20, 'no_result')",
                    (mid,),
                )

        # No params: capped at default limit 50, X-Total-Count reports full count (2 + 55 = 57).
        default_resp = client.get("/matches")
        assert default_resp.status_code == 200
        assert len(default_resp.json()) == 50
        assert default_resp.headers["X-Total-Count"] == "57"
        assert [m["match_id"] for m in default_resp.json()] == [1, 2, *match_ids[:48]]

        # Filtered without explicit limit: still capped at 50, X-Total-Count reports 55.
        filtered_default = client.get("/matches", params={"season": "2025"})
        assert filtered_default.status_code == 200
        assert len(filtered_default.json()) == 50
        assert filtered_default.headers["X-Total-Count"] == "55"
        assert [m["match_id"] for m in filtered_default.json()] == match_ids[:50]

        # Explicit larger limit and second page continue working.
        explicit_resp = client.get("/matches", params={"season": "2025", "limit": 100})
        assert explicit_resp.status_code == 200
        assert [m["match_id"] for m in explicit_resp.json()] == match_ids
        assert explicit_resp.headers["X-Total-Count"] == "55"

        second_page = client.get("/matches", params={"season": "2025", "skip": 50})
        assert second_page.status_code == 200
        assert [m["match_id"] for m in second_page.json()] == match_ids[50:]
        assert second_page.headers["X-Total-Count"] == "55"
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM matches WHERE match_id = ANY(%s)", (match_ids,))
        conn.close()


def test_scorecard_response_structure_types_and_ordering(client):
    resp = client.get("/matches/1/scorecard")
    assert resp.status_code == 200
    body = resp.json()

    assert set(body.keys()) == {"match", "innings", "batting", "wickets"}
    assert set(body["match"].keys()) == {
        "match_id",
        "team_1",
        "team_2",
        "venue",
        "city",
        "season",
        "toss_winner",
        "toss_decision",
        "match_winner",
        "match_date",
    }
    assert isinstance(body["match"]["match_id"], int)
    assert isinstance(body["match"]["team_1"], str)
    assert isinstance(body["match"]["team_2"], str)
    assert body["match"]["match_date"] == "2026-04-01"

    assert len(body["innings"]) >= 3
    for inning in body["innings"]:
        assert set(inning.keys()) == {
            "batting_team",
            "innings_number",
            "runs",
            "overs",
            "wickets",
            "super_over",
        }
        assert isinstance(inning["batting_team"], str)
        assert isinstance(inning["innings_number"], int)
        assert isinstance(inning["runs"], int)
        assert isinstance(inning["overs"], str)
        assert isinstance(inning["wickets"], int)
        assert isinstance(inning["super_over"], bool)
    assert [i["innings_number"] for i in body["innings"]] == sorted(
        i["innings_number"] for i in body["innings"]
    )

    assert len(body["batting"]) > 0
    for row in body["batting"]:
        assert set(row.keys()) == {"innings_number", "player_id", "batter", "runs", "balls"}
        assert isinstance(row["innings_number"], int)
        assert row["player_id"] is None or isinstance(row["player_id"], str)
        assert isinstance(row["batter"], str)
        assert isinstance(row["runs"], int)
        assert isinstance(row["balls"], int)

    assert len(body["wickets"]) > 0
    for w in body["wickets"]:
        assert set(w.keys()) == {
            "innings_number",
            "batter_out_id",
            "batter_out",
            "bowler_id",
            "bowler",
            "kind_of_wicket",
        }
        assert isinstance(w["innings_number"], int)
        assert w["batter_out_id"] is None or isinstance(w["batter_out_id"], str)
        assert isinstance(w["batter_out"], str)
        assert w["bowler_id"] is None or isinstance(w["bowler_id"], str)
        assert isinstance(w["bowler"], str)
        assert isinstance(w["kind_of_wicket"], str)


def test_scorecard_nullable_metadata_and_empty_children(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO matches "
                "(match_id, team_1, team_2, venue, city, season, toss_winner, toss_decision, match_winner, match_date, scheduled_overs, outcome_type) "
                "VALUES (990001, 'Reds', 'Blues', NULL, NULL, NULL, NULL, NULL, NULL, NULL, 20, 'no_result')"
            )
        resp = client.get("/matches/990001/scorecard")
        assert resp.status_code == 200
        assert resp.json() == {
            "match": {
                "match_id": 990001,
                "team_1": "Reds",
                "team_2": "Blues",
                "venue": None,
                "city": None,
                "season": None,
                "toss_winner": None,
                "toss_decision": None,
                "match_winner": None,
                "match_date": None,
            },
            "innings": [],
            "batting": [],
            "wickets": [],
        }
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM matches WHERE match_id = 990001")
        conn.close()


def test_scorecard_missing_match_detail_and_openapi_schema(client):
    missing = client.get("/matches/999999/scorecard")
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Match not found"}

    spec = client.app.openapi()
    op_schema = spec["paths"]["/matches/{match_id}/scorecard"]["get"]["responses"]["200"]["content"][
        "application/json"
    ]["schema"]
    assert op_schema["$ref"].endswith("/ScorecardResponse")

    schemas = spec["components"]["schemas"]
    assert set(schemas["ScorecardResponse"]["properties"].keys()) == {
        "match",
        "innings",
        "batting",
        "wickets",
    }
    assert set(schemas["ScorecardMatch"]["properties"].keys()) == {
        "match_id",
        "team_1",
        "team_2",
        "venue",
        "city",
        "season",
        "toss_winner",
        "toss_decision",
        "match_winner",
        "match_date",
    }
    assert set(schemas["ScorecardInnings"]["properties"].keys()) == {
        "batting_team",
        "innings_number",
        "runs",
        "overs",
        "wickets",
        "super_over",
    }
    assert set(schemas["ScorecardBattingEntry"]["properties"].keys()) == {
        "innings_number",
        "player_id",
        "batter",
        "runs",
        "balls",
    }
    assert set(schemas["ScorecardBattingEntry"]["required"]) == {
        "innings_number",
        "player_id",
        "batter",
        "runs",
        "balls",
    }
    assert {e["type"] for e in schemas["ScorecardBattingEntry"]["properties"]["player_id"]["anyOf"]} == {
        "string",
        "null",
    }
    assert set(schemas["ScorecardWicket"]["properties"].keys()) == {
        "innings_number",
        "batter_out_id",
        "batter_out",
        "bowler_id",
        "bowler",
        "kind_of_wicket",
    }
    assert set(schemas["ScorecardWicket"]["required"]) == {
        "innings_number",
        "batter_out_id",
        "batter_out",
        "bowler_id",
        "bowler",
        "kind_of_wicket",
    }
    for field in ("batter_out_id", "bowler_id"):
        assert {e["type"] for e in schemas["ScorecardWicket"]["properties"][field]["anyOf"]} == {
            "string",
            "null",
        }


@pytest.mark.parametrize(
    "endpoint",
    [
        "/players/no_such_player/recent-innings",
        "/players/no_such_player/career-progression",
        "/players/no_such_player/opponents",
        "/players/no_such_player/season-stats",
        "/players/no_such_player/venues",
    ],
)
def test_player_analytics_missing_player_returns_404(client, endpoint):
    response = client.get(endpoint)
    assert response.status_code == 404
    assert response.json() == {"detail": "Player not found"}


@pytest.mark.parametrize(
    "player1, player2",
    [
        ("no_such_player_1", "b2"),
        ("a1", "no_such_player_2"),
        ("no_such_player_1", "no_such_player_2"),
        ("no_such_player", "no_such_player"),
    ],
)
def test_player_comparison_missing_players_return_404(client, player1, player2):
    response = client.get("/player-comparison", params={"player1": player1, "player2": player2})
    assert response.status_code == 404
    assert response.json() == {"detail": "Player not found"}


def test_existing_player_without_analytics_preserves_200_empty_and_null_comparison(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO players (player_id, player_name) VALUES ('no_stats_p', 'No Stats Player')"
            )

        for suffix in ("recent-innings", "career-progression", "opponents", "season-stats", "venues"):
            response = client.get(f"/players/no_stats_p/{suffix}")
            assert response.status_code == 200
            assert response.json() == []

        comparison = client.get("/player-comparison", params={"player1": "no_stats_p", "player2": "a1"})
        assert comparison.status_code == 200
        rows = comparison.json()
        assert [row["player_id"] for row in rows] == ["no_stats_p", "a1"]
        assert rows[0] == {
            "player_id": "no_stats_p",
            "player_name": "No Stats Player",
            "runs": None,
            "balls_faced": None,
            "fours": None,
            "sixes": None,
            "strike_rate": None,
        }

        same = client.get("/player-comparison", params={"player1": "no_stats_p", "player2": "no_stats_p"})
        assert same.status_code == 200
        assert [row["player_id"] for row in same.json()] == ["no_stats_p"]
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM players WHERE player_id = 'no_stats_p'")
        conn.close()


@pytest.mark.parametrize(
    "endpoint",
    [
        "/teams/NoSuchTeam/stats",
        "/teams/NoSuchTeam/bowlers",
        "/teams/NoSuchTeam/recent-form",
        "/teams/NoSuchTeam/records",
    ],
)
def test_team_analytics_missing_team_returns_404(client, endpoint):
    response = client.get(endpoint)
    assert response.status_code == 404
    assert response.json() == {"detail": "Team not found"}


def test_team_analytics_canonical_alias_and_empty_team_semantics(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO teams (team_id, team_name) VALUES "
                "(9998, 'AliasCanonicalTeam'), (9999, 'EmptyCanonicalTeam')"
            )
            cur.execute(
                "INSERT INTO team_aliases (original_name, canonical_name) VALUES "
                "('EmptyCanonicalTeam', 'EmptyCanonicalTeam'), "
                "('AliasOnlyName', 'AliasCanonicalTeam'), "
                "('AliasCanonicalTeam', 'AliasCanonicalTeam')"
            )
            cur.execute("INSERT INTO players (player_id, player_name) VALUES ('alias_b', 'Alias Batter')")
            cur.execute(
                "INSERT INTO matches (match_id, team_1, team_2, season, match_winner, match_date, scheduled_overs, outcome_type) VALUES "
                "(960001, 'Blues', 'AliasOnlyName', '2026', 'AliasOnlyName', '2026-05-01', 20, 'winner')"
            )
            cur.execute(
                "INSERT INTO match_squads (match_id, team_name, player_id, player_name) VALUES "
                "(960001, 'AliasOnlyName', 'alias_b', 'Alias Batter')"
            )
            cur.execute(
                "INSERT INTO deliveries "
                "(delivery_id, match_id, innings_number, batting_team, over_number, ball_number, "
                "batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides, noballs, byes, legbyes, penalty, delivery_seq) VALUES "
                "(9600001, 960001, 2, 'AliasOnlyName', 0, 1, 'Alias Batter', 'Alpha', 'Xavier', 6, 0, 6, 0, 0, 0, 0, 0, 1), "
                "(9600002, 960001, 1, 'Blues', 0, 1, 'Alpha', 'Alpha', 'Alias Batter', 0, 0, 0, 0, 0, 0, 0, 0, 1)"
            )
            cur.execute(
                "INSERT INTO wickets "
                "(wicket_id, match_id, innings_number, batting_team, over_number, ball_number, "
                "batter_out, bowler, kind_of_wicket, delivery_seq, wicket_event_seq) VALUES "
                "(9600001, 960001, 1, 'Blues', 0, 1, 'Alpha', 'Alias Batter', 'bowled', 1, 1)"
            )

        # Existing canonical team with no matches/analytics preserves 200 empty/null responses.
        assert client.get("/teams/EmptyCanonicalTeam/stats").status_code == 200
        assert client.get("/teams/EmptyCanonicalTeam/stats").json() == []
        assert client.get("/teams/EmptyCanonicalTeam/bowlers").status_code == 200
        assert client.get("/teams/EmptyCanonicalTeam/bowlers").json() == []
        assert client.get("/teams/EmptyCanonicalTeam/recent-form").status_code == 200
        assert client.get("/teams/EmptyCanonicalTeam/recent-form").json() == []
        assert client.get("/teams/EmptyCanonicalTeam/records").status_code == 200
        assert client.get("/teams/EmptyCanonicalTeam/records").json() == {"highest_successful_chase": None}

        # Canonical team name rolls up matches/deliveries/wickets recorded under its alias.
        stats = client.get("/teams/AliasCanonicalTeam/stats")
        assert stats.status_code == 200
        assert stats.json() == [{"player_id": "alias_b", "batter": "Alias Batter", "runs": 6}]

        bowlers = client.get("/teams/AliasCanonicalTeam/bowlers")
        assert bowlers.status_code == 200
        assert bowlers.json() == [{"player_id": "alias_b", "bowler": "Alias Batter", "wickets": 1}]

        form = client.get("/teams/AliasCanonicalTeam/recent-form")
        assert form.status_code == 200
        assert form.json() == [{"season": "2026", "opponent": "Blues", "result": "W"}]

        records = client.get("/teams/AliasCanonicalTeam/records")
        assert records.status_code == 200
        assert records.json() == {"highest_successful_chase": 6}

        # Non-canonical alias input matches existing GET /teams/{team_name} semantics (404).
        for suffix in ("", "/stats", "/bowlers", "/recent-form", "/records"):
            missing = client.get(f"/teams/AliasOnlyName{suffix}")
            assert missing.status_code == 404
            assert missing.json() == {"detail": "Team not found"}

        # GET /teams/compare remains unchanged: unknown teams return 200 zero statistics.
        compare = client.get("/teams/compare", params={"team1": "NoSuchA", "team2": "NoSuchB"})
        assert compare.status_code == 200
        assert compare.json() == {"matches": 0, "team1_wins": 0, "team2_wins": 0}
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM wickets WHERE wicket_id = 9600001")
            cur.execute("DELETE FROM deliveries WHERE delivery_id = 9600001")
            cur.execute("DELETE FROM deliveries WHERE delivery_id = 9600002")
            cur.execute("DELETE FROM match_squads WHERE match_id = 960001")
            cur.execute("DELETE FROM matches WHERE match_id = 960001")
            cur.execute("DELETE FROM players WHERE player_id = 'alias_b'")
            cur.execute(
                "DELETE FROM team_aliases WHERE original_name IN "
                "('EmptyCanonicalTeam', 'AliasOnlyName', 'AliasCanonicalTeam')"
            )
            cur.execute("DELETE FROM teams WHERE team_id IN (9998, 9999)")
        conn.close()


@pytest.mark.parametrize(
    "endpoint",
    [
        "/match-squads/999999",
        "/extras-breakdown/999999",
        "/player-of-match/999999",
        "/powerplays/999999",
    ],
)
def test_match_child_endpoints_missing_match_returns_404(client, endpoint):
    response = client.get(endpoint)
    assert response.status_code == 404
    assert response.json() == {"detail": "Match not found"}


def test_match_child_endpoints_existing_match_with_and_without_children(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO matches (match_id, team_1, team_2, scheduled_overs, outcome_type) VALUES "
                "(970001, 'Reds', 'Blues', 20, 'no_result'), (970002, 'Reds', 'Blues', 20, 'no_result')"
            )
            cur.execute(
                "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
                "VALUES (970002, 'Reds', 'a1', 'Alpha')"
            )
            cur.execute(
                "INSERT INTO extras_breakdown "
                "(extra_id, match_id, innings_number, over_number, ball_number, extra_type, extra_runs) "
                "VALUES (970001, 970002, 1, 0, 1, 'wides', 1)"
            )
            cur.execute(
                "INSERT INTO player_of_match (match_id, player_id, player_name) "
                "VALUES (970002, 'a1', 'Alpha')"
            )
            cur.execute(
                "INSERT INTO powerplays "
                "(powerplay_id, match_id, innings_number, from_over, to_over, powerplay_type) "
                "VALUES (970001, 970002, 1, 0.1, 5.6, 'mandatory')"
            )

        for prefix in ("match-squads", "extras-breakdown", "player-of-match", "powerplays"):
            empty = client.get(f"/{prefix}/970001")
            assert empty.status_code == 200
            assert empty.json() == []

            populated = client.get(f"/{prefix}/970002")
            assert populated.status_code == 200
            assert len(populated.json()) == 1
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM powerplays WHERE powerplay_id = 970001")
            cur.execute("DELETE FROM player_of_match WHERE match_id = 970002")
            cur.execute("DELETE FROM extras_breakdown WHERE extra_id = 970001")
            cur.execute("DELETE FROM match_squads WHERE match_id = 970002")
            cur.execute("DELETE FROM matches WHERE match_id IN (970001, 970002)")
        conn.close()


def test_home_response_contract_and_openapi_schema(client):
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) == {"message"}
    assert body["message"] == "Welcome to CricketIQ AI 🚀"
    assert isinstance(body["message"], str)

    spec = client.app.openapi()
    home_schema = spec["paths"]["/"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    assert home_schema["$ref"].endswith("/HomeResponse")
    assert set(spec["components"]["schemas"]["HomeResponse"]["properties"].keys()) == {"message"}


def test_players_search_and_legacy_player_response_models(client):
    found = client.get("/players/search", params={"q": "Alpha"})
    assert found.status_code == 200
    rows = found.json()
    assert len(rows) >= 1
    for row in rows:
        assert set(row.keys()) == {"player_id", "player_name"}
        assert isinstance(row["player_id"], str)
        assert isinstance(row["player_name"], str)
    assert {"player_id": "a1", "player_name": "Alpha"} in rows

    empty = client.get("/players/search", params={"q": "NoSuchPlayerXYZ"})
    assert empty.status_code == 200
    assert empty.json() == []

    player = client.get("/player/a1")
    assert player.status_code == 200
    body = player.json()
    assert set(body.keys()) == {"player_id", "player_name"}
    assert body == {"player_id": "a1", "player_name": "Alpha"}
    assert isinstance(body["player_id"], str)
    assert isinstance(body["player_name"], str)

    missing = client.get("/player/no_such_player")
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Player not found"}

    spec = client.app.openapi()
    search_schema = spec["paths"]["/players/search"]["get"]["responses"]["200"]["content"][
        "application/json"
    ]["schema"]
    assert search_schema["type"] == "array"
    assert search_schema["items"]["$ref"].endswith("/PlayerResponse")

    legacy_schema = spec["paths"]["/player/{player_id}"]["get"]["responses"]["200"]["content"][
        "application/json"
    ]["schema"]
    assert legacy_schema["$ref"].endswith("/PlayerResponse")
    assert set(spec["components"]["schemas"]["PlayerResponse"]["properties"].keys()) == {
        "player_id",
        "player_name",
    }


def test_migrated_schemas_preserve_from_attributes_orm_serialization(client):
    from decimal import Decimal
    from types import SimpleNamespace

    from app.schemas.delivery import DeliveryResponse
    from app.schemas.extras_breakdown import ExtrasBreakdownResponse
    from app.schemas.match import MatchResponse
    from app.schemas.match_squad import MatchSquadResponse
    from app.schemas.player_of_match import PlayerOfMatchResponse
    from app.schemas.powerplay import PowerplayResponse
    from app.schemas.team import TeamResponse
    from app.schemas.venue import VenueResponse
    from app.schemas.wicket import WicketResponse

    samples = [
        (
            DeliveryResponse,
            SimpleNamespace(
                delivery_id=1, match_id=1, innings_number=1, batting_team="Reds",
                over_number=0, ball_number=1, batter="Alpha", non_striker="Bravo",
                bowler="Xavier", batter_runs=4, extras_runs=0, total_runs=4, wides=0,
            ),
        ),
        (
            ExtrasBreakdownResponse,
            SimpleNamespace(
                extra_id=1, match_id=1, innings_number=1, over_number=0,
                ball_number=1, extra_type="wides", extra_runs=1,
            ),
        ),
        (
            MatchResponse,
            SimpleNamespace(
                match_id=1, team_1="Reds", team_2="Blues", venue=None, city=None,
                season="2024", toss_winner=None, toss_decision=None, match_winner=None,
            ),
        ),
        (
            MatchSquadResponse,
            SimpleNamespace(match_id=1, player_id="a1", team_name="Reds", player_name="Alpha"),
        ),
        (
            PlayerOfMatchResponse,
            SimpleNamespace(match_id=1, player_id="a1", player_name="Alpha"),
        ),
        (
            PowerplayResponse,
            SimpleNamespace(
                powerplay_id=1, match_id=1, innings_number=1,
                from_over=Decimal("0.1"), to_over=Decimal("5.6"), powerplay_type="mandatory",
            ),
        ),
        (TeamResponse, SimpleNamespace(team_id=1, team_name="Reds")),
        (VenueResponse, SimpleNamespace(venue_id=1, venue_name="Ground", city=None)),
        (
            WicketResponse,
            SimpleNamespace(
                wicket_id=1, match_id=1, innings_number=1, batting_team="Reds",
                over_number=0, ball_number=1, batter_out="Alpha", bowler="Xavier",
                fielder=None, kind_of_wicket="bowled",
            ),
        ),
    ]

    for schema_cls, obj in samples:
        assert schema_cls.model_config.get("from_attributes") is True
        dumped = schema_cls.model_validate(obj).model_dump(mode="json")
        if schema_cls is PowerplayResponse:
            assert type(dumped["from_over"]) is float
            assert type(dumped["to_over"]) is float

    # Verify live ORM-backed endpoint responses serialize cleanly.
    match_resp = client.get("/matches/1")
    assert match_resp.status_code == 200
    assert set(match_resp.json().keys()) == set(MatchResponse.model_fields.keys())

    deliv_resp = client.get("/deliveries", params={"limit": 1})
    assert deliv_resp.status_code == 200
    assert set(deliv_resp.json()[0].keys()) == set(DeliveryResponse.model_fields.keys())

    wicket_resp = client.get("/wickets", params={"limit": 1})
    assert wicket_resp.status_code == 200
    assert set(wicket_resp.json()[0].keys()) == set(WicketResponse.model_fields.keys())

    squad_resp = client.get("/match-squads/1")
    assert squad_resp.status_code == 200
    assert len(squad_resp.json()) > 0
    assert set(squad_resp.json()[0].keys()) == set(MatchSquadResponse.model_fields.keys())


def test_analytics_response_contracts_and_openapi_schemas(client):
    def is_strict_int(value):
        return type(value) is int

    def is_strict_number(value):
        return type(value) in (int, float)

    batters_resp = client.get("/analytics/top-batters", params={"limit": 50})
    assert batters_resp.status_code == 200
    batters = batters_resp.json()
    assert len(batters) > 0
    for row in batters:
        assert set(row.keys()) == {"player_id", "batter", "runs", "balls_faced", "fours", "sixes", "strike_rate"}
        assert isinstance(row["player_id"], str)
        assert isinstance(row["batter"], str)
        for key in ("runs", "balls_faced", "fours", "sixes"):
            assert row[key] is None or is_strict_int(row[key])
        assert row["strike_rate"] is None or is_strict_number(row["strike_rate"])
    by_batter = {row["batter"]: row for row in batters}
    assert type(by_batter["Alpha"]["strike_rate"]) is float
    # Seeded non-striker Charlie faced 0 balls, so strike_rate must remain null.
    assert by_batter["Charlie"]["strike_rate"] is None

    bowlers_resp = client.get("/analytics/top-bowlers")
    assert bowlers_resp.status_code == 200
    for row in bowlers_resp.json():
        assert set(row.keys()) == {"player_id", "bowler", "wickets", "matches"}
        assert isinstance(row["player_id"], str)
        assert isinstance(row["bowler"], str)
        assert is_strict_int(row["wickets"])
        assert is_strict_int(row["matches"])

    dash_resp = client.get("/analytics/dashboard")
    assert dash_resp.status_code == 200
    dash = dash_resp.json()
    assert set(dash.keys()) == {"matches", "players", "teams", "venues", "deliveries", "wickets"}
    for value in dash.values():
        assert is_strict_int(value)

    teams_resp = client.get("/analytics/top-teams")
    assert teams_resp.status_code == 200
    for row in teams_resp.json():
        assert set(row.keys()) == {"team", "wins"}
        assert isinstance(row["team"], str)
        assert is_strict_int(row["wins"])

    orange_resp = client.get("/analytics/orange-cap")
    assert orange_resp.status_code == 200
    for row in orange_resp.json():
        assert set(row.keys()) == {"player_id", "batter", "runs"}
        assert isinstance(row["player_id"], str)
        assert isinstance(row["batter"], str)
        assert row["runs"] is None or is_strict_int(row["runs"])

    purple_resp = client.get("/analytics/purple-cap")
    assert purple_resp.status_code == 200
    for row in purple_resp.json():
        assert set(row.keys()) == {"player_id", "bowler", "wickets"}
        assert isinstance(row["player_id"], str)
        assert isinstance(row["bowler"], str)
        assert is_strict_int(row["wickets"])

    venues_resp = client.get("/venue-analytics/top-venues")
    assert venues_resp.status_code == 200
    for row in venues_resp.json():
        assert set(row.keys()) == {"venue", "matches"}
        assert row["venue"] is None or isinstance(row["venue"], str)
        assert is_strict_int(row["matches"])

    spec = client.app.openapi()
    schemas = spec["components"]["schemas"]
    expected = [
        ("/analytics/top-batters", True, "TopBatterResponse", {"player_id", "batter", "runs", "balls_faced", "fours", "sixes", "strike_rate"}),
        ("/analytics/top-bowlers", True, "TopBowlerResponse", {"player_id", "bowler", "wickets", "matches"}),
        ("/analytics/dashboard", False, "DashboardResponse", {"matches", "players", "teams", "venues", "deliveries", "wickets"}),
        ("/analytics/top-teams", True, "TopTeamResponse", {"team", "wins"}),
        ("/analytics/orange-cap", True, "OrangeCapResponse", {"player_id", "batter", "runs"}),
        ("/analytics/purple-cap", True, "PurpleCapResponse", {"player_id", "bowler", "wickets"}),
        ("/venue-analytics/top-venues", True, "TopVenueResponse", {"venue", "matches"}),
    ]
    for path, is_array, model_name, keys in expected:
        schema = spec["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
        if is_array:
            assert schema["type"] == "array"
            assert schema["items"]["$ref"].endswith(f"/{model_name}")
        else:
            assert schema["$ref"].endswith(f"/{model_name}")
        model_schema = schemas[model_name]
        assert set(model_schema["properties"].keys()) == keys
        # Nullable fields must still be required keys when SQL always projects them.
        assert set(model_schema["required"]) == keys

    sr_types = {entry["type"] for entry in schemas["TopBatterResponse"]["properties"]["strike_rate"]["anyOf"]}
    assert sr_types == {"number", "null"}
    venue_types = {entry["type"] for entry in schemas["TopVenueResponse"]["properties"]["venue"]["anyOf"]}
    assert venue_types == {"string", "null"}


def test_analytics_nullable_venue_null_stats_and_empty_leaderboards(client, database):
    from sqlalchemy import text
    from app.db.database import SessionLocal, get_db

    conn = psycopg2.connect(database)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO matches (match_id, team_1, team_2, venue, scheduled_overs, outcome_type) VALUES (980001, 'Reds', 'Blues', NULL, 20, 'no_result')")
            cur.execute("INSERT INTO players (player_id, player_name) VALUES ('null_stat_p', 'Null Stat Player')")
            cur.execute(
                "INSERT INTO player_match_stats "
                "(match_id, player_id, player_name, runs, balls_faced, fours, sixes, strike_rate) "
                "VALUES (980001, 'null_stat_p', 'Null Stat Player', NULL, NULL, NULL, NULL, NULL)"
            )
            cur.execute("REFRESH MATERIALIZED VIEW player_stats")

        venues = client.get("/venue-analytics/top-venues")
        assert venues.status_code == 200
        assert {"venue": None, "matches": 1} in venues.json()

        top_batters = client.get("/analytics/top-batters", params={"limit": 50})
        assert top_batters.status_code == 200
        null_row = next(row for row in top_batters.json() if row["batter"] == "Null Stat Player")
        assert null_row == {
            "player_id": "null_stat_p",
            "batter": "Null Stat Player",
            "runs": None,
            "balls_faced": None,
            "fours": None,
            "sixes": None,
            "strike_rate": None,
        }

        orange = client.get("/analytics/orange-cap")
        assert orange.status_code == 200
        orange_null = next(row for row in orange.json() if row["batter"] == "Null Stat Player")
        assert orange_null == {"player_id": "null_stat_p", "batter": "Null Stat Player", "runs": None}
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM player_match_stats WHERE player_id = 'null_stat_p'")
            cur.execute("DELETE FROM players WHERE player_id = 'null_stat_p'")
            cur.execute("DELETE FROM matches WHERE match_id = 980001")
            cur.execute("REFRESH MATERIALIZED VIEW player_stats")
        conn.close()

    # Verify empty leaderboards cleanly inside a rolled-back session (no persisted DB mutation).
    session = SessionLocal()
    previous_override = client.app.dependency_overrides.get(get_db)

    def _empty_db():
        yield session

    try:
        assert (session.get_bind().url.database or "").endswith("_test")
        for sql in (
            "DELETE FROM wicket_fielders",
            "DELETE FROM wickets",
            "DELETE FROM extras_breakdown",
            "DELETE FROM powerplays",
            "DELETE FROM player_of_match",
            "DELETE FROM match_squads",
            "DELETE FROM deliveries",
            "DELETE FROM match_innings",
            "DELETE FROM player_bowling_career_stats",
            "DELETE FROM player_bowling_match_stats",
            "DELETE FROM player_fielding_career_stats",
            "DELETE FROM player_match_stats",
            "DELETE FROM matches",
            "DELETE FROM team_aliases",
            "REFRESH MATERIALIZED VIEW player_stats",
        ):
            session.execute(text(sql))

        client.app.dependency_overrides[get_db] = _empty_db
        for path in (
            "/analytics/top-batters",
            "/analytics/top-bowlers",
            "/analytics/top-teams",
            "/analytics/orange-cap",
            "/analytics/purple-cap",
            "/venue-analytics/top-venues",
        ):
            resp = client.get(path)
            assert resp.status_code == 200
            assert resp.json() == []

        empty_dash = client.get("/analytics/dashboard")
        assert empty_dash.status_code == 200
        assert empty_dash.json() == {
            "matches": 0,
            "players": 0,
            "teams": 0,
            "venues": 0,
            "deliveries": 0,
            "wickets": 0,
        }
        assert all(type(v) is int for v in empty_dash.json().values())
    finally:
        if previous_override is None:
            client.app.dependency_overrides.pop(get_db, None)
        else:
            client.app.dependency_overrides[get_db] = previous_override
        session.rollback()
        session.close()


def test_team_response_contracts_and_openapi_schemas(client):
    def is_strict_int(value):
        return type(value) is int

    teams_resp = client.get("/teams")
    assert teams_resp.status_code == 200
    teams = teams_resp.json()
    assert len(teams) >= 2
    for row in teams:
        assert set(row.keys()) == {"team_id", "team_name"}
        assert is_strict_int(row["team_id"])
        assert isinstance(row["team_name"], str)
    assert {"Reds", "Blues"}.issubset({row["team_name"] for row in teams})

    search_resp = client.get("/teams/search", params={"q": "Red"})
    assert search_resp.status_code == 200
    assert search_resp.json() == [{"team_name": "Reds"}]
    assert isinstance(search_resp.json()[0]["team_name"], str)

    nonzero_cmp = client.get("/teams/compare", params={"team1": "Reds", "team2": "Blues"})
    assert nonzero_cmp.status_code == 200
    cmp_body = nonzero_cmp.json()
    assert set(cmp_body.keys()) == {"matches", "team1_wins", "team2_wins"}
    assert all(is_strict_int(v) for v in cmp_body.values())
    assert cmp_body == {"matches": 2, "team1_wins": 1, "team2_wins": 0}

    unknown_cmp = client.get("/teams/compare", params={"team1": "NoSuchA", "team2": "NoSuchB"})
    assert unknown_cmp.status_code == 200
    unknown_body = unknown_cmp.json()
    assert unknown_body == {"matches": 0, "team1_wins": 0, "team2_wins": 0}
    assert all(is_strict_int(v) for v in unknown_body.values())

    profile_resp = client.get("/teams/Reds")
    assert profile_resp.status_code == 200
    profile = profile_resp.json()
    assert set(profile.keys()) == {
        "team_name",
        "matches",
        "wins",
        "win_percentage",
        "no_results",
        "highest_score",
        "lowest_score",
    }
    assert isinstance(profile["team_name"], str)
    assert is_strict_int(profile["matches"])
    assert is_strict_int(profile["wins"])
    assert is_strict_int(profile["no_results"])
    assert type(profile["win_percentage"]) is float
    assert profile["win_percentage"] == 100.0
    assert is_strict_int(profile["highest_score"])
    assert is_strict_int(profile["lowest_score"])

    stats_resp = client.get("/teams/Reds/stats")
    assert stats_resp.status_code == 200
    assert len(stats_resp.json()) > 0
    for row in stats_resp.json():
        assert set(row.keys()) == {"player_id", "batter", "runs"}
        assert isinstance(row["player_id"], str)
        assert isinstance(row["batter"], str)
        assert is_strict_int(row["runs"])

    bowlers_resp = client.get("/teams/Blues/bowlers")
    assert bowlers_resp.status_code == 200
    assert len(bowlers_resp.json()) > 0
    for row in bowlers_resp.json():
        assert set(row.keys()) == {"player_id", "bowler", "wickets"}
        assert isinstance(row["player_id"], str)
        assert isinstance(row["bowler"], str)
        assert is_strict_int(row["wickets"])

    form_resp = client.get("/teams/Reds/recent-form")
    assert form_resp.status_code == 200
    assert len(form_resp.json()) > 0
    for row in form_resp.json():
        assert set(row.keys()) == {"season", "opponent", "result"}
        assert row["season"] is None or isinstance(row["season"], str)
        assert isinstance(row["opponent"], str)
        assert row["result"] in {"W", "NR", "L"}

    records_resp = client.get("/teams/Reds/records")
    assert records_resp.status_code == 200
    records = records_resp.json()
    assert set(records.keys()) == {"highest_successful_chase"}
    assert records["highest_successful_chase"] is None or is_strict_int(records["highest_successful_chase"])

    spec = client.app.openapi()
    schemas = spec["components"]["schemas"]
    expected = [
        ("/teams", True, "TeamResponse", {"team_id", "team_name"}),
        ("/teams/search", True, "TeamSearchResponse", {"team_name"}),
        ("/teams/compare", False, "TeamComparisonResponse", {"matches", "team1_wins", "team2_wins"}),
        (
            "/teams/{team_name}",
            False,
            "TeamProfileResponse",
            {"team_name", "matches", "wins", "win_percentage", "no_results", "highest_score", "lowest_score"},
        ),
        ("/teams/{team_name}/stats", True, "TeamBatterStatResponse", {"player_id", "batter", "runs"}),
        ("/teams/{team_name}/bowlers", True, "TeamBowlerStatResponse", {"player_id", "bowler", "wickets"}),
        ("/teams/{team_name}/recent-form", True, "TeamRecentFormEntry", {"season", "opponent", "result"}),
        ("/teams/{team_name}/records", False, "TeamRecordsResponse", {"highest_successful_chase"}),
    ]
    for path, is_array, model_name, keys in expected:
        schema = spec["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
        if is_array:
            assert schema["type"] == "array"
            assert schema["items"]["$ref"].endswith(f"/{model_name}")
        else:
            assert schema["$ref"].endswith(f"/{model_name}")
        model_schema = schemas[model_name]
        assert set(model_schema["properties"].keys()) == keys
        # Nullable fields must remain required keys when SQL always projects them.
        assert set(model_schema["required"]) == keys

    assert {e["type"] for e in schemas["TeamProfileResponse"]["properties"]["win_percentage"]["anyOf"]} == {
        "number",
        "null",
    }
    assert {e["type"] for e in schemas["TeamProfileResponse"]["properties"]["highest_score"]["anyOf"]} == {
        "integer",
        "null",
    }
    assert {e["type"] for e in schemas["TeamProfileResponse"]["properties"]["lowest_score"]["anyOf"]} == {
        "integer",
        "null",
    }
    assert {e["type"] for e in schemas["TeamRecentFormEntry"]["properties"]["season"]["anyOf"]} == {
        "string",
        "null",
    }
    assert set(schemas["TeamRecentFormEntry"]["properties"]["result"]["enum"]) == {"W", "NR", "L"}
    assert {
        e["type"] for e in schemas["TeamRecordsResponse"]["properties"]["highest_successful_chase"]["anyOf"]
    } == {"integer", "null"}


def test_team_nullable_fields_result_values_and_empty_analytics(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO teams (team_id, team_name) VALUES "
                "(9997, 'NullMetricsTeam'), (9998, 'OpponentLossTeam')"
            )
            cur.execute(
                "INSERT INTO team_aliases (original_name, canonical_name) VALUES "
                "('NullMetricsTeam', 'NullMetricsTeam'), "
                "('OpponentLossTeam', 'OpponentLossTeam')"
            )
            cur.execute(
                "INSERT INTO matches (match_id, team_1, team_2, season, match_winner, match_date, scheduled_overs, outcome_type) VALUES "
                "(985001, 'NullMetricsTeam', 'OpponentLossTeam', NULL, 'No Result', NULL, 20, 'no_result')"
            )

        profile = client.get("/teams/NullMetricsTeam")
        assert profile.status_code == 200
        assert profile.json() == {
            "team_name": "NullMetricsTeam",
            "matches": 1,
            "wins": 0,
            "win_percentage": None,
            "no_results": 1,
            "highest_score": None,
            "lowest_score": None,
        }

        form_nr = client.get("/teams/NullMetricsTeam/recent-form")
        assert form_nr.status_code == 200
        assert form_nr.json() == [{"season": None, "opponent": "OpponentLossTeam", "result": "NR"}]

        assert client.get("/teams/NullMetricsTeam/stats").json() == []
        assert client.get("/teams/NullMetricsTeam/bowlers").json() == []
        records = client.get("/teams/NullMetricsTeam/records")
        assert records.status_code == 200
        assert records.json() == {"highest_successful_chase": None}

        # Add a decided match to verify both "L" and "W" result values alongside "NR".
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO matches (match_id, team_1, team_2, season, match_winner, match_date, scheduled_overs, outcome_type) VALUES "
                "(985002, 'NullMetricsTeam', 'OpponentLossTeam', '2026', 'OpponentLossTeam', NULL, 20, 'winner')"
            )
        assert client.get("/teams/NullMetricsTeam/recent-form").json() == [
            {"season": "2026", "opponent": "OpponentLossTeam", "result": "L"},
            {"season": None, "opponent": "OpponentLossTeam", "result": "NR"},
        ]
        assert client.get("/teams/OpponentLossTeam/recent-form").json() == [
            {"season": "2026", "opponent": "NullMetricsTeam", "result": "W"},
            {"season": None, "opponent": "NullMetricsTeam", "result": "NR"},
        ]
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM matches WHERE match_id IN (985001, 985002)")
            cur.execute(
                "DELETE FROM team_aliases WHERE original_name IN ('NullMetricsTeam', 'OpponentLossTeam')"
            )
            cur.execute("DELETE FROM teams WHERE team_id IN (9997, 9998)")
        conn.close()


def test_player_profile_response_contracts_and_openapi_schemas(client):
    def is_strict_int(value):
        return type(value) is int

    def is_strict_float_or_none(value):
        return value is None or type(value) is float

    profile_keys = {"player_id", "player_name", "runs", "balls_faced", "fours", "sixes", "strike_rate"}
    prof_resp = client.get("/players/a1/profile")
    assert prof_resp.status_code == 200
    prof = prof_resp.json()
    assert set(prof.keys()) == profile_keys
    assert isinstance(prof["player_id"], str) and isinstance(prof["player_name"], str)
    for key in ("runs", "balls_faced", "fours", "sixes"):
        assert prof[key] is None or is_strict_int(prof[key])
    assert type(prof["strike_rate"]) is float

    cmp_resp = client.get("/player-comparison", params={"player1": "a1", "player2": "b2"})
    assert cmp_resp.status_code == 200
    cmp_rows = cmp_resp.json()
    assert [row["player_id"] for row in cmp_rows] == ["a1", "b2"]
    for row in cmp_rows:
        assert set(row.keys()) == profile_keys
        for key in ("runs", "balls_faced", "fours", "sixes"):
            assert row[key] is None or is_strict_int(row[key])
        assert is_strict_float_or_none(row["strike_rate"])
    same_cmp = client.get("/player-comparison", params={"player1": "a1", "player2": "a1"})
    assert same_cmp.status_code == 200
    assert [row["player_id"] for row in same_cmp.json()] == ["a1"]

    career_int_keys = {
        "matches",
        "innings",
        "not_outs",
        "runs",
        "balls_faced",
        "highest_score",
        "hundreds",
        "fifties",
        "thirties",
        "ducks",
        "fours",
        "sixes",
        "dot_balls",
        "singles",
        "doubles",
        "triples",
    }
    career_float_keys = {"average", "strike_rate", "boundary_percentage", "balls_per_boundary"}
    career_keys = {"player_id", "player_name"} | career_int_keys | career_float_keys
    assert len(career_keys) == 22

    career_resp = client.get("/players/a1/career")
    assert career_resp.status_code == 200
    career = career_resp.json()
    assert set(career.keys()) == career_keys
    assert isinstance(career["player_id"], str)
    assert career["player_name"] is None or isinstance(career["player_name"], str)
    for key in career_int_keys:
        assert career[key] is None or is_strict_int(career[key])
    for key in career_float_keys:
        assert is_strict_float_or_none(career[key])
    assert type(career["average"]) is float
    assert type(career["strike_rate"]) is float

    recent_resp = client.get("/players/a1/recent-innings")
    assert recent_resp.status_code == 200
    recent = recent_resp.json()
    assert len(recent) > 0
    for row in recent:
        assert set(row.keys()) == {"season", "opponent", "runs", "balls_faced", "strike_rate", "out"}
        assert row["season"] is None or isinstance(row["season"], str)
        assert row["opponent"] is None or isinstance(row["opponent"], str)
        assert row["runs"] is None or is_strict_int(row["runs"])
        assert row["balls_faced"] is None or is_strict_int(row["balls_faced"])
        assert is_strict_float_or_none(row["strike_rate"])
        assert row["out"] is None or type(row["out"]) is bool

    prog_resp = client.get("/players/a1/career-progression")
    assert prog_resp.status_code == 200
    prog = prog_resp.json()
    assert len(prog) > 0
    for row in prog:
        assert set(row.keys()) == {"match_id", "season", "runs"}
        assert is_strict_int(row["match_id"])
        assert row["season"] is None or isinstance(row["season"], str)
        assert row["runs"] is None or is_strict_int(row["runs"])

    opp_resp = client.get("/players/a1/opponents")
    assert opp_resp.status_code == 200
    assert len(opp_resp.json()) > 0
    for row in opp_resp.json():
        assert set(row.keys()) == {"opponent", "innings", "runs", "average", "strike_rate"}
        assert row["opponent"] is None or isinstance(row["opponent"], str)
        assert is_strict_int(row["innings"])
        assert row["runs"] is None or is_strict_int(row["runs"])
        assert is_strict_float_or_none(row["average"])
        assert is_strict_float_or_none(row["strike_rate"])
    assert type(opp_resp.json()[0]["average"]) is float
    assert type(opp_resp.json()[0]["strike_rate"]) is float

    season_resp = client.get("/players/a1/season-stats")
    assert season_resp.status_code == 200
    assert len(season_resp.json()) > 0
    for row in season_resp.json():
        assert set(row.keys()) == {
            "season",
            "innings",
            "runs",
            "highest_score",
            "average",
            "strike_rate",
            "hundreds",
            "fifties",
        }
        assert row["season"] is None or isinstance(row["season"], str)
        assert is_strict_int(row["innings"])
        assert row["runs"] is None or is_strict_int(row["runs"])
        assert row["highest_score"] is None or is_strict_int(row["highest_score"])
        assert is_strict_float_or_none(row["average"])
        assert is_strict_float_or_none(row["strike_rate"])
        assert is_strict_int(row["hundreds"])
        assert is_strict_int(row["fifties"])
    assert type(season_resp.json()[0]["average"]) is float
    assert type(season_resp.json()[0]["strike_rate"]) is float

    venue_resp = client.get("/players/a1/venues")
    assert venue_resp.status_code == 200
    assert len(venue_resp.json()) > 0
    for row in venue_resp.json():
        assert set(row.keys()) == {"venue", "innings", "runs", "highest_score", "average", "strike_rate"}
        assert row["venue"] is None or isinstance(row["venue"], str)
        assert is_strict_int(row["innings"])
        assert row["runs"] is None or is_strict_int(row["runs"])
        assert row["highest_score"] is None or is_strict_int(row["highest_score"])
        assert is_strict_float_or_none(row["average"])
        assert is_strict_float_or_none(row["strike_rate"])
    assert type(venue_resp.json()[0]["average"]) is float
    assert type(venue_resp.json()[0]["strike_rate"]) is float

    vs_resp = client.get("/players/a1/vs-bowler", params={"bowler": "Xavier"})
    assert vs_resp.status_code == 200
    vs = vs_resp.json()
    assert set(vs.keys()) == {
        "bowler_id",
        "bowler",
        "balls",
        "runs",
        "fours",
        "sixes",
        "dismissals",
        "average",
        "strike_rate",
    }
    assert vs["bowler_id"] == "b1"
    assert vs["bowler"] == "Xavier"
    for key in ("balls", "runs", "fours", "sixes", "dismissals"):
        assert is_strict_int(vs[key])
    assert type(vs["average"]) is float
    assert type(vs["strike_rate"]) is float

    vs_by_id = client.get("/players/a1/vs-bowler", params={"bowler": "b1"})
    assert vs_by_id.status_code == 200
    assert vs_by_id.json()["bowler_id"] == "b1"
    assert vs_by_id.json()["bowler"] == "Xavier"

    # Zero-encounter vs-bowler preserves integer zeros, null ratios, and canonical bowler name.
    zero_vs = client.get("/players/a4/vs-bowler", params={"bowler": "b1"})
    assert zero_vs.status_code == 200
    assert zero_vs.json() == {
        "bowler_id": "b1",
        "bowler": "Xavier",
        "balls": 0,
        "runs": 0,
        "fours": 0,
        "sixes": 0,
        "dismissals": 0,
        "average": None,
        "strike_rate": None,
    }

    # Existing 404, 409, and 422 behavior remains unchanged.
    assert client.get("/players/nobody/profile").status_code == 404
    assert client.get("/players/a1/vs-bowler", params={"bowler": "Harmeet"}).status_code == 409
    assert client.get("/players/a1/vs-bowler", params={"bowler": "   "}).status_code == 422

    spec = client.app.openapi()
    schemas = spec["components"]["schemas"]
    expected = [
        ("/players/{player_id}/profile", False, "PlayerStatsProfileResponse", profile_keys),
        ("/player-comparison", True, "PlayerStatsProfileResponse", profile_keys),
        ("/players/{player_id}/career", False, "PlayerCareerResponse", career_keys),
        (
            "/players/{player_id}/recent-innings",
            True,
            "RecentInningResponse",
            {"season", "opponent", "runs", "balls_faced", "strike_rate", "out"},
        ),
        (
            "/players/{player_id}/career-progression",
            True,
            "CareerProgressionEntry",
            {"match_id", "season", "runs"},
        ),
        (
            "/players/{player_id}/opponents",
            True,
            "PlayerOpponentStatResponse",
            {"opponent", "innings", "runs", "average", "strike_rate"},
        ),
        (
            "/players/{player_id}/season-stats",
            True,
            "PlayerSeasonStatResponse",
            {"season", "innings", "runs", "highest_score", "average", "strike_rate", "hundreds", "fifties"},
        ),
        (
            "/players/{player_id}/venues",
            True,
            "PlayerVenueStatResponse",
            {"venue", "innings", "runs", "highest_score", "average", "strike_rate"},
        ),
        (
            "/players/{player_id}/vs-bowler",
            False,
            "VsBowlerResponse",
            {"bowler_id", "bowler", "balls", "runs", "fours", "sixes", "dismissals", "average", "strike_rate"},
        ),
    ]
    for path, is_array, model_name, keys in expected:
        schema = spec["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
        if is_array:
            assert schema["type"] == "array"
            assert schema["items"]["$ref"].endswith(f"/{model_name}")
        else:
            assert schema["$ref"].endswith(f"/{model_name}")
        model_schema = schemas[model_name]
        assert set(model_schema["properties"].keys()) == keys
        # Nullable fields must remain required keys when SQL always projects them.
        assert set(model_schema["required"]) == keys

    for model_name, field in (
        ("PlayerStatsProfileResponse", "strike_rate"),
        ("PlayerCareerResponse", "average"),
        ("PlayerCareerResponse", "strike_rate"),
        ("PlayerCareerResponse", "boundary_percentage"),
        ("PlayerCareerResponse", "balls_per_boundary"),
        ("RecentInningResponse", "strike_rate"),
        ("PlayerOpponentStatResponse", "average"),
        ("PlayerOpponentStatResponse", "strike_rate"),
        ("PlayerSeasonStatResponse", "average"),
        ("PlayerSeasonStatResponse", "strike_rate"),
        ("PlayerVenueStatResponse", "average"),
        ("PlayerVenueStatResponse", "strike_rate"),
        ("VsBowlerResponse", "average"),
        ("VsBowlerResponse", "strike_rate"),
    ):
        assert {e["type"] for e in schemas[model_name]["properties"][field]["anyOf"]} == {"number", "null"}

    assert {e["type"] for e in schemas["RecentInningResponse"]["properties"]["out"]["anyOf"]} == {
        "boolean",
        "null",
    }
    assert {e["type"] for e in schemas["RecentInningResponse"]["properties"]["season"]["anyOf"]} == {
        "string",
        "null",
    }
    assert {e["type"] for e in schemas["RecentInningResponse"]["properties"]["opponent"]["anyOf"]} == {
        "string",
        "null",
    }
    assert {e["type"] for e in schemas["PlayerVenueStatResponse"]["properties"]["venue"]["anyOf"]} == {
        "string",
        "null",
    }


def test_player_profile_nullable_fields_and_zero_denominators(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO players (player_id, player_name) VALUES "
                "('null_prof_p', 'No Stats Profile'), ('null_career_p', 'Zero Denom Player')"
            )
            cur.execute(
                "INSERT INTO matches (match_id, team_1, team_2, venue, season, match_date, scheduled_overs, outcome_type) VALUES "
                "(987001, 'Reds', 'Blues', NULL, NULL, '2026-06-01', 20, 'no_result')"
            )
            cur.execute(
                "INSERT INTO player_career_stats "
                "(player_id, player_name, matches, innings, not_outs, runs, balls_faced, highest_score, "
                "average, strike_rate, hundreds, fifties, thirties, ducks, fours, sixes, dot_balls, "
                "singles, doubles, triples, boundary_percentage, balls_per_boundary) VALUES "
                "('null_career_p', 'Zero Denom Player', 1, 0, 0, 0, 0, NULL, "
                "NULL, NULL, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, NULL, NULL)"
            )
            cur.execute(
                "INSERT INTO player_match_stats "
                "(match_id, player_id, player_name, season, venue, opponent, runs, balls_faced, "
                "fours, sixes, \"out\", strike_rate, dot_balls, singles, doubles, triples) VALUES "
                "(987001, 'null_career_p', 'Zero Denom Player', NULL, NULL, NULL, NULL, 0, "
                "0, 0, false, NULL, 0, 0, 0, 0)"
            )

        null_prof = client.get("/players/null_prof_p/profile")
        assert null_prof.status_code == 200
        assert null_prof.json() == {
            "player_id": "null_prof_p",
            "player_name": "No Stats Profile",
            "runs": None,
            "balls_faced": None,
            "fours": None,
            "sixes": None,
            "strike_rate": None,
        }

        career = client.get("/players/null_career_p/career")
        assert career.status_code == 200
        assert career.json() == {
            "player_id": "null_career_p",
            "player_name": "Zero Denom Player",
            "matches": 1,
            "innings": 0,
            "not_outs": 0,
            "runs": 0,
            "balls_faced": 0,
            "highest_score": None,
            "average": None,
            "strike_rate": None,
            "hundreds": 0,
            "fifties": 0,
            "thirties": 0,
            "ducks": 0,
            "fours": 0,
            "sixes": 0,
            "dot_balls": 0,
            "singles": 0,
            "doubles": 0,
            "triples": 0,
            "boundary_percentage": None,
            "balls_per_boundary": None,
        }

        recent = client.get("/players/null_career_p/recent-innings")
        assert recent.status_code == 200
        assert recent.json() == [
            {
                "season": None,
                "opponent": None,
                "runs": None,
                "balls_faced": 0,
                "strike_rate": None,
                "out": False,
            }
        ]
        assert recent.json()[0]["out"] is False

        assert client.get("/players/null_career_p/career-progression").json() == [
            {"match_id": 987001, "season": None, "runs": None}
        ]
        assert client.get("/players/null_career_p/opponents").json() == [
            {"opponent": None, "innings": 1, "runs": None, "average": None, "strike_rate": None}
        ]
        assert client.get("/players/null_career_p/season-stats").json() == [
            {
                "season": None,
                "innings": 1,
                "runs": None,
                "highest_score": None,
                "average": None,
                "strike_rate": None,
                "hundreds": 0,
                "fifties": 0,
            }
        ]
        assert client.get("/players/null_career_p/venues").json() == [
            {
                "venue": None,
                "innings": 1,
                "runs": None,
                "highest_score": None,
                "average": None,
                "strike_rate": None,
            }
        ]
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM player_match_stats WHERE player_id = 'null_career_p'")
            cur.execute("DELETE FROM player_career_stats WHERE player_id = 'null_career_p'")
            cur.execute("DELETE FROM matches WHERE match_id = 987001")
            cur.execute("DELETE FROM players WHERE player_id IN ('null_prof_p', 'null_career_p')")
        conn.close()


def test_all_78_application_routes_declare_explicit_response_model(client):
    from fastapi.routing import APIRoute

    framework_paths = {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}

    def collect_api_routes(routes):
        collected = []
        for route in routes:
            if isinstance(route, APIRoute):
                if route.path not in framework_paths:
                    collected.append(route)
            elif hasattr(route, "original_router"):
                collected.extend(collect_api_routes(route.original_router.routes))
        return collected

    app_routes = collect_api_routes(client.app.routes)
    assert len(app_routes) == 78
    missing = [f"{sorted(r.methods)} {r.path}" for r in app_routes if r.response_model is None]
    assert missing == []

    spec = client.app.openapi()
    operations = [
        (method.upper(), path, op)
        for path, item in spec["paths"].items()
        for method, op in item.items()
    ]
    assert len(operations) == 78
    for method, path, op in operations:
        schema = op["responses"]["200"]["content"]["application/json"]["schema"]
        if schema.get("type") == "array":
            assert "$ref" in schema["items"], f"Untyped array response for {method} {path}"
        else:
            assert "$ref" in schema, f"Untyped response for {method} {path}"


def test_leaderboards_expose_distinct_player_ids_for_duplicates_and_spelling_variants(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO teams (team_id, team_name) VALUES (9995, 'DupTeam'), (9996, 'DupOpp')"
            )
            cur.execute(
                "INSERT INTO team_aliases (original_name, canonical_name) VALUES "
                "('DupTeam', 'DupTeam'), ('DupOpp', 'DupOpp')"
            )
            cur.execute(
                "INSERT INTO players (player_id, player_name) VALUES "
                "('dup_1', 'Dup Name'), ('dup_2', 'Dup Name'), ('hist_1', 'Hist Spell')"
            )
            cur.execute(
                "INSERT INTO matches (match_id, team_1, team_2, season, match_date, scheduled_overs, outcome_type) VALUES "
                "(990001, 'DupTeam', 'DupOpp', '2025', '2025-04-01', 20, 'no_result'), "
                "(990002, 'DupTeam', 'DupOpp', '2026', '2026-04-01', 20, 'no_result')"
            )
            # Use distinct per-match spellings for duplicate-name players and historical variant for hist_1.
            cur.execute(
                "INSERT INTO match_squads (match_id, team_name, player_id, player_name) VALUES "
                "(990001, 'DupTeam', 'dup_1', 'Dup Name'), "
                "(990002, 'DupTeam', 'dup_2', 'Dup Name'), "
                "(990001, 'DupTeam', 'hist_1', 'H. Spell'), "
                "(990002, 'DupTeam', 'hist_1', 'Hist Spell')"
            )
            cur.execute(
                "INSERT INTO player_match_stats "
                "(match_id, player_id, player_name, season, opponent, runs, balls_faced, "
                "fours, sixes, \"out\", strike_rate, dot_balls, singles, doubles, triples) VALUES "
                "(990001, 'dup_1', 'Dup Name', '2025', 'DupOpp', 120, 60, 10, 5, false, 200.00, 0, 10, 0, 0), "
                "(990002, 'dup_2', 'Dup Name', '2026', 'DupOpp', 80, 50, 8, 2, true, 160.00, 0, 10, 0, 0), "
                "(990001, 'hist_1', 'H. Spell', '2025', 'DupOpp', 60, 40, 6, 1, true, 150.00, 0, 10, 0, 0), "
                "(990002, 'hist_1', 'Hist Spell', '2026', 'DupOpp', 40, 20, 4, 2, false, 200.00, 0, 4, 0, 0)"
            )
            cur.execute(
                "INSERT INTO deliveries "
                "(delivery_id, match_id, innings_number, batting_team, over_number, ball_number, "
                "batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides, noballs, byes, legbyes, penalty, delivery_seq) VALUES "
                "(9900001, 990001, 1, 'DupTeam', 0, 1, 'Dup Name', 'H. Spell', 'Xavier', 120, 0, 120, 0, 0, 0, 0, 0, 1), "
                "(9900002, 990001, 1, 'DupTeam', 0, 2, 'H. Spell', 'Dup Name', 'Xavier', 60, 0, 60, 0, 0, 0, 0, 0, 2), "
                "(9900003, 990002, 1, 'DupTeam', 0, 1, 'Dup Name', 'Hist Spell', 'Xavier', 80, 0, 80, 0, 0, 0, 0, 0, 1), "
                "(9900004, 990002, 1, 'DupTeam', 0, 2, 'Hist Spell', 'Dup Name', 'Xavier', 40, 0, 40, 0, 0, 0, 0, 0, 2), "
                "(9900005, 990001, 2, 'DupOpp', 0, 1, 'Alpha', 'Bravo', 'Dup Name', 0, 0, 0, 0, 0, 0, 0, 0, 1), "
                "(9900006, 990001, 2, 'DupOpp', 0, 2, 'Alpha', 'Bravo', 'H. Spell', 0, 0, 0, 0, 0, 0, 0, 0, 2), "
                "(9900007, 990002, 2, 'DupOpp', 0, 1, 'Alpha', 'Bravo', 'Dup Name', 0, 0, 0, 0, 0, 0, 0, 0, 1), "
                "(9900008, 990002, 2, 'DupOpp', 0, 2, 'Alpha', 'Bravo', 'Hist Spell', 0, 0, 0, 0, 0, 0, 0, 0, 2)"
            )
            cur.execute(
                "INSERT INTO deliveries (match_id, innings_number, batting_team, over_number, ball_number, "
                "batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides, noballs, byes, legbyes, penalty, delivery_seq) VALUES "
                "(990001,2,'DupOpp',0,2,'Bravo','Alpha','Dup Name',0,0,0,0,0,0,0,0,3), "
                "(990001,2,'DupOpp',0,3,'Charlie','Alpha','H. Spell',0,0,0,0,0,0,0,0,4)"
            )
            cur.execute(
                "INSERT INTO wickets "
                "(wicket_id, match_id, innings_number, batting_team, over_number, ball_number, "
                "batter_out, bowler, kind_of_wicket, delivery_seq, wicket_event_seq) VALUES "
                "(9900001, 990001, 2, 'DupOpp', 0, 1, 'Alpha', 'Dup Name', 'bowled', 1, 1), "
                "(9900002, 990001, 2, 'DupOpp', 0, 2, 'Bravo', 'Dup Name', 'caught', 3, 1), "
                "(9900003, 990001, 2, 'DupOpp', 0, 3, 'Charlie', 'H. Spell', 'bowled', 4, 1), "
                "(9900004, 990002, 2, 'DupOpp', 0, 1, 'Alpha', 'Dup Name', 'bowled', 1, 1), "
                "(9900005, 990002, 2, 'DupOpp', 0, 2, 'Bravo', 'Hist Spell', 'bowled', 2, 1)"
            )
            cur.execute("REFRESH MATERIALIZED VIEW player_stats")

        top_batters = client.get("/analytics/top-batters", params={"limit": 50}).json()
        assert [(r["player_id"], r["batter"], r["runs"]) for r in top_batters[:3]] == [
            ("dup_1", "Dup Name", 120),
            ("hist_1", "Hist Spell", 100),
            ("dup_2", "Dup Name", 80),
        ]
        orange = client.get("/analytics/orange-cap").json()
        assert [(r["player_id"], r["batter"], r["runs"]) for r in orange[:3]] == [
            ("dup_1", "Dup Name", 120),
            ("hist_1", "Hist Spell", 100),
            ("dup_2", "Dup Name", 80),
        ]

        top_bowlers = client.get("/analytics/top-bowlers").json()
        assert [(r["player_id"], r["bowler"], r["wickets"], r["matches"]) for r in top_bowlers[:3]] == [
            ("dup_1", "Dup Name", 2, 1),
            ("hist_1", "Hist Spell", 2, 2),
            ("b1", "Xavier", 2, 2),
        ]
        assert (top_bowlers[3]["player_id"], top_bowlers[3]["bowler"], top_bowlers[3]["wickets"]) == (
            "dup_2",
            "Dup Name",
            1,
        )

        purple = client.get("/analytics/purple-cap").json()
        assert [(r["player_id"], r["bowler"], r["wickets"]) for r in purple[:4]] == [
            ("dup_1", "Dup Name", 2),
            ("hist_1", "Hist Spell", 2),
            ("b1", "Xavier", 2),
            ("dup_2", "Dup Name", 1),
        ]

        team_bat = client.get("/teams/DupTeam/stats").json()
        assert team_bat == [
            {"player_id": "dup_1", "batter": "Dup Name", "runs": 120},
            {"player_id": "hist_1", "batter": "Hist Spell", "runs": 100},
            {"player_id": "dup_2", "batter": "Dup Name", "runs": 80},
        ]

        team_bowl = client.get("/teams/DupTeam/bowlers").json()
        assert team_bowl == [
            {"player_id": "dup_1", "bowler": "Dup Name", "wickets": 2},
            {"player_id": "hist_1", "bowler": "Hist Spell", "wickets": 2},
            {"player_id": "dup_2", "bowler": "Dup Name", "wickets": 1},
        ]
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM wickets WHERE match_id IN (990001, 990002)")
            cur.execute("DELETE FROM deliveries WHERE match_id IN (990001, 990002)")
            cur.execute("DELETE FROM player_match_stats WHERE match_id IN (990001, 990002)")
            cur.execute("DELETE FROM match_squads WHERE match_id IN (990001, 990002)")
            cur.execute("DELETE FROM matches WHERE match_id IN (990001, 990002)")
            cur.execute("DELETE FROM players WHERE player_id IN ('dup_1', 'dup_2', 'hist_1')")
            cur.execute("DELETE FROM team_aliases WHERE original_name IN ('DupTeam', 'DupOpp')")
            cur.execute("DELETE FROM teams WHERE team_id IN (9995, 9996)")
            cur.execute("REFRESH MATERIALIZED VIEW player_stats")
        conn.close()


def test_scorecard_match_scoped_ids_spellings_and_unresolved_players(client, database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO players (player_id, player_name) VALUES "
                "('sc_same_1', 'Same Name'), ('sc_same_2', 'Same Name'), ('sc_hist', 'Hist Full')"
            )
            cur.execute(
                "INSERT INTO matches (match_id, team_1, team_2, season, match_date, scheduled_overs, outcome_type) VALUES "
                "(991001, 'Reds', 'Blues', '2025', '2025-05-01', 20, 'no_result'), "
                "(991002, 'Reds', 'Blues', '2026', '2026-05-01', 20, 'no_result')"
            )
            cur.execute(
                "INSERT INTO match_squads (match_id, team_name, player_id, player_name) VALUES "
                "(991001, 'Reds', 'sc_same_1', 'Same Name'), "
                "(991001, 'Reds', 'sc_hist', 'H. Variant'), "
                "(991002, 'Reds', 'sc_same_2', 'Same Name')"
            )
            cur.execute(
                "INSERT INTO deliveries "
                "(delivery_id, match_id, innings_number, batting_team, over_number, ball_number, "
                "batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides, noballs, byes, legbyes, penalty, delivery_seq) VALUES "
                "(9910001, 991001, 1, 'Reds', 0, 1, 'Same Name', 'H. Variant', 'Unmapped Bowler', 4, 0, 4, 0, 0, 0, 0, 0, 1), "
                "(9910002, 991001, 1, 'Reds', 0, 2, 'Unmapped Batter', 'H. Variant', 'Unmapped Bowler', 2, 0, 2, 0, 0, 0, 0, 0, 2), "
                "(9910003, 991002, 1, 'Reds', 0, 1, 'Same Name', 'Same Name', 'Xavier', 6, 0, 6, 0, 0, 0, 0, 0, 1)"
            )
            cur.execute(
                "INSERT INTO wickets "
                "(wicket_id, match_id, innings_number, batting_team, over_number, ball_number, "
                "batter_out, bowler, kind_of_wicket, delivery_seq, wicket_event_seq) VALUES "
                "(9910001, 991001, 1, 'Reds', 0, 1, 'Same Name', 'Unmapped Bowler', 'bowled', 1, 1)"
            )

        sc1_resp = client.get("/matches/991001/scorecard")
        assert sc1_resp.status_code == 200
        sc1 = sc1_resp.json()
        assert sc1["innings"][0]["runs"] == 6
        assert sc1["innings"][0]["wickets"] == 1
        assert sc1["batting"] == [
            {"innings_number": 1, "player_id": "sc_same_1", "batter": "Same Name", "runs": 4, "balls": 1},
            {"innings_number": 1, "player_id": None, "batter": "Unmapped Batter", "runs": 2, "balls": 1},
            {"innings_number": 1, "player_id": "sc_hist", "batter": "H. Variant", "runs": 0, "balls": 0},
        ]
        assert sc1["wickets"] == [
            {
                "innings_number": 1,
                "batter_out_id": "sc_same_1",
                "batter_out": "Same Name",
                "bowler_id": None,
                "bowler": "Unmapped Bowler",
                "kind_of_wicket": "bowled",
            }
        ]

        sc2_resp = client.get("/matches/991002/scorecard")
        assert sc2_resp.status_code == 200
        sc2 = sc2_resp.json()
        assert sc2["batting"] == [
            {"innings_number": 1, "player_id": "sc_same_2", "batter": "Same Name", "runs": 6, "balls": 1},
        ]
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM wickets WHERE match_id IN (991001, 991002)")
            cur.execute("DELETE FROM deliveries WHERE match_id IN (991001, 991002)")
            cur.execute("DELETE FROM match_squads WHERE match_id IN (991001, 991002)")
            cur.execute("DELETE FROM matches WHERE match_id IN (991001, 991002)")
            cur.execute("DELETE FROM players WHERE player_id IN ('sc_same_1', 'sc_same_2', 'sc_hist')")
        conn.close()
