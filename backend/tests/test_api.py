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
