"""Step 3E regression tests for fielding analytics endpoints and edge cases."""
import psycopg2
import pytest

SPLIT_KEYS = {
    "catches_primary",
    "catches_substitute",
    "catches_cnb",
    "catches_total",
    "stumpings_primary",
    "stumpings_substitute",
    "stumpings_total",
    "run_outs_solo_primary",
    "run_outs_solo_substitute",
    "run_outs_assisted_primary",
    "run_outs_assisted_substitute",
    "run_outs_total_primary",
    "run_outs_total_substitute",
    "run_outs_total",
    "involvements_primary",
    "involvements_substitute",
    "involvements_total",
}
OVERVIEW_KEYS = SPLIT_KEYS | {"player_id", "player_name", "matches", "matches_with_involvements"}
MATCH_KEYS = SPLIT_KEYS | {
    "match_id",
    "match_date",
    "season",
    "fielding_team",
    "opponent",
    "venue",
    "innings_number",
    "is_shortened_innings",
}
FIELDING_ENDPOINTS = (
    "/players/{pid}/fielding/overview",
    "/players/{pid}/fielding/seasons",
    "/players/{pid}/fielding/opponents",
    "/players/{pid}/fielding/venues",
    "/players/{pid}/fielding/dismissal-types",
    "/players/{pid}/fielding/matches",
)


def _assert_split_ints(row):
    for key in SPLIT_KEYS:
        assert type(row[key]) is int, f"{key}={row[key]!r}"


