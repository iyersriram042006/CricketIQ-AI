"""Step 3C regression tests for batting analytics endpoints and legacy player API fixes."""
import psycopg2
import pytest

OVERVIEW_KEYS = {
    "player_id",
    "player_name",
    "matches",
    "innings",
    "not_outs",
    "dismissals",
    "runs",
    "balls_faced",
    "highest_score",
    "highest_score_not_out",
    "average",
    "strike_rate",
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
    "dot_ball_percentage",
    "boundary_percentage",
    "boundary_run_percentage",
    "balls_per_boundary",
}

SPLIT_KEYS = {
    "innings",
    "not_outs",
    "dismissals",
    "runs",
    "balls_faced",
    "highest_score",
    "highest_score_not_out",
    "average",
    "strike_rate",
    "hundreds",
    "fifties",
    "thirties",
    "ducks",
    "fours",
    "sixes",
    "dot_balls",
    "dot_ball_percentage",
    "boundary_percentage",
    "boundary_run_percentage",
    "balls_per_boundary",
}

INNINGS_ENTRY_KEYS = {
    "match_id",
    "match_date",
    "season",
    "batting_team",
    "opponent",
    "venue",
    "innings_number",
    "innings_type",
    "batting_position",
    "batting_position_basis",
    "is_position_ambiguous",
    "runs",
    "balls_faced",
    "fours",
    "sixes",
    "strike_rate",
    "not_out",
    "dismissal_type",
    "is_shortened_innings",
}

BATTING_ENDPOINTS = (
    "/players/{pid}/batting/overview",
    "/players/{pid}/batting/seasons",
    "/players/{pid}/batting/positions",
    "/players/{pid}/batting/dismissals",
    "/players/{pid}/batting/innings-type",
    "/players/{pid}/batting/opponents",
    "/players/{pid}/batting/venues",
    "/players/{pid}/batting/innings",
)


def _is_strict_int(value):
    return type(value) is int


def _is_float_or_none(value):
    return value is None or type(value) is float


def _assert_split_types(row):
    for key in (
        "innings",
        "not_outs",
        "dismissals",
        "runs",
        "balls_faced",
        "hundreds",
        "fifties",
        "thirties",
        "ducks",
        "fours",
        "sixes",
        "dot_balls",
    ):
        assert _is_strict_int(row[key]), f"{key}={row[key]!r}"
    assert row["highest_score"] is None or _is_strict_int(row["highest_score"])
    assert row["highest_score_not_out"] is None or type(row["highest_score_not_out"]) is bool
    for key in (
        "average",
        "strike_rate",
        "dot_ball_percentage",
        "boundary_percentage",
        "boundary_run_percentage",
        "balls_per_boundary",
    ):
        assert _is_float_or_none(row[key]), f"{key}={row[key]!r}"


