"""Step 3F regression tests: matchups, phase-wise analytics, rolling form, and consistency."""
import psycopg2
import pytest

STEP3F_ENDPOINTS = (
    "/players/{pid}/batting/matchups",
    "/players/{pid}/bowling/matchups",
    "/players/{pid}/batting/phases",
    "/players/{pid}/bowling/phases",
    "/players/{pid}/batting/form",
    "/players/{pid}/bowling/form",
    "/players/{pid}/batting/consistency",
    "/players/{pid}/bowling/consistency",
)

MATCHUP_KEYS = {
    "opponent_id",
    "opponent_name",
    "matches",
    "total_deliveries",
    "legal_balls",
    "balls_faced",
    "runs",
    "runs_conceded",
    "dismissals",
    "fours",
    "sixes",
    "batting_dot_balls",
    "bowler_dot_balls",
    "strict_dot_balls",
    "batting_strike_rate",
    "batting_average",
    "bowling_average",
    "bowling_economy",
    "bowling_strike_rate",
    "batting_dot_ball_percentage",
    "bowler_dot_ball_percentage",
    "strict_dot_ball_percentage",
    "boundary_percentage",
    "boundary_run_percentage",
    "sample_size_tier",
}


def _cleanup(conn, match_ids):
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM wicket_fielders WHERE wicket_id IN "
            "(SELECT wicket_id FROM wickets WHERE match_id = ANY(%s))",
            (match_ids,),
        )
        cur.execute("DELETE FROM wickets WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute("DELETE FROM deliveries WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute("DELETE FROM player_match_stats WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute("DELETE FROM player_bowling_match_stats WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute("DELETE FROM match_innings WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute("DELETE FROM match_squads WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute("DELETE FROM matches WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute(
            "DELETE FROM players WHERE player_id IN "
            "('af_bat', 'af_bowl', 'af_sub', 'af_off', 'af_single', 'af_zero')"
        )


@pytest.fixture
def synthetic_advanced(database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    match_ids = [998001, 998002, 998003, *range(998100, 998112)]
    _cleanup(conn, match_ids)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO players (player_id, player_name) VALUES "
                "('af_bat', 'Form Batter'), "
                "('af_bowl', 'Form Bowler'), "
                "('af_sub', 'Sub Only'), "
                "('af_off', 'Official Only'), "
                "('af_single', 'Single Innings'), "
                "('af_zero', 'Zero Player')"
            )
            # Match 998001: full_20 with expanded_trailing_zero PP (0.1..5.10), middle & death overs,
            # repeated wide label + bowler wicket, run-out excluded from bowler matchup wickets,
            # non-boundary 4, Super Over (inn 3) excluded.
            cur.execute(
                "INSERT INTO matches "
                "(match_id, team_1, team_2, venue, city, season, toss_winner, toss_decision, "
                "match_winner, match_date, scheduled_overs, outcome_type, result_method, eliminator_team) VALUES "
                "(998001, 'Reds', 'Blues', 'Old Ground', 'Town', '2024', 'Reds', 'bat', 'Reds', '2024-04-01', 20, 'winner', NULL, NULL), "
                "(998002, 'Reds', 'Blues', 'Old Ground', 'Town', '2024', 'Reds', 'bat', 'Reds', '2024-04-02', 10, 'winner', 'D/L', NULL), "
                "(998003, 'Reds', 'Blues', 'Old Ground', 'Town', '2024', 'Reds', 'bat', NULL, '2024-04-03', 20, 'no_result', NULL, NULL)"
            )
            cur.execute(
                "INSERT INTO match_innings "
                "(match_id, innings_number, batting_team, is_super_over, completed_legal_balls, "
                "wickets_fallen, is_all_out, has_miscounted_overs, miscounted_over_numbers, "
                "pp_type, pp_from_raw_token, pp_to_raw_token, pp_from_over_num, pp_from_ball_seq, "
                "pp_to_over_num, pp_to_ball_seq, pp_to_resolution, phase_eligibility) VALUES "
                "(998001, 1, 'Reds', FALSE, 120, 4, FALSE, FALSE, '{}', "
                "'mandatory', '0.1', '5.1', 0, 1, 5, 10, 'expanded_trailing_zero', 'full_20'), "
                "(998001, 3, 'Reds', TRUE, 6, 1, FALSE, FALSE, '{}', "
                "NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL), "
                "(998002, 1, 'Reds', FALSE, 60, 2, FALSE, FALSE, '{}', "
                "'mandatory', '0.1', '2.6', 0, 1, 2, 6, 'exact_token', 'shortened'), "
                "(998003, 1, 'Reds', FALSE, 30, 1, FALSE, FALSE, '{}', "
                "'mandatory', '0.1', '5.6', 0, 1, 5, 6, 'exact_token', 'abandoned_no_result')"
            )
            cur.execute(
                "INSERT INTO match_squads (match_id, team_name, player_id, player_name) VALUES "
                "(998001, 'Reds', 'af_bat', 'Form Batter'), "
                "(998001, 'Blues', 'af_bowl', 'Form Bowler'), "
                "(998001, 'Reds', 'af_zero', 'Zero Player'), "
                "(998002, 'Reds', 'af_bat', 'Form Batter'), "
                "(998002, 'Blues', 'af_bowl', 'Form Bowler'), "
                "(998003, 'Reds', 'af_bat', 'Form Batter'), "
                "(998003, 'Blues', 'af_bowl', 'Form Bowler')"
            )
            # Over 5 (PP expanded to seq 10): 1 wide (2 runs) + 1 repeated ball_number=1 with true 4 + 1 non-boundary 4 + 1 legbye dot
            # Over 10 (middle): 1 noball+4 (nb=1, bat=4) + 1 ball with run-out (NOT bowler wicket!)
            # Over 18 (death): 1 wide (1 run) + 1 repeated ball_number=1 bowled!
            # Super Over (inn 3): 6 runs + caught -> MUST be excluded from matchups and phases!
            cur.execute(
                "INSERT INTO deliveries "
                "(delivery_id, match_id, innings_number, batting_team, over_number, ball_number, "
                "batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides, noballs, "
                "byes, legbyes, penalty, non_boundary, delivery_seq) VALUES "
                "(9980001, 998001, 1, 'Reds', 5, 1, 'Form Batter', 'Form Batter', 'Form Bowler', 0, 2, 2, 2, 0, 0, 0, 0, FALSE, 1), "
                "(9980002, 998001, 1, 'Reds', 5, 1, 'Form Batter', 'Form Batter', 'Form Bowler', 4, 0, 4, 0, 0, 0, 0, 0, FALSE, 2), "
                "(9980003, 998001, 1, 'Reds', 5, 2, 'Form Batter', 'Form Batter', 'Form Bowler', 4, 0, 4, 0, 0, 0, 0, 0, TRUE, 3), "
                "(9980004, 998001, 1, 'Reds', 5, 3, 'Form Batter', 'Form Batter', 'Form Bowler', 0, 1, 1, 0, 0, 0, 1, 0, FALSE, 4), "
                "(9980005, 998001, 1, 'Reds', 10, 1, 'Form Batter', 'Form Batter', 'Form Bowler', 4, 1, 5, 0, 1, 0, 0, 0, FALSE, 5), "
                "(9980006, 998001, 1, 'Reds', 10, 2, 'Form Batter', 'Form Batter', 'Form Bowler', 0, 0, 0, 0, 0, 0, 0, 0, FALSE, 6), "
                "(9980007, 998001, 1, 'Reds', 18, 1, 'Form Batter', 'Form Batter', 'Form Bowler', 0, 1, 1, 1, 0, 0, 0, 0, FALSE, 7), "
                "(9980008, 998001, 1, 'Reds', 18, 1, 'Form Batter', 'Form Batter', 'Form Bowler', 0, 0, 0, 0, 0, 0, 0, 0, FALSE, 8), "
                # Super Over
                "(9980009, 998001, 3, 'Reds', 0, 1, 'Form Batter', 'Form Batter', 'Form Bowler', 6, 0, 6, 0, 0, 0, 0, 0, FALSE, 1)"
            )
            cur.execute(
                "INSERT INTO wickets "
                "(wicket_id, match_id, innings_number, batting_team, over_number, ball_number, "
                "batter_out, bowler, fielder, kind_of_wicket, delivery_seq, wicket_event_seq) VALUES "
                "(9980001, 998001, 1, 'Reds', 10, 2, 'Form Batter', 'Form Bowler', 'F1', 'run out', 6, 1), "
                "(9980002, 998001, 1, 'Reds', 18, 1, 'Form Batter', 'Form Bowler', NULL, 'bowled', 8, 1), "
                "(9980003, 998001, 1, 'Reds', 5, 3, 'Form Batter', 'Form Bowler', NULL, 'retired hurt', 4, 1), "
                "(9980004, 998001, 3, 'Reds', 0, 1, 'Form Batter', 'Form Bowler', 'F1', 'caught', 1, 1)"
            )
            cur.execute(
                "INSERT INTO wicket_fielders (wicket_id, fielder_seq, fielder_id, fielder_name, is_substitute) "
                "VALUES (9980004, 1, 'af_sub', 'Sub Only', TRUE)"
            )

            # 12 synthetic matches for rolling windows (5 & 10) and consistency distributions
            scores = [0, 10, 20, 30, 40, 50, 60, 70, 80, 100, 0, 40]
            balls_list = [1, 10, 15, 20, 25, 30, 35, 40, 45, 50, 0, 20]
            outs = [True, True, True, False, True, True, True, False, True, True, True, True]
            wkts_list = [0, 1, 2, 0, 4, 5, 1, 0, 2, 0, 1, 0]
            legal_list = [24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 0, 24]  # idx 10 is illegal-only spell!
            runs_conc = [24, 30, 18, 36, 20, 16, 28, 32, 22, 40, 5, 24]

            for i in range(12):
                mid = 998100 + i
                cur.execute(
                    "INSERT INTO matches "
                    "(match_id, team_1, team_2, venue, city, season, toss_winner, toss_decision, "
                    "match_winner, match_date, scheduled_overs, outcome_type, result_method, eliminator_team) "
                    "VALUES (%s, 'Reds', 'Blues', 'Old Ground', 'Town', '2025', 'Reds', 'bat', 'Reds', %s, 20, 'winner', NULL, NULL)",
                    (mid, f"2025-04-{i + 1:02d}"),
                )
                cur.execute(
                    "INSERT INTO match_squads (match_id, team_name, player_id, player_name) VALUES "
                    "(%s, 'Reds', 'af_bat', 'Form Batter'), (%s, 'Blues', 'af_bowl', 'Form Bowler')",
                    (mid, mid),
                )
                r, b, is_out = scores[i], balls_list[i], outs[i]
                cur.execute(
                    "INSERT INTO player_match_stats "
                    "(match_id, player_id, player_name, season, venue, opponent, runs, balls_faced, "
                    "fours, sixes, out, dismissal_type, strike_rate, dot_balls, singles, doubles, triples, "
                    "innings_number, batting_position, batting_position_basis, is_shortened_innings) VALUES "
                    "(%s, 'af_bat', 'Form Batter', '2025', 'Old Ground', 'Blues', %s, %s, 0, 0, %s, %s, %s, 0, 0, 0, 0, 1, 1, 'opening_striker', FALSE)",
                    (mid, r, b, is_out, "bowled" if is_out else None, round(100.0 * r / b, 2) if b else None),
                )
                w, lb, rc = wkts_list[i], legal_list[i], runs_conc[i]
                cur.execute(
                    "INSERT INTO player_bowling_match_stats "
                    "(match_id, player_id, player_name, innings_number, season, venue, opponent, is_shortened_innings, "
                    "legal_balls, total_deliveries, runs_conceded, wickets, maidens, dot_balls, strict_dot_balls, "
                    "fours_conceded, sixes_conceded, wides_balls, wides_runs, noballs_balls, noballs_runs, "
                    "economy, strike_rate, average) VALUES "
                    "(%s, 'af_bowl', 'Form Bowler', 1, '2025', 'Old Ground', 'Blues', FALSE, %s, %s, %s, %s, 0, %s, %s, 0, 0, %s, %s, 0, 0, %s, %s, %s)",
                    (
                        mid, lb, lb + (1 if lb == 0 else 0), rc, w,
                        0 if lb == 0 else 6, 0 if lb == 0 else 6,
                        1 if lb == 0 else 0, 5 if lb == 0 else 0,
                        round(6.0 * rc / lb, 2) if lb else None,
                        round(float(lb) / w, 2) if w else None,
                        round(float(rc) / w, 2) if w else None,
                    ),
                )
            # Single-observation player for consistency edge case
            cur.execute(
                "INSERT INTO match_squads (match_id, team_name, player_id, player_name) VALUES "
                "(998100, 'Reds', 'af_single', 'Single Innings')"
            )
            cur.execute(
                "INSERT INTO player_match_stats "
                "(match_id, player_id, player_name, season, venue, opponent, runs, balls_faced, "
                "fours, sixes, out, dismissal_type, strike_rate, dot_balls, singles, doubles, triples, "
                "innings_number, batting_position, batting_position_basis, is_shortened_innings) VALUES "
                "(998100, 'af_single', 'Single Innings', '2025', 'Old Ground', 'Blues', 25, 20, 2, 1, FALSE, NULL, 125.00, 5, 10, 0, 0, 1, 1, 'opening_striker', FALSE)"
            )
        yield
    finally:
        _cleanup(conn, match_ids)
        conn.close()


def test_step3f_eligibility_unknown_officials_and_empty_states(client, synthetic_advanced):
    assert client.get("/players/af_off").status_code == 200
    for tmpl in STEP3F_ENDPOINTS:
        assert client.get(tmpl.format(pid="no_such_player")).status_code == 404
        assert client.get(tmpl.format(pid="af_off")).status_code == 404
        assert client.get(tmpl.format(pid="u1")).status_code == 404
        assert client.get(tmpl.format(pid="' OR 1=1--")).status_code == 404

    for pid in ("af_zero", "af_sub"):
        bm = client.get(f"/players/{pid}/batting/matchups")
        assert bm.status_code == 200 and bm.headers["X-Total-Count"] == "0" and bm.json() == []
        wm = client.get(f"/players/{pid}/bowling/matchups")
        assert wm.status_code == 200 and wm.headers["X-Total-Count"] == "0" and wm.json() == []
        assert client.get(f"/players/{pid}/batting/phases").json()["phases"] == []
        assert client.get(f"/players/{pid}/bowling/phases").json()["phases"] == []
        assert client.get(f"/players/{pid}/batting/form").json() == []
        assert client.get(f"/players/{pid}/bowling/form").json() == []
        bc = client.get(f"/players/{pid}/batting/consistency").json()
        assert bc["sample_size"] == 0 and bc["mean_runs_per_innings"] is None and bc["stddev_runs_pop"] is None
        wc = client.get(f"/players/{pid}/bowling/consistency").json()
        assert wc["sample_size"] == 0 and wc["median_wickets"] is None and wc["economy_sample_size"] == 0


def test_matchups_reciprocal_repeated_labels_and_super_over_exclusion(client, synthetic_advanced):
    bat_resp = client.get("/players/af_bat/batting/matchups", params={"opponent_id": "af_bowl"})
    assert bat_resp.status_code == 200 and bat_resp.headers["X-Total-Count"] == "1"
    bm = bat_resp.json()[0]
    assert set(bm.keys()) == MATCHUP_KEYS
    assert bm["opponent_id"] == "af_bowl" and bm["opponent_name"] == "Form Bowler"
    # 8 regular deliveries (Super Over excluded): 2 wides, 1 noball, 5 legal, 6 balls_faced
    assert bm["matches"] == 1
    assert bm["total_deliveries"] == 8
    assert bm["legal_balls"] == 5
    assert bm["balls_faced"] == 6
    assert bm["runs"] == 12           # 4 + 4(nb) + 4(non-boundary)
    assert bm["runs_conceded"] == 16  # 12 + 2(wd) + 1(nb) + 1(wd)
    assert bm["dismissals"] == 1      # ONLY bowled; run-out, retired hurt, Super Over caught excluded!
    assert bm["fours"] == 2 and bm["sixes"] == 0
    assert bm["batting_dot_balls"] == 3
    assert bm["bowler_dot_balls"] == 3
    assert bm["strict_dot_balls"] == 2  # legbye dot is bowler dot but NOT strict dot!
    assert bm["sample_size_tier"] == "very_small"

    bowl_resp = client.get("/players/af_bowl/bowling/matchups", params={"opponent_id": "af_bat"})
    assert bowl_resp.status_code == 200 and bowl_resp.headers["X-Total-Count"] == "1"
    wm = bowl_resp.json()[0]
    assert wm["opponent_id"] == "af_bat"
    for key in (
        "matches", "total_deliveries", "legal_balls", "balls_faced",
        "runs", "runs_conceded", "dismissals", "fours", "sixes",
        "batting_dot_balls", "bowler_dot_balls", "strict_dot_balls",
    ):
        assert wm[key] == bm[key]

    # Duplicate player names (h1 vs h2 Harmeet) stay strictly separate
    assert client.get("/players/h1/batting/matchups").headers["X-Total-Count"] == "1"
    assert client.get("/players/h2/batting/matchups").headers["X-Total-Count"] == "1"

    # Non-encounter filter returns empty
    empty = client.get("/players/af_bat/batting/matchups", params={"opponent_id": "af_zero"})
    assert empty.status_code == 200 and empty.headers["X-Total-Count"] == "0" and empty.json() == []

    # Invalid params -> 422
    assert client.get("/players/af_bat/batting/matchups", params={"sort": "bad"}).status_code == 422
    assert client.get("/players/af_bat/batting/matchups", params={"season": "2024' OR 1=1--"}).status_code == 422
    assert client.get("/players/af_bat/batting/matchups", params={"limit": 201}).status_code == 422
    assert client.get("/players/af_bowl/bowling/matchups", params={"sort": "runs"}).status_code == 422


def test_phases_full20_expanded_pp_and_exclusions(client, synthetic_advanced):
    bp = client.get("/players/af_bat/batting/phases").json()
    assert bp["cohort"] == "full_20"
    assert bp["excluded_shortened_innings"] == 1
    assert bp["excluded_abandoned_innings"] == 1
    assert bp["excluded_super_over_innings"] == 1
    assert bp["pp_expanded_trailing_zero_innings"] == 1
    assert [p["phase"] for p in bp["phases"]] == ["powerplay", "middle", "death"]
    pp, mid, dth = bp["phases"]
    # Over 5 (PP seq 1..10): 8 runs (4 true + 4 non-bdy), 3 balls_faced, 0 dismissals
    assert (pp["runs"], pp["balls_faced"], pp["dismissals"], pp["fours"]) == (8, 3, 0, 1)
    assert pp["average"] is None
    # Over 10 (middle): 4 runs (off nb), 2 balls_faced, 1 run-out dismissal
    assert (mid["runs"], mid["balls_faced"], mid["dismissals"], mid["average"]) == (4, 2, 1, 4.0)
    # Over 18 (death): 0 runs, 1 ball_faced, 1 bowled dismissal (repeated ball_number=1 wide ignored!)
    assert (dth["runs"], dth["balls_faced"], dth["dismissals"], dth["average"]) == (0, 1, 1, 0.0)

    wp = client.get("/players/af_bowl/bowling/phases").json()
    assert wp["cohort"] == "full_20"
    assert [p["phase"] for p in wp["phases"]] == ["powerplay", "middle", "death"]
    wpp, wmid, wdth = wp["phases"]
    assert (wpp["legal_balls"], wpp["total_deliveries"], wpp["runs_conceded"], wpp["wickets"]) == (3, 4, 10, 0)
    assert (wmid["legal_balls"], wmid["total_deliveries"], wmid["runs_conceded"], wmid["wickets"]) == (1, 2, 5, 0)
    assert (wdth["legal_balls"], wdth["total_deliveries"], wdth["runs_conceded"], wdth["wickets"]) == (1, 2, 1, 1)
    assert wpp["overs"] == "0.3"
    assert sum(p["legal_balls"] for p in wp["phases"]) == 5
    assert sum(p["runs_conceded"] for p in wp["phases"]) == 16
    assert sum(p["wickets"] for p in wp["phases"]) == 1


def test_optimized_identity_aliases_phase_ordinal_and_matchup_pagination(database, client):
    """A shared display name in another match cannot leak into a canonical player."""
    conn = psycopg2.connect(database)
    conn.autocommit = True
    mids = [996001, 996002, 996003]
    ids = ['g3_bat', 'g3_other', 'g3_shared', 'g3_bowl', 'g3_alt']

    def cleanup():
        with conn.cursor() as cur:
            cur.execute('DELETE FROM wickets WHERE match_id = ANY(%s)', (mids,))
            cur.execute('DELETE FROM deliveries WHERE match_id = ANY(%s)', (mids,))
            cur.execute('DELETE FROM match_innings WHERE match_id = ANY(%s)', (mids,))
            cur.execute('DELETE FROM match_squads WHERE match_id = ANY(%s)', (mids,))
            cur.execute('DELETE FROM matches WHERE match_id = ANY(%s)', (mids,))
            cur.execute('DELETE FROM players WHERE player_id = ANY(%s)', (ids,))

    cleanup()
    try:
        with conn.cursor() as cur:
            cur.executemany('INSERT INTO players (player_id, player_name) VALUES (%s,%s)', [
                ('g3_bat', 'Canonical Batter'), ('g3_other', 'Other Batter'),
                ('g3_shared', 'Second Shared'), ('g3_bowl', 'Canonical Bowler'),
                ('g3_alt', 'Alternate Bowler'),
            ])
            cur.executemany(
                "INSERT INTO matches (match_id,team_1,team_2,season,scheduled_overs,outcome_type) "
                "VALUES (%s,'Reds','Blues',%s,20,'winner')",
                [(996001, '2024'), (996002, '2024'), (996003, '2025')],
            )
            cur.executemany(
                "INSERT INTO match_innings (match_id,innings_number,batting_team,is_super_over,"
                "completed_legal_balls,wickets_fallen,is_all_out,has_miscounted_overs,"
                "miscounted_over_numbers,pp_type,pp_from_raw_token,pp_to_raw_token,"
                "pp_from_over_num,pp_from_ball_seq,pp_to_over_num,pp_to_ball_seq,"
                "pp_to_resolution,phase_eligibility) VALUES "
                "(%s,1,'Reds',FALSE,120,0,FALSE,FALSE,'{}','mandatory','0.1','5.1',"
                "0,1,5,1,'exact_token','full_20')",
                [(mid,) for mid in mids],
            )
            cur.executemany(
                'INSERT INTO match_squads (match_id,team_name,player_id,player_name) VALUES (%s,%s,%s,%s)', [
                    (996001, 'Reds', 'g3_bat', 'Shared'),
                    (996001, 'Reds', 'g3_other', 'Other Batter'),
                    (996001, 'Blues', 'g3_bowl', 'Old Bowler'),
                    (996002, 'Reds', 'g3_bat', 'New Batter'),
                    (996002, 'Blues', 'g3_bowl', 'New Bowler'),
                    (996002, 'Blues', 'g3_alt', 'Alternate Bowler'),
                    (996003, 'Reds', 'g3_shared', 'Shared'),
                    (996003, 'Blues', 'g3_alt', 'Old Bowler'),
                ],
            )
            cur.executemany(
                'INSERT INTO deliveries (match_id,innings_number,batting_team,over_number,ball_number,delivery_seq,'
                'batter,non_striker,bowler,batter_runs,extras_runs,total_runs,wides,noballs,byes,legbyes,penalty,non_boundary) '
                'VALUES (%s,1,\'Reds\',%s,%s,%s,%s,%s,%s,%s,0,%s,0,0,0,0,0,FALSE)', [
                    (996001, 5, 1, 1, 'Other Batter', 'Shared', 'Old Bowler', 1, 1),
                    (996001, 5, 2, 2, 'Shared', 'Other Batter', 'Old Bowler', 2, 2),
                    (996002, 10, 1, 1, 'New Batter', 'New Batter', 'New Bowler', 4, 4),
                    (996002, 18, 1, 2, 'New Batter', 'New Batter', 'Alternate Bowler', 1, 1),
                    (996003, 18, 1, 1, 'Shared', 'Shared', 'Old Bowler', 6, 6),
                ],
            )

        bp = client.get('/players/g3_bat/batting/phases').json()['phases']
        assert [(r['phase'], r['runs']) for r in bp] == [('middle', 6), ('death', 1)]
        assert client.get('/players/g3_shared/batting/phases').json()['phases'][0]['runs'] == 6
        wb = client.get('/players/g3_bowl/bowling/phases').json()['phases']
        assert [(r['phase'], r['runs_conceded']) for r in wb] == [('powerplay', 1), ('middle', 6)]
        assert client.get('/players/g3_alt/bowling/phases').json()['phases'][0]['runs_conceded'] == 7

        base = '/players/g3_bat/batting/matchups'
        first = client.get(base, params={'limit': 1, 'sort': 'runs'})
        second = client.get(base, params={'limit': 1, 'skip': 1, 'sort': 'runs'})
        empty = client.get(base, params={'limit': 1, 'skip': 2, 'sort': 'runs'})
        assert [r.headers['X-Total-Count'] for r in (first, second, empty)] == ['2', '2', '2']
        assert [first.json()[0]['opponent_id'], second.json()[0]['opponent_id']] == ['g3_bowl', 'g3_alt']
        assert empty.json() == []
        assert client.get(base, params={'season': '2025'}).headers['X-Total-Count'] == '0'
        assert client.get(base, params={'opponent_id': 'g3_bowl', 'min_balls': 3}).headers['X-Total-Count'] == '0'
        assert client.get(base, params={'opponent_id': 'g3_alt'}).json()[0]['runs'] == 1
        assert client.get(base, params={'limit': 200}).headers['X-Total-Count'] == '2'
        bowl = client.get('/players/g3_bowl/bowling/matchups')
        assert bowl.headers['X-Total-Count'] == '2'
        assert {r['opponent_id'] for r in bowl.json()} == {'g3_bat', 'g3_other'}
    finally:
        cleanup()
        conn.close()


def test_form_rolling_windows_and_consistency_distributions(client, synthetic_advanced):
    bform = client.get("/players/af_bat/batting/form", params={"limit": 12}).json()
    assert len(bform) == 12
    # Most recent first (2025-04-12..01)
    assert bform[0]["match_id"] == 998111 and bform[11]["match_id"] == 998100
    assert bform[0]["cumulative_runs"] == 500
    # Oldest 4 innings have rolling_5 = None; 5th (idx 7) has rolling_5 populated
    assert bform[11]["rolling_5"] is None and bform[8]["rolling_5"] is None
    assert bform[7]["rolling_5"]["sample_size"] == 5
    assert bform[7]["rolling_5"]["runs"] == 100  # 0+10+20+30+40
    assert bform[7]["rolling_5"]["mean_runs_per_innings"] == 20.0
    assert bform[7]["rolling_5"]["average"] == 25.0  # 100 / 4 outs
    # Oldest 9 have rolling_10 = None; 10th (idx 2) has rolling_10 populated
    assert bform[3]["rolling_10"] is None
    assert bform[2]["rolling_10"]["sample_size"] == 10
    # Zero-ball diamond duck innings (match 998110, idx 1) has strike_rate = None
    assert bform[1]["balls_faced"] == 0 and bform[1]["strike_rate"] is None

    wform = client.get("/players/af_bowl/bowling/form", params={"limit": 12}).json()
    assert len(wform) == 12
    assert wform[1]["legal_balls"] == 0 and wform[1]["economy"] is None and wform[1]["overs"] == "0.0"
    assert wform[0]["rolling_5"]["sample_size"] == 5
    assert wform[0]["rolling_10"]["sample_size"] == 10

    bc = client.get("/players/af_bat/batting/consistency").json()
    assert bc["cohort"] == "career" and bc["sample_size"] == 12
    assert bc["min_runs"] == 0 and bc["max_runs"] == 100
    assert bc["ducks"] == 2
    assert bc["thirty_plus"] == 8 and bc["fifty_plus"] == 5 and bc["hundred_plus"] == 1
    assert bc["not_outs"] == 2
    assert bc["average"] == 50.0  # 500 / 10
    bc5 = client.get("/players/af_bat/batting/consistency", params={"recent_innings": 5}).json()
    assert bc5["cohort"] == "last_5" and bc5["sample_size"] == 5

    # Single observation consistency: stddev_pop == 0.0, median == q1 == q3 == runs, iqr == 0.0
    sc = client.get("/players/af_single/batting/consistency").json()
    assert sc["sample_size"] == 1
    assert sc["mean_runs_per_innings"] == sc["median_runs"] == sc["q1_runs"] == sc["q3_runs"] == 25.0
    assert sc["stddev_runs_pop"] == 0.0 and sc["iqr_runs"] == 0.0
    assert sc["average"] is None  # not out

    # Bowling consistency excludes illegal-only spell from economy distribution (11 of 12)
    wc = client.get("/players/af_bowl/bowling/consistency").json()
    assert wc["sample_size"] == 12
    assert wc["economy_sample_size"] == 11
    assert wc["wicketless_innings"] == 5
    assert wc["one_plus_wickets"] == 7
    assert wc["two_plus_wickets"] == 4
    assert wc["four_wicket_hauls"] == 1
    assert wc["five_wicket_hauls"] == 1

    # Invalid consistency / form params -> 422
    assert client.get("/players/af_bat/batting/form", params={"limit": 51}).status_code == 422
    assert client.get("/players/af_bat/batting/consistency", params={"recent_innings": 0}).status_code == 422