def _cleanup(conn, match_ids):
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM wicket_fielders WHERE wicket_id IN "
            "(SELECT wicket_id FROM wickets WHERE match_id = ANY(%s))",
            (match_ids,),
        )
        cur.execute("DELETE FROM wickets WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute("DELETE FROM deliveries WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute(
            "DELETE FROM player_fielding_career_stats WHERE player_id IN "
            "('fl_star', 'fl_sub', 'fl_f2', 'fl_f3', 'fl_page')"
        )
        cur.execute(
            "DELETE FROM player_career_stats WHERE player_id IN "
            "('fl_star', 'fl_zero', 'fl_f2', 'fl_f3', 'fl_page')"
        )
        cur.execute("DELETE FROM match_innings WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute("DELETE FROM match_squads WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute("DELETE FROM matches WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute(
            "DELETE FROM players WHERE player_id IN "
            "('fl_star', 'fl_sub', 'fl_zero', 'fl_off', 'fl_f2', 'fl_f3', 'fl_page')"
        )
        cur.execute(
            "DELETE FROM team_aliases WHERE original_name IN "
            "('Old Eagles', 'Modern Eagles', 'Old Wolves', 'Modern Wolves')"
        )
        cur.execute("DELETE FROM teams WHERE team_id IN (9971, 9972)")
        cur.execute(
            "DELETE FROM venue_aliases WHERE original_name IN ('Classic Field', 'Modern Field')"
        )
        cur.execute("DELETE FROM venues WHERE venue_id = 9971")


@pytest.fixture
def synthetic_fielding(database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    match_ids = [997001, 997002, 997003, *range(997100, 997155)]
    _cleanup(conn, match_ids)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO teams (team_id, team_name) VALUES "
                "(9971, 'Modern Eagles'), (9972, 'Modern Wolves')"
            )
            cur.execute(
                "INSERT INTO team_aliases (original_name, canonical_name) VALUES "
                "('Old Eagles', 'Modern Eagles'), ('Modern Eagles', 'Modern Eagles'), "
                "('Old Wolves', 'Modern Wolves'), ('Modern Wolves', 'Modern Wolves')"
            )
            cur.execute("INSERT INTO venues (venue_id, venue_name) VALUES (9971, 'Modern Field')")
            cur.execute(
                "INSERT INTO venue_aliases (original_name, canonical_name) VALUES "
                "('Classic Field', 'Modern Field'), ('Modern Field', 'Modern Field')"
            )
            cur.execute(
                "INSERT INTO players (player_id, player_name) VALUES "
                "('fl_star', 'Star Fielder'), "
                "('fl_sub', 'Sub Only'), "
                "('fl_zero', 'Zero Fielder'), "
                "('fl_off', 'Official Only'), "
                "('fl_f2', 'Helper Two'), "
                "('fl_f3', 'Helper Three'), "
                "('fl_page', 'Paged Fielder')"
            )
            cur.execute(
                "INSERT INTO matches "
                "(match_id, team_1, team_2, venue, city, season, toss_winner, toss_decision, "
                "match_winner, match_date, scheduled_overs, outcome_type, result_method, eliminator_team) VALUES "
                "(997001, 'Old Wolves', 'Old Eagles', 'Classic Field', 'City', '2020/21', "
                "'Old Wolves', 'bat', 'Old Eagles', '2020-10-01', 20, 'winner', NULL, NULL), "
                "(997002, 'Modern Eagles', 'Modern Wolves', 'Modern Field', 'City', '2021', "
                "'Modern Eagles', 'bat', 'Modern Eagles', '2021-04-05', 10, 'winner', 'D/L', NULL), "
                "(997003, 'Modern Eagles', 'Modern Wolves', 'Modern Field', 'City', '2022', "
                "'Modern Eagles', 'bat', 'Modern Eagles', '2022-04-10', 20, 'winner', NULL, NULL)"
            )
            cur.execute(
                "INSERT INTO match_innings "
                "(match_id, innings_number, batting_team, is_super_over, completed_legal_balls, "
                "wickets_fallen, is_all_out, has_miscounted_overs, miscounted_over_numbers, phase_eligibility) VALUES "
                "(997001, 1, 'Old Wolves', FALSE, 120, 6, FALSE, FALSE, '{}', 'full_20'), "
                "(997002, 2, 'Modern Wolves', FALSE, 60, 4, FALSE, FALSE, '{}', 'shortened'), "
                "(997003, 1, 'Modern Eagles', FALSE, 120, 2, FALSE, FALSE, '{}', 'full_20'), "
                "(997003, 3, 'Modern Wolves', TRUE, 6, 1, FALSE, FALSE, '{}', NULL)"
            )
            # fl_sub intentionally absent from match_squads!
            cur.execute(
                "INSERT INTO match_squads (match_id, team_name, player_id, player_name) VALUES "
                "(997001, 'Old Eagles', 'fl_star', 'Star Fielder'), "
                "(997001, 'Old Eagles', 'fl_zero', 'Zero Fielder'), "
                "(997001, 'Old Eagles', 'fl_f2', 'Helper Two'), "
                "(997001, 'Old Eagles', 'fl_f3', 'Helper Three'), "
                "(997002, 'Modern Eagles', 'fl_star', 'Star Fielder'), "
                "(997002, 'Modern Eagles', 'fl_f2', 'Helper Two'), "
                "(997003, 'Modern Wolves', 'fl_star', 'Star Fielder')"
            )
            cur.execute(
                "INSERT INTO player_career_stats (player_id, player_name, matches, innings, not_outs, runs, balls_faced) VALUES "
                "('fl_star', 'Star Fielder', 3, 0, 0, 0, 0), "
                "('fl_zero', 'Zero Fielder', 1, 0, 0, 0, 0), "
                "('fl_f2', 'Helper Two', 2, 0, 0, 0, 0), "
                "('fl_f3', 'Helper Three', 1, 0, 0, 0, 0), "
                "('fl_page', 'Paged Fielder', 55, 0, 0, 0, 0)"
            )

            # Wickets in 997001 (full_20, aliases: fielding_team=Old Eagles->Modern Eagles, opponent=Old Wolves->Modern Wolves):
            # - 9970001: caught (primary fl_star)
            # - 9970002: caught (substitute fl_sub)
            # - 9970003: caught and bowled (bowler Star Fielder -> counted ONCE)
            # - 9970004: stumped (primary fl_star)
            # - 9970005: stumped (substitute fl_sub)
            # - 9970006: run out solo (primary fl_star)
            # - 9970007: run out 3-fielder assisted (primary fl_star, fl_f2, fl_f3)
            # - 9970008: run out unattributed (0 fielders — must NOT invent players)
            # Wickets in 997002 (shortened):
            # - 9970009: run out 2-fielder assisted (primary fl_star, substitute fl_sub)
            # - 9970010: run out solo (substitute fl_sub)
            # Wicket in 997003 Super Over (innings 3) — MUST be excluded
            wicket_rows = [
                    (9970001, 997001, 1, "Old Wolves", 0, 1, "W1", "B1", "Star Fielder", "caught"),
                    (9970002, 997001, 1, "Old Wolves", 0, 2, "W2", "B1", "Sub Only", "caught"),
                    (9970003, 997001, 1, "Old Wolves", 0, 3, "W3", "Star Fielder", None, "caught and bowled"),
                    (9970004, 997001, 1, "Old Wolves", 0, 4, "W4", "B1", "Star Fielder", "stumped"),
                    (9970005, 997001, 1, "Old Wolves", 0, 5, "W5", "B1", "Sub Only", "stumped"),
                    (9970006, 997001, 1, "Old Wolves", 0, 6, "W6", "B1", "Star Fielder", "run out"),
                    (9970007, 997001, 1, "Old Wolves", 1, 1, "W7", "B1", "Star Fielder", "run out"),
                    (9970008, 997001, 1, "Old Wolves", 1, 2, "W8", "B1", None, "run out"),
                    (9970009, 997002, 2, "Modern Wolves", 0, 1, "W9", "B1", "Star Fielder", "run out"),
                    (9970010, 997002, 2, "Modern Wolves", 0, 2, "W10", "B1", "Sub Only", "run out"),
                    (9970011, 997003, 3, "Modern Wolves", 0, 1, "W11", "B1", "Star Fielder", "caught"),
            ]
            from conftest import insert_synthetic_delivery_for_wicket
            for row in wicket_rows:
                insert_synthetic_delivery_for_wicket(cur, row[1], row[2], row[3], row[4], row[5], row[6], row[7])
            cur.executemany(
                "INSERT INTO wickets "
                "(wicket_id, match_id, innings_number, batting_team, over_number, ball_number, "
                "batter_out, bowler, fielder, kind_of_wicket, delivery_seq, wicket_event_seq) VALUES "
                "(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 1)",
                [(*row, row[4] * 10 + row[5]) for row in wicket_rows],
            )
            cur.executemany(
                "INSERT INTO wicket_fielders (wicket_id, fielder_seq, fielder_id, fielder_name, is_substitute) VALUES "
                "(%s, %s, %s, %s, %s)",
                [
                    (9970001, 1, "fl_star", "Star Fielder", False),
                    (9970002, 1, "fl_sub", "Sub Only", True),
                    (9970004, 1, "fl_star", "Star Fielder", False),
                    (9970005, 1, "fl_sub", "Sub Only", True),
                    (9970006, 1, "fl_star", "Star Fielder", False),
                    (9970007, 1, "fl_star", "Star Fielder", False),
                    (9970007, 2, "fl_f2", "Helper Two", False),
                    (9970007, 3, "fl_f3", "Helper Three", False),
                    (9970009, 1, "fl_star", "Star Fielder", False),
                    (9970009, 2, "fl_sub", "Sub Only", True),
                    (9970010, 1, "fl_sub", "Sub Only", True),
                    (9970011, 1, "fl_star", "Star Fielder", False),
                ],
            )
            cur.execute(
                "INSERT INTO player_fielding_career_stats "
                "(player_id, player_name, catches_primary, catches_substitute, catches_cnb, catches_total, "
                "stumpings_primary, stumpings_substitute, stumpings_total, "
                "run_outs_solo_primary, run_outs_solo_substitute, run_outs_assisted_primary, run_outs_assisted_substitute, "
                "run_outs_total_primary, run_outs_total_substitute, run_outs_total, involvements_total) VALUES "
                "('fl_star', 'Star Fielder', 1, 0, 1, 2, 1, 0, 1, 1, 0, 2, 0, 3, 0, 3, 6), "
                "('fl_sub', 'Sub Only', 0, 1, 0, 1, 0, 1, 1, 0, 1, 0, 1, 0, 2, 2, 4), "
                "('fl_f2', 'Helper Two', 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 1, 0, 1, 1), "
                "('fl_f3', 'Helper Three', 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 1, 0, 1, 1)"
            )

            # 55 paginated fielding matches for fl_page
            for offset in range(55):
                mid = 997100 + offset
                wid = 9971000 + offset
                day = 1 + (offset // 2)
                season = "2024" if offset < 30 else "2025"
                opp = "Old Wolves" if offset % 3 == 0 else "Modern Wolves"
                fld = "Old Eagles" if offset % 5 == 0 else "Modern Eagles"
                ven = "Classic Field" if offset % 4 == 0 else "Modern Field"
                shortened = offset >= 50
                is_sub = offset % 7 == 0
                cur.execute(
                    "INSERT INTO matches "
                    "(match_id, team_1, team_2, venue, city, season, toss_winner, toss_decision, "
                    "match_winner, match_date, scheduled_overs, outcome_type, result_method, eliminator_team) "
                    "VALUES (%s, %s, %s, %s, 'City', %s, %s, 'bat', %s, %s, 20, 'winner', NULL, NULL)",
                    (mid, opp, fld, ven, season, opp, fld, f"{season}-04-{day:02d}"),
                )
                cur.execute(
                    "INSERT INTO match_innings "
                    "(match_id, innings_number, batting_team, is_super_over, completed_legal_balls, "
                    "wickets_fallen, is_all_out, has_miscounted_overs, miscounted_over_numbers, phase_eligibility) "
                    "VALUES (%s, 1, %s, FALSE, 120, 4, FALSE, FALSE, '{}', %s)",
                    (mid, opp, "shortened" if shortened else "full_20"),
                )
                cur.execute(
                    "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
                    "VALUES (%s, %s, 'fl_page', 'Paged Fielder')",
                    (mid, fld),
                )
                cur.execute(
                    "INSERT INTO deliveries (match_id, innings_number, batting_team, over_number, ball_number, "
                    "batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides, "
                    "noballs, byes, legbyes, penalty, non_boundary, delivery_seq) "
                    "VALUES (%s,1,%s,0,1,'Bat','Bat','Bowl',0,0,0,0,0,0,0,0,FALSE,1)",
                    (mid, opp),
                )
                cur.execute(
                    "INSERT INTO wickets "
                    "(wicket_id, match_id, innings_number, batting_team, over_number, ball_number, "
                    "batter_out, bowler, fielder, kind_of_wicket, delivery_seq, wicket_event_seq) "
                    "VALUES (%s, %s, 1, %s, 0, 1, 'Bat', 'Bowl', 'Paged Fielder', 'caught', 1, 1)",
                    (wid, mid, opp),
                )
                cur.execute(
                    "INSERT INTO wicket_fielders (wicket_id, fielder_seq, fielder_id, fielder_name, is_substitute) "
                    "VALUES (%s, 1, 'fl_page', 'Paged Fielder', %s)",
                    (wid, is_sub),
                )
            cur.execute(
                "INSERT INTO player_fielding_career_stats "
                "(player_id, player_name, catches_primary, catches_substitute, catches_cnb, catches_total, "
                "stumpings_primary, stumpings_substitute, stumpings_total, "
                "run_outs_solo_primary, run_outs_solo_substitute, run_outs_assisted_primary, run_outs_assisted_substitute, "
                "run_outs_total_primary, run_outs_total_substitute, run_outs_total, involvements_total) "
                "VALUES ('fl_page', 'Paged Fielder', 47, 8, 0, 55, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 55)"
            )
        yield
    finally:
        _cleanup(conn, match_ids)
        conn.close()


def test_fielding_eligibility_unknown_officials_and_zero_player(client, synthetic_fielding):
    assert client.get("/players/fl_off").status_code == 200
    for tmpl in FIELDING_ENDPOINTS:
        assert client.get(tmpl.format(pid="no_such_player")).status_code == 404
        assert client.get(tmpl.format(pid="fl_off")).status_code == 404
        assert client.get(tmpl.format(pid="u1")).status_code == 404
        assert client.get(tmpl.format(pid="' OR 1=1--")).status_code == 404

    ov = client.get("/players/fl_zero/fielding/overview").json()
    assert set(ov.keys()) == OVERVIEW_KEYS
    _assert_split_ints(ov)
    assert ov["matches"] == 1
    assert ov["matches_with_involvements"] == 0
    assert ov["involvements_total"] == 0
    assert client.get("/players/fl_zero/fielding/dismissal-types").json() == {
        "player_id": "fl_zero",
        "player_name": "Zero Fielder",
        "involvements_total": 0,
        "breakdown": [],
    }
    for suffix in ("seasons", "opponents", "venues"):
        assert client.get(f"/players/fl_zero/fielding/{suffix}").json() == []
    h = client.get("/players/fl_zero/fielding/matches")
    assert h.status_code == 200 and h.headers["X-Total-Count"] == "0" and h.json() == []


def test_fielding_overview_splits_cnb_runouts_and_substitute_only(client, synthetic_fielding):
    # Star Fielder: 1 c_pri, 1 cnb (once!), 1 st_pri, 1 ro_solo_pri, 2 ro_ast_pri (3-fielder + 2-fielder) -> 6 total
    ov = client.get("/players/fl_star/fielding/overview").json()
    assert set(ov.keys()) == OVERVIEW_KEYS
    _assert_split_ints(ov)
    assert ov["matches"] == 3
    assert ov["matches_with_involvements"] == 2  # Super Over 997003 excluded
    assert ov["catches_primary"] == 1 and ov["catches_cnb"] == 1 and ov["catches_total"] == 2
    assert ov["stumpings_primary"] == 1 and ov["stumpings_total"] == 1
    assert ov["run_outs_solo_primary"] == 1 and ov["run_outs_assisted_primary"] == 2
    assert ov["run_outs_total_primary"] == 3 and ov["run_outs_total"] == 3
    assert ov["involvements_primary"] == 6 and ov["involvements_substitute"] == 0 and ov["involvements_total"] == 6

    # Seasons chronological ASC & include_shortened toggle
    s_all = client.get("/players/fl_star/fielding/seasons").json()
    assert [(r["season"], r["involvements_total"]) for r in s_all] == [("2020/21", 5), ("2021", 1)]
    s_full = client.get("/players/fl_star/fielding/seasons", params={"include_shortened": "false"}).json()
    assert [(r["season"], r["involvements_total"]) for r in s_full] == [("2020/21", 5)]

    # Opponents & venues canonicalized
    opps = client.get("/players/fl_star/fielding/opponents").json()
    assert len(opps) == 1 and opps[0]["opponent"] == "Modern Wolves" and opps[0]["involvements_total"] == 6
    venues = client.get("/players/fl_star/fielding/venues").json()
    assert len(venues) == 1 and venues[0]["venue"] == "Modern Field" and venues[0]["involvements_total"] == 6

    # Dismissal types cleanly separated and sum to involvements_total
    dt = client.get("/players/fl_star/fielding/dismissal-types").json()
    assert dt["involvements_total"] == 6
    assert sum(e["count"] for e in dt["breakdown"]) == 6
    assert {e["category"]: (e["count"], e["primary_count"], e["substitute_count"]) for e in dt["breakdown"]} == {
        "caught": (1, 1, 0),
        "caught and bowled": (1, 1, 0),
        "stumped": (1, 1, 0),
        "run out (solo)": (1, 1, 0),
        "run out (assisted)": (2, 2, 0),
    }

    # 3-fielder assisted run-out credits all helpers
    assert client.get("/players/fl_f2/fielding/overview").json()["run_outs_assisted_primary"] == 1
    assert client.get("/players/fl_f3/fielding/overview").json()["run_outs_assisted_primary"] == 1

    # Substitute-only player outside match_squads retains exact counts & innings-derived fielding team
    sub_ov = client.get("/players/fl_sub/fielding/overview").json()
    assert sub_ov["matches"] == 0
    assert sub_ov["matches_with_involvements"] == 2
    assert sub_ov["catches_substitute"] == 1 and sub_ov["stumpings_substitute"] == 1
    assert sub_ov["run_outs_solo_substitute"] == 1 and sub_ov["run_outs_assisted_substitute"] == 1
    assert sub_ov["involvements_primary"] == 0 and sub_ov["involvements_substitute"] == 4
    sub_matches = client.get("/players/fl_sub/fielding/matches").json()
    assert {r["fielding_team"] for r in sub_matches} == {"Modern Eagles"}
    assert {r["opponent"] for r in sub_matches} == {"Modern Wolves"}
    assert {r["venue"] for r in sub_matches} == {"Modern Field"}


def test_fielding_matches_pagination_filters_and_injection_safety(client, synthetic_fielding):
    p1_resp = client.get("/players/fl_page/fielding/matches")
    assert p1_resp.status_code == 200
    assert p1_resp.headers["X-Total-Count"] == "55"
    p1 = p1_resp.json()
    assert len(p1) == 50
    assert set(p1[0].keys()) == MATCH_KEYS
    keys1 = [(r["match_date"], r["match_id"]) for r in p1]
    assert keys1 == sorted(keys1, reverse=True)
    assert {r["fielding_team"] for r in p1} == {"Modern Eagles"}
    assert {r["opponent"] for r in p1} == {"Modern Wolves"}
    assert {r["venue"] for r in p1} == {"Modern Field"}

    p2 = client.get("/players/fl_page/fielding/matches", params={"skip": 50})
    assert p2.headers["X-Total-Count"] == "55" and len(p2.json()) == 5
    asc = client.get("/players/fl_page/fielding/matches", params={"sort": "asc", "limit": 200}).json()
    assert [(r["match_date"], r["match_id"]) for r in asc] == sorted((r["match_date"], r["match_id"]) for r in asc)

    # Filters
    sub_only = client.get("/players/fl_page/fielding/matches", params={"attribution": "substitute"})
    assert int(sub_only.headers["X-Total-Count"]) == 8
    assert all(r["involvements_substitute"] == 1 and r["involvements_primary"] == 0 for r in sub_only.json())

    pri_only = client.get("/players/fl_page/fielding/matches", params={"attribution": "primary"})
    assert int(pri_only.headers["X-Total-Count"]) == 47

    no_short = client.get("/players/fl_page/fielding/matches", params={"include_shortened": "false", "limit": 200})
    assert no_short.headers["X-Total-Count"] == "50"
    assert all(not r["is_shortened_innings"] for r in no_short.json())

    min_inv = client.get("/players/fl_star/fielding/matches", params={"min_involvements": 2})
    assert min_inv.headers["X-Total-Count"] == "1"
    assert min_inv.json()[0]["match_id"] == 997001

    # Alias and canonical filters match
    assert (
        client.get("/players/fl_page/fielding/matches", params={"opponent": "Old Wolves"}).headers["X-Total-Count"]
        == client.get("/players/fl_page/fielding/matches", params={"opponent": "Modern Wolves"}).headers["X-Total-Count"]
        == "55"
    )
    assert (
        client.get("/players/fl_page/fielding/matches", params={"venue": "Classic Field"}).headers["X-Total-Count"]
        == client.get("/players/fl_page/fielding/matches", params={"venue": "Modern Field"}).headers["X-Total-Count"]
        == "55"
    )

    # SQL injection-like inputs
    for literal in ("' OR '1'='1", "%_\\'"):
        r = client.get("/players/fl_page/fielding/matches", params={"opponent": literal})
        assert r.status_code == 200 and r.headers["X-Total-Count"] == "0" and r.json() == []
        vr = client.get("/players/fl_page/fielding/matches", params={"venue": literal})
        assert vr.status_code == 200 and vr.headers["X-Total-Count"] == "0" and vr.json() == []

    # Invalid filters -> 422
    for params in (
        {"season": "2026' OR 1=1--"},
        {"attribution": "both"},
        {"min_involvements": 0},
        {"min_involvements": 21},
        {"limit": 0},
        {"limit": 201},
        {"skip": -1},
        {"sort": "catches"},
        {"opponent": "   "},
        {"venue": "   "},
    ):
        assert client.get("/players/fl_page/fielding/matches", params=params).status_code == 422, params