def _cleanup_synthetic(conn, match_ids):
    with conn.cursor() as cur:
        cur.execute("DELETE FROM wicket_fielders WHERE fielder_id = 'ba_sub'")
        cur.execute("DELETE FROM wickets WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute("DELETE FROM deliveries WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute("DELETE FROM player_match_stats WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute(
            "DELETE FROM player_career_stats WHERE player_id IN "
            "('ba_star', 'ba_zero', 'ba_gduck', 'ba_dnb', 'ba_page')"
        )
        cur.execute("DELETE FROM match_innings WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute("DELETE FROM match_squads WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute("DELETE FROM matches WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute(
            "DELETE FROM players WHERE player_id IN "
            "('ba_star', 'ba_zero', 'ba_gduck', 'ba_sub', 'ba_dnb', 'ba_off', 'ba_page')"
        )
        cur.execute(
            "DELETE FROM team_aliases WHERE original_name IN "
            "('Old Lions', 'Modern Lions', 'Old Tigers', 'Modern Tigers')"
        )
        cur.execute(
            "DELETE FROM teams WHERE team_id IN (9951, 9952)"
        )
        cur.execute(
            "DELETE FROM venue_aliases WHERE original_name IN ('Legacy Park', 'Modern Park')"
        )
        cur.execute("DELETE FROM venues WHERE venue_id = 9951")


@pytest.fixture
def synthetic_batting(database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    match_ids = [995001, 995002, 995003, 995004, *range(995100, 995155)]
    _cleanup_synthetic(conn, match_ids)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO teams (team_id, team_name) VALUES "
                "(9951, 'Modern Lions'), (9952, 'Modern Tigers')"
            )
            cur.execute(
                "INSERT INTO team_aliases (original_name, canonical_name) VALUES "
                "('Old Lions', 'Modern Lions'), ('Modern Lions', 'Modern Lions'), "
                "('Old Tigers', 'Modern Tigers'), ('Modern Tigers', 'Modern Tigers')"
            )
            cur.execute("INSERT INTO venues (venue_id, venue_name) VALUES (9951, 'Modern Park')")
            cur.execute(
                "INSERT INTO venue_aliases (original_name, canonical_name) VALUES "
                "('Legacy Park', 'Modern Park'), ('Modern Park', 'Modern Park')"
            )
            cur.execute(
                "INSERT INTO players (player_id, player_name) VALUES "
                "('ba_star', 'Star Batter'), "
                "('ba_zero', 'Zero Batter'), "
                "('ba_gduck', 'Golden Duck'), "
                "('ba_sub', 'Sub Fielder'), "
                "('ba_dnb', 'Did Not Bat'), "
                "('ba_off', 'Official Only'), "
                "('ba_page', 'Paged Batter')"
            )

            # Match 995001: historical alias teams & venue, regular full_20
            # Match 995002: modern canonical teams & venue, shortened innings
            # Match 995003: tied highest score (50 out), retired out dismissal
            # Match 995004: Super Over row must be absent from aggregates; holds sub fielder wicket
            cur.execute(
                "INSERT INTO matches "
                "(match_id, team_1, team_2, venue, city, season, toss_winner, toss_decision, "
                "match_winner, match_date, scheduled_overs, outcome_type, result_method, eliminator_team) VALUES "
                "(995001, 'Old Lions', 'Old Tigers', 'Legacy Park', 'City', '2020/21', "
                "'Old Lions', 'bat', 'Old Lions', '2020-10-01', 20, 'winner', NULL, NULL), "
                "(995002, 'Modern Lions', 'Modern Tigers', 'Modern Park', 'City', '2021', "
                "'Modern Tigers', 'field', 'Modern Lions', '2021-04-05', 10, 'winner', 'D/L', NULL), "
                "(995003, 'Modern Lions', 'Modern Tigers', 'Modern Park', 'City', '2022', "
                "'Modern Lions', 'bat', 'Modern Tigers', '2022-04-10', 20, 'winner', NULL, NULL), "
                "(995004, 'Modern Lions', 'Modern Tigers', 'Modern Park', 'City', '2023', "
                "'Modern Lions', 'bat', 'Modern Lions', '2023-04-12', 20, 'winner', NULL, NULL)"
            )
            cur.execute(
                "INSERT INTO match_innings "
                "(match_id, innings_number, batting_team, is_super_over, completed_legal_balls, "
                "wickets_fallen, is_all_out, has_miscounted_overs, miscounted_over_numbers, phase_eligibility) VALUES "
                "(995001, 1, 'Old Lions', FALSE, 120, 4, FALSE, FALSE, '{}', 'full_20'), "
                "(995001, 2, 'Old Tigers', FALSE, 110, 10, TRUE, FALSE, '{}', 'full_20'), "
                "(995002, 1, 'Modern Lions', FALSE, 60, 2, FALSE, FALSE, '{}', 'shortened'), "
                "(995002, 2, 'Modern Tigers', FALSE, 55, 3, FALSE, FALSE, '{}', 'shortened'), "
                "(995003, 1, 'Modern Lions', FALSE, 120, 5, FALSE, FALSE, '{}', 'full_20'), "
                "(995003, 2, 'Modern Tigers', FALSE, 118, 4, FALSE, FALSE, '{}', 'full_20'), "
                "(995004, 1, 'Modern Lions', FALSE, 120, 3, FALSE, FALSE, '{}', 'full_20'), "
                "(995004, 2, 'Modern Tigers', FALSE, 120, 5, FALSE, FALSE, '{}', 'full_20')"
            )
            cur.execute(
                "INSERT INTO match_squads (match_id, team_name, player_id, player_name) VALUES "
                "(995001, 'Old Lions', 'ba_star', 'Star Batter'), "
                "(995001, 'Old Lions', 'ba_zero', 'Zero Batter'), "
                "(995001, 'Old Lions', 'ba_gduck', 'Golden Duck'), "
                "(995001, 'Old Lions', 'ba_dnb', 'Did Not Bat'), "
                "(995002, 'Modern Lions', 'ba_star', 'Star Batter'), "
                "(995003, 'Modern Lions', 'ba_star', 'Star Batter'), "
                "(995004, 'Modern Lions', 'ba_star', 'Star Batter')"
            )
            # Substitute-only fielder (not in match_squads!)
            from conftest import insert_synthetic_delivery_for_wicket
            insert_synthetic_delivery_for_wicket(cur, 995004, 2, "Modern Tigers", 1, 1, "Someone", "Bowler")
            cur.execute(
                "INSERT INTO wickets "
                "(wicket_id, match_id, innings_number, batting_team, over_number, ball_number, "
                "batter_out, bowler, fielder, kind_of_wicket, delivery_seq, wicket_event_seq) VALUES "
                "(9950001, 995004, 2, 'Modern Tigers', 1, 1, 'Someone', 'Bowler', 'Sub Fielder', 'caught', 11, 1)"
            )
            cur.execute(
                "INSERT INTO wicket_fielders (wicket_id, fielder_seq, fielder_id, fielder_name, is_substitute) VALUES "
                "(9950001, 1, 'ba_sub', 'Sub Fielder', TRUE)"
            )

            # ba_star:
            # - 995001: 50* (25 balls, 4x4, 2x6, 5 dots) vs Old Tigers at Legacy Park, inn 1, pos 1 opening_striker
            # - 995002 (shortened): 30 (20 balls, 2x4, 1x6, 4 dots) retired out vs Modern Tigers, inn 1, pos 3 ambiguous_simultaneous
            # - 995003: 50 (40 balls, 3x4, 1x6, 10 dots) caught vs Modern Tigers, inn 1, pos 4 dismissed_only
            # Total: matches=4, innings=3, not_outs=1, dismissals=2, runs=130, balls=85, hs=50 (not_out=True!)
            cur.execute(
                "INSERT INTO player_match_stats "
                "(match_id, player_id, player_name, season, venue, opponent, runs, balls_faced, "
                "fours, sixes, out, dismissal_type, strike_rate, dot_balls, singles, doubles, triples, "
                "innings_number, batting_position, batting_position_basis, is_shortened_innings) VALUES "
                "(995001, 'ba_star', 'Star Batter', '2020/21', 'Legacy Park', 'Old Tigers', "
                "50, 25, 4, 2, FALSE, NULL, 200.00, 5, 10, 4, 0, 1, 1, 'opening_striker', FALSE), "
                "(995002, 'ba_star', 'Star Batter', '2021', 'Modern Park', 'Modern Tigers', "
                "30, 20, 2, 1, TRUE, 'retired out', 150.00, 4, 10, 3, 0, 1, 3, 'ambiguous_simultaneous', TRUE), "
                "(995003, 'ba_star', 'Star Batter', '2022', 'Modern Park', 'Modern Tigers', "
                "50, 40, 3, 1, TRUE, 'caught', 125.00, 10, 20, 4, 1, 1, 4, 'dismissed_only', FALSE), "
                # ba_zero: 0 runs off 5 balls, dismissed -> average=0.0, sr=0.0, boundary_run_pct=None, balls_per_bdy=None
                "(995001, 'ba_zero', 'Zero Batter', '2020/21', 'Legacy Park', 'Old Tigers', "
                "0, 5, 0, 0, TRUE, 'bowled', 0.00, 5, 0, 0, 0, 1, 2, 'opening_non_striker', FALSE), "
                # ba_gduck: golden duck after wide -> 0 off 1, first_seen_batter
                "(995001, 'ba_gduck', 'Golden Duck', '2020/21', 'Legacy Park', 'Old Tigers', "
                "0, 1, 0, 0, TRUE, 'lbw', 0.00, 1, 0, 0, 0, 1, 3, 'first_seen_batter', FALSE)"
            )
            cur.execute(
                "INSERT INTO player_career_stats "
                "(player_id, player_name, matches, innings, not_outs, runs, balls_faced, "
                "highest_score, highest_score_not_out, average, strike_rate, hundreds, fifties, "
                "thirties, ducks, fours, sixes, dot_balls, singles, doubles, triples, "
                "boundary_percentage, balls_per_boundary, runs_per_match, runs_per_innings) VALUES "
                "('ba_star', 'Star Batter', 4, 3, 1, 130, 85, 50, TRUE, 65.00, 152.94, 0, 2, 1, 0, "
                "9, 4, 19, 40, 11, 1, 15.29, 6.54, 32.50, 43.33), "
                "('ba_zero', 'Zero Batter', 1, 1, 0, 0, 5, 0, FALSE, 0.00, 0.00, 0, 0, 0, 1, "
                "0, 0, 5, 0, 0, 0, 0.00, NULL, 0.00, 0.00), "
                "('ba_gduck', 'Golden Duck', 1, 1, 0, 0, 1, 0, FALSE, 0.00, 0.00, 0, 0, 0, 1, "
                "0, 0, 1, 0, 0, 0, 0.00, NULL, 0.00, 0.00), "
                "('ba_dnb', 'Did Not Bat', 1, 0, 0, 0, 0, NULL, NULL, NULL, NULL, 0, 0, 0, 0, "
                "0, 0, 0, 0, 0, 0, NULL, NULL, 0.00, NULL)"
            )

            # 55 innings for pagination & deterministic tie-break tests on ba_page
            for offset in range(55):
                mid = 995100 + offset
                # Group dates in pairs to exercise match_id tie-breaking.
                day = 1 + (offset // 2)
                season = "2024" if offset < 30 else "2025"
                inn_num = 1 if offset % 2 == 0 else 2
                opp = "Old Tigers" if offset % 3 == 0 else "Modern Tigers"
                ven = "Legacy Park" if offset % 4 == 0 else "Modern Park"
                bat_team = "Old Lions" if offset % 5 == 0 else "Modern Lions"
                is_out = offset % 3 != 0
                d_type = ("caught" if offset % 2 == 0 else "bowled") if is_out else None
                shortened = offset >= 50
                runs = offset
                balls = 10 + (offset % 15)
                cur.execute(
                    "INSERT INTO matches "
                    "(match_id, team_1, team_2, venue, city, season, toss_winner, toss_decision, "
                    "match_winner, match_date, scheduled_overs, outcome_type, result_method, eliminator_team) "
                    "VALUES (%s, %s, %s, %s, 'City', %s, %s, 'bat', %s, %s, 20, 'winner', NULL, NULL)",
                    (mid, bat_team, opp, ven, season, bat_team, bat_team, f"{season}-04-{day:02d}"),
                )
                cur.execute(
                    "INSERT INTO match_innings "
                    "(match_id, innings_number, batting_team, is_super_over, completed_legal_balls, "
                    "wickets_fallen, is_all_out, has_miscounted_overs, miscounted_over_numbers, phase_eligibility) "
                    "VALUES (%s, %s, %s, FALSE, 120, 4, FALSE, FALSE, '{}', %s)",
                    (mid, inn_num, bat_team, "shortened" if shortened else "full_20"),
                )
                cur.execute(
                    "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
                    "VALUES (%s, %s, 'ba_page', 'Paged Batter')",
                    (mid, bat_team),
                )
                cur.execute(
                    "INSERT INTO player_match_stats "
                    "(match_id, player_id, player_name, season, venue, opponent, runs, balls_faced, "
                    "fours, sixes, out, dismissal_type, strike_rate, dot_balls, singles, doubles, triples, "
                    "innings_number, batting_position, batting_position_basis, is_shortened_innings) "
                    "VALUES (%s, 'ba_page', 'Paged Batter', %s, %s, %s, %s, %s, 0, 0, %s, %s, "
                    "%s, 0, 0, 0, 0, %s, 1, 'opening_striker', %s)",
                    (
                        mid,
                        season,
                        ven,
                        opp,
                        runs,
                        balls,
                        is_out,
                        d_type,
                        round(100.0 * runs / balls, 2),
                        inn_num,
                        shortened,
                    ),
                )
            cur.execute(
                "INSERT INTO player_career_stats (player_id, player_name, matches, innings, not_outs, runs, balls_faced) "
                "VALUES ('ba_page', 'Paged Batter', 55, 55, 19, 1485, 930)"
            )
        yield
    finally:
        _cleanup_synthetic(conn, match_ids)
        conn.close()


def test_legacy_recent_innings_uses_canonical_opponent(client, synthetic_batting):
    resp = client.get("/players/ba_star/recent-innings")
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 3
    for row in rows:
        assert set(row.keys()) == {"season", "opponent", "runs", "balls_faced", "strike_rate", "out"}
    assert [row["opponent"] for row in rows] == ["Modern Tigers", "Modern Tigers", "Modern Tigers"]


def test_legacy_vs_bowler_canonical_name_and_semantics(client):
    by_name = client.get("/players/a1/vs-bowler", params={"bowler": "Xavier"})
    by_id = client.get("/players/a1/vs-bowler", params={"bowler": "b1"})
    assert by_name.status_code == 200
    assert by_id.status_code == 200
    assert by_name.json() == by_id.json()
    assert by_id.json()["bowler_id"] == "b1"
    assert by_id.json()["bowler"] == "Xavier"
    assert (by_id.json()["balls"], by_id.json()["runs"], by_id.json()["dismissals"]) == (3, 4, 1)

    zero_by_id = client.get("/players/a4/vs-bowler", params={"bowler": "b1"})
    assert zero_by_id.status_code == 200
    assert zero_by_id.json()["bowler_id"] == "b1"
    assert zero_by_id.json()["bowler"] == "Xavier"
    assert zero_by_id.json()["balls"] == 0
    assert zero_by_id.json()["average"] is None
    assert zero_by_id.json()["strike_rate"] is None

    assert client.get("/players/a1/vs-bowler", params={"bowler": "Harmeet"}).status_code == 409
    assert client.get("/players/a1/vs-bowler", params={"bowler": "no_such_bowler"}).status_code == 404
    assert client.get("/players/missing/vs-bowler", params={"bowler": "b1"}).status_code == 404
    assert client.get("/players/a1/vs-bowler", params={"bowler": "   "}).status_code == 422


def test_eligibility_unknown_and_officials_only(client, synthetic_batting):
    # Legacy /players/{id} and /player/{id} keep returning 200 for officials-only rows in players.
    assert client.get("/players/ba_off").status_code == 200
    assert client.get("/player/ba_off").status_code == 200

    for template in BATTING_ENDPOINTS:
        assert client.get(template.format(pid="does_not_exist")).status_code == 404
        assert client.get(template.format(pid="ba_off")).status_code == 404
        assert client.get(template.format(pid="u1")).status_code == 404
        assert client.get(template.format(pid="' OR 1=1--")).status_code == 404


def test_substitute_only_and_squad_non_batter_empty_responses(client, synthetic_batting):
    for pid, expected_matches in (("ba_sub", 0), ("ba_dnb", 1)):
        ov = client.get(f"/players/{pid}/batting/overview")
        assert ov.status_code == 200
        body = ov.json()
        assert set(body.keys()) == OVERVIEW_KEYS
        _assert_split_types(body)
        assert body["player_id"] == pid
        assert body["matches"] == expected_matches
        assert body["innings"] == 0
        assert body["runs"] == 0
        assert body["balls_faced"] == 0
        assert body["highest_score"] is None
        assert body["highest_score_not_out"] is None
        assert body["average"] is None
        assert body["strike_rate"] is None
        assert body["dot_ball_percentage"] is None
        assert body["boundary_percentage"] is None
        assert body["boundary_run_percentage"] is None
        assert body["balls_per_boundary"] is None

        dis = client.get(f"/players/{pid}/batting/dismissals")
        assert dis.status_code == 200
        dbody = dis.json()
        assert dbody["innings"] == 0
        assert dbody["not_outs"] == 0
        assert dbody["dismissals"] == 0
        assert dbody["dismissals_percentage_of_innings"] is None
        assert dbody["not_outs_percentage_of_innings"] is None
        assert dbody["breakdown"] == []

        for suffix in ("seasons", "positions", "innings-type", "opponents", "venues"):
            resp = client.get(f"/players/{pid}/batting/{suffix}")
            assert resp.status_code == 200
            assert resp.json() == []

        hist = client.get(f"/players/{pid}/batting/innings")
        assert hist.status_code == 200
        assert hist.headers["X-Total-Count"] == "0"
        assert hist.json() == []


def test_overview_splits_aliases_shortened_and_ambiguous_positions(client, synthetic_batting):
    ov = client.get("/players/ba_star/batting/overview").json()
    assert set(ov.keys()) == OVERVIEW_KEYS
    _assert_split_types(ov)
    assert ov["matches"] == 4
    assert ov["innings"] == 3
    assert ov["not_outs"] == 1
    assert ov["dismissals"] == 2
    assert ov["runs"] == 130
    assert ov["balls_faced"] == 85
    # Tied 50s (one not out, one out) -> highest_score_not_out is True
    assert ov["highest_score"] == 50
    assert ov["highest_score_not_out"] is True
    assert ov["average"] == 65.0
    assert ov["strike_rate"] == 152.94
    assert ov["dot_ball_percentage"] == 22.35
    assert ov["boundary_percentage"] == 15.29
    # 9*4 + 4*6 = 60 / 130 = 46.15%
    assert ov["boundary_run_percentage"] == 46.15
    assert ov["balls_per_boundary"] == 6.54

    # Seasons chronological ASC & include_shortened toggle
    seasons_all = client.get("/players/ba_star/batting/seasons").json()
    assert [s["season"] for s in seasons_all] == ["2020/21", "2021", "2022"]
    for row in seasons_all:
        assert set(row.keys()) == SPLIT_KEYS | {"season"}
        _assert_split_types(row)
    seasons_full = client.get("/players/ba_star/batting/seasons", params={"include_shortened": "false"}).json()
    assert [s["season"] for s in seasons_full] == ["2020/21", "2022"]

    # Ambiguous positions separated from exact positions
    pos = client.get("/players/ba_star/batting/positions").json()
    assert len(pos) == 2
    assert set(pos[0].keys()) == SPLIT_KEYS | {"batting_position", "attribution_status", "attribution_bases"}
    assert pos[0]["batting_position"] == 1
    assert pos[0]["attribution_status"] == "exact"
    assert pos[0]["attribution_bases"] == ["opening_striker"]
    assert pos[1]["batting_position"] is None
    assert pos[1]["attribution_status"] == "ambiguous"
    assert pos[1]["attribution_bases"] == ["ambiguous_simultaneous", "dismissed_only"]
    assert pos[1]["innings"] == 2
    pos_full = client.get("/players/ba_star/batting/positions", params={"include_shortened": "false"}).json()
    assert pos_full[1]["attribution_bases"] == ["dismissed_only"]
    assert pos_full[1]["innings"] == 1

    # Dismissals include 'retired out', exclude non-dismissals, and reconcile with innings - not_outs
    dis = client.get("/players/ba_star/batting/dismissals").json()
    assert dis["innings"] == 3
    assert dis["not_outs"] == 1
    assert dis["dismissals"] == 2
    assert dis["dismissals_percentage_of_innings"] == 66.67
    assert dis["not_outs_percentage_of_innings"] == 33.33
    assert sum(e["count"] for e in dis["breakdown"]) == dis["dismissals"] == dis["innings"] - dis["not_outs"]
    assert dis["breakdown"] == [
        {
            "dismissal_type": "caught",
            "count": 1,
            "percentage_of_dismissals": 50.0,
            "percentage_of_innings": 33.33,
        },
        {
            "dismissal_type": "retired out",
            "count": 1,
            "percentage_of_dismissals": 50.0,
            "percentage_of_innings": 33.33,
        },
    ]

    # Opponents and venues collapse aliases into canonical names
    opps = client.get("/players/ba_star/batting/opponents").json()
    assert len(opps) == 1
    assert opps[0]["opponent"] == "Modern Tigers"
    assert opps[0]["innings"] == 3
    assert opps[0]["runs"] == 130
    assert opps[0]["highest_score_not_out"] is True

    venues = client.get("/players/ba_star/batting/venues").json()
    assert len(venues) == 1
    assert venues[0]["venue"] == "Modern Park"
    assert venues[0]["innings"] == 3
    assert venues[0]["runs"] == 130

    # Innings type
    itype = client.get("/players/ba_star/batting/innings-type").json()
    assert len(itype) == 1
    assert itype[0]["innings_type"] == "batting_first"
    assert itype[0]["innings_number"] == 1
    assert itype[0]["innings"] == 3


def test_real_fixture_edge_cases_super_over_retired_hurt_diamond_duck_duplicates(client):
    # Alpha (a1): Super Over 6+caught excluded; non-boundary 4 counted as runs but not fours; bowled after wide
    a1_ov = client.get("/players/a1/batting/overview").json()
    assert (a1_ov["matches"], a1_ov["innings"], a1_ov["not_outs"], a1_ov["dismissals"]) == (2, 2, 1, 1)
    assert (a1_ov["runs"], a1_ov["balls_faced"], a1_ov["fours"], a1_ov["sixes"]) == (4, 3, 0, 0)
    assert a1_ov["boundary_percentage"] == 0.0
    assert a1_ov["boundary_run_percentage"] == 0.0
    assert a1_ov["balls_per_boundary"] is None
    assert a1_ov["average"] == 4.0

    # Bravo (a2): retired hurt in match 1 is NOT a dismissal; bowled for 0 in match 2 is a duck
    a2_dis = client.get("/players/a2/batting/dismissals").json()
    assert (a2_dis["innings"], a2_dis["not_outs"], a2_dis["dismissals"]) == (2, 1, 1)
    assert [e["dismissal_type"] for e in a2_dis["breakdown"]] == ["bowled"]
    a2_ov = client.get("/players/a2/batting/overview").json()
    assert a2_ov["ducks"] == 1

    # Charlie (a3): diamond duck (0 runs, 0 balls faced, run out -> dismissed_only)
    a3_ov = client.get("/players/a3/batting/overview").json()
    assert (a3_ov["innings"], a3_ov["dismissals"], a3_ov["runs"], a3_ov["balls_faced"], a3_ov["ducks"]) == (1, 1, 0, 0, 1)
    assert a3_ov["average"] == 0.0
    assert a3_ov["strike_rate"] is None
    assert a3_ov["dot_ball_percentage"] is None
    assert a3_ov["boundary_percentage"] is None
    assert a3_ov["boundary_run_percentage"] is None
    a3_pos = client.get("/players/a3/batting/positions").json()
    # Charlie appeared as non-striker on the first 0.3 before the run out on the second 0.3.
    assert a3_pos[0]["batting_position"] == 3
    assert a3_pos[0]["attribution_status"] == "exact"
    assert a3_pos[0]["attribution_bases"] == ["first_seen_non_striker"]

    # Yankee (b2): Super Over 1 run excluded
    b2_ov = client.get("/players/b2/batting/overview").json()
    assert (b2_ov["runs"], b2_ov["balls_faced"], b2_ov["fours"]) == (4, 2, 1)

    # Duplicate player names (h1 vs h2 Harmeet) stay strictly separate
    assert client.get("/players/h1/batting/overview").json()["runs"] == 2
    assert client.get("/players/h2/batting/overview").json()["runs"] == 3


def test_zero_runs_and_golden_duck_ratios(client, synthetic_batting):
    z = client.get("/players/ba_zero/batting/overview").json()
    assert z["average"] == 0.0
    assert z["strike_rate"] == 0.0
    assert z["dot_ball_percentage"] == 100.0
    assert z["boundary_percentage"] == 0.0
    assert z["boundary_run_percentage"] is None
    assert z["balls_per_boundary"] is None
    assert z["ducks"] == 1

    g = client.get("/players/ba_gduck/batting/overview").json()
    assert (g["runs"], g["balls_faced"], g["ducks"], g["average"], g["strike_rate"]) == (0, 1, 1, 0.0, 0.0)
    g_pos = client.get("/players/ba_gduck/batting/positions").json()
    assert g_pos[0]["batting_position"] == 3
    assert g_pos[0]["attribution_status"] == "exact"
    assert g_pos[0]["attribution_bases"] == ["first_seen_batter"]


def test_innings_pagination_ordering_filters_and_injection_safety(client, synthetic_batting):
    default_resp = client.get("/players/ba_page/batting/innings")
    assert default_resp.status_code == 200
    assert default_resp.headers["X-Total-Count"] == "55"
    page1 = default_resp.json()
    assert len(page1) == 50
    assert set(page1[0].keys()) == INNINGS_ENTRY_KEYS
    # Deterministic desc ordering: (match_date DESC, match_id DESC)
    keys1 = [(r["match_date"], r["match_id"]) for r in page1]
    assert keys1 == sorted(keys1, reverse=True)
    # Canonical team/opponent/venue names everywhere
    assert {r["batting_team"] for r in page1} == {"Modern Lions"}
    assert {r["opponent"] for r in page1} == {"Modern Tigers"}
    assert {r["venue"] for r in page1} == {"Modern Park"}

    page2 = client.get("/players/ba_page/batting/innings", params={"skip": 50})
    assert page2.status_code == 200
    assert page2.headers["X-Total-Count"] == "55"
    assert len(page2.json()) == 5
    assert set(r["match_id"] for r in page1).isdisjoint(r["match_id"] for r in page2.json())

    beyond = client.get("/players/ba_page/batting/innings", params={"skip": 60})
    assert beyond.status_code == 200
    assert beyond.headers["X-Total-Count"] == "55"
    assert beyond.json() == []

    asc = client.get("/players/ba_page/batting/innings", params={"sort": "asc", "limit": 200}).json()
    assert len(asc) == 55
    asc_keys = [(r["match_date"], r["match_id"]) for r in asc]
    assert asc_keys == sorted(asc_keys)

    # Filters: include_shortened=false excludes 5 shortened rows
    no_short = client.get("/players/ba_page/batting/innings", params={"include_shortened": "false", "limit": 200})
    assert no_short.headers["X-Total-Count"] == "50"
    assert all(not r["is_shortened_innings"] for r in no_short.json())

    # Alias and canonical filters yield identical counts
    by_opp_alias = client.get("/players/ba_page/batting/innings", params={"opponent": "Old Tigers"})
    by_opp_canon = client.get("/players/ba_page/batting/innings", params={"opponent": "Modern Tigers"})
    assert by_opp_alias.headers["X-Total-Count"] == by_opp_canon.headers["X-Total-Count"] == "55"

    by_ven_alias = client.get("/players/ba_page/batting/innings", params={"venue": "Legacy Park"})
    by_ven_canon = client.get("/players/ba_page/batting/innings", params={"venue": "Modern Park"})
    assert by_ven_alias.headers["X-Total-Count"] == by_ven_canon.headers["X-Total-Count"] == "55"

    chasing = client.get(
        "/players/ba_page/batting/innings",
        params={"season": "2024", "innings_type": "chasing", "not_out": "false", "dismissal_type": "bowled", "min_runs": 10},
    )
    assert chasing.status_code == 200
    for r in chasing.json():
        assert r["season"] == "2024"
        assert r["innings_type"] == "chasing"
        assert r["not_out"] is False
        assert r["dismissal_type"] == "bowled"
        assert r["runs"] >= 10

    contradictory = client.get(
        "/players/ba_page/batting/innings",
        params={"not_out": "true", "dismissal_type": "caught"},
    )
    assert contradictory.status_code == 200
    assert contradictory.headers["X-Total-Count"] == "0"
    assert contradictory.json() == []

    # SQL injection-like strings are safely parameterized or rejected by validation
    for literal in ("' OR '1'='1", "%_\\'"):
        resp = client.get("/players/ba_page/batting/innings", params={"opponent": literal})
        assert resp.status_code == 200
        assert resp.headers["X-Total-Count"] == "0"
        assert resp.json() == []
        vresp = client.get("/players/ba_page/batting/innings", params={"venue": literal})
        assert vresp.status_code == 200
        assert vresp.headers["X-Total-Count"] == "0"
        assert vresp.json() == []

    bad_params = [
        {"season": "2026' OR 1=1--"},
        {"season": "24"},
        {"dismissal_type": "retired hurt"},
        {"dismissal_type": "retired not out"},
        {"innings_type": "super_over"},
        {"min_runs": -1},
        {"min_runs": 501},
        {"limit": 0},
        {"limit": 201},
        {"skip": -1},
        {"sort": "runs"},
        {"opponent": "   "},
        {"venue": "   "},
    ]
    for params in bad_params:
        assert client.get("/players/ba_page/batting/innings", params=params).status_code == 422, params
