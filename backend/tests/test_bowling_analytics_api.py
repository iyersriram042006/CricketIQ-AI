"""Step 3D regression tests for bowling analytics endpoints and edge cases."""
from decimal import Decimal
import json

import psycopg2
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.schemas.bowling_analytics import BowlingOverviewResponse
from app.services import bowling_analytics as bowling_service
from conftest import build_database, extract, recreate

OVERVIEW_KEYS = {
    "player_id",
    "player_name",
    "matches",
    "innings",
    "matches_bowled",
    "legal_balls",
    "total_deliveries",
    "overs",
    "runs_conceded",
    "wickets",
    "average",
    "economy",
    "strike_rate",
    "maidens",
    "dot_balls",
    "strict_dot_balls",
    "dot_ball_percentage",
    "strict_dot_ball_percentage",
    "fours_conceded",
    "sixes_conceded",
    "boundary_ball_pct_conceded",
    "wides_balls",
    "wides_runs",
    "noballs_balls",
    "noballs_runs",
    "four_wicket_hauls",
    "five_wicket_hauls",
    "best_wickets",
    "best_runs_conceded",
    "best_legal_balls",
    "best_overs",
    "best_bowling",
    "best_match_id",
}

SPLIT_KEYS = {
    "innings",
    "matches_bowled",
    "legal_balls",
    "total_deliveries",
    "overs",
    "runs_conceded",
    "wickets",
    "average",
    "economy",
    "strike_rate",
    "maidens",
    "dot_balls",
    "strict_dot_balls",
    "dot_ball_percentage",
    "strict_dot_ball_percentage",
    "fours_conceded",
    "sixes_conceded",
    "boundary_ball_pct_conceded",
    "wides_balls",
    "wides_runs",
    "noballs_balls",
    "noballs_runs",
    "four_wicket_hauls",
    "five_wicket_hauls",
}

DISCIPLINE_KEYS = {
    "player_id",
    "player_name",
    "innings",
    "legal_balls",
    "total_deliveries",
    "illegal_deliveries",
    "wides_balls",
    "wides_runs",
    "noballs_balls",
    "noballs_runs",
    "legal_delivery_percentage",
    "wide_delivery_percentage",
    "noball_delivery_percentage",
    "fours_conceded",
    "sixes_conceded",
    "boundary_ball_pct_conceded",
    "dot_balls",
    "strict_dot_balls",
    "dot_ball_percentage",
    "strict_dot_ball_percentage",
}

BEST_KEYS = {
    "match_id",
    "match_date",
    "season",
    "bowling_team",
    "opponent",
    "venue",
    "wickets",
    "runs_conceded",
    "legal_balls",
    "overs",
    "maidens",
    "economy",
    "strike_rate",
    "is_shortened_innings",
}

INNINGS_KEYS = {
    "match_id",
    "match_date",
    "season",
    "bowling_team",
    "opponent",
    "venue",
    "innings_number",
    "innings_type",
    "legal_balls",
    "total_deliveries",
    "overs",
    "runs_conceded",
    "wickets",
    "maidens",
    "dot_balls",
    "strict_dot_balls",
    "dot_ball_percentage",
    "strict_dot_ball_percentage",
    "fours_conceded",
    "sixes_conceded",
    "boundary_ball_pct_conceded",
    "wides_balls",
    "wides_runs",
    "noballs_balls",
    "noballs_runs",
    "average",
    "economy",
    "strike_rate",
    "is_shortened_innings",
}

BOWLING_ENDPOINTS = (
    "/players/{pid}/bowling/overview",
    "/players/{pid}/bowling/seasons",
    "/players/{pid}/bowling/opponents",
    "/players/{pid}/bowling/venues",
    "/players/{pid}/bowling/innings-type",
    "/players/{pid}/bowling/wicket-types",
    "/players/{pid}/bowling/discipline",
    "/players/{pid}/bowling/best-performances",
    "/players/{pid}/bowling/innings",
)


def _is_int(v):
    return type(v) is int


def _is_float_or_none(v):
    return v is None or type(v) is float


def _assert_split_types(row):
    for key in (
        "innings",
        "matches_bowled",
        "legal_balls",
        "total_deliveries",
        "runs_conceded",
        "wickets",
        "maidens",
        "dot_balls",
        "strict_dot_balls",
        "fours_conceded",
        "sixes_conceded",
        "wides_balls",
        "wides_runs",
        "noballs_balls",
        "noballs_runs",
        "four_wicket_hauls",
        "five_wicket_hauls",
    ):
        assert _is_int(row[key]), f"{key}={row[key]!r}"
    assert type(row["overs"]) is str
    for key in (
        "average",
        "economy",
        "strike_rate",
        "dot_ball_percentage",
        "strict_dot_ball_percentage",
        "boundary_ball_pct_conceded",
    ):
        assert _is_float_or_none(row[key]), f"{key}={row[key]!r}"


def _cleanup_synthetic(conn, match_ids):
    with conn.cursor() as cur:
        cur.execute("DELETE FROM wicket_fielders WHERE fielder_id = 'bw_sub'")
        cur.execute("DELETE FROM wickets WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute("DELETE FROM deliveries WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute("DELETE FROM player_bowling_match_stats WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute(
            "DELETE FROM player_bowling_career_stats WHERE player_id IN "
            "('bw_star', 'bw_zero', 'bw_illeg', 'bw_page')"
        )
        cur.execute(
            "DELETE FROM player_career_stats WHERE player_id IN "
            "('bw_star', 'bw_zero', 'bw_illeg', 'bw_nobowl', 'bw_page')"
        )
        cur.execute("DELETE FROM match_innings WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute("DELETE FROM match_squads WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute("DELETE FROM matches WHERE match_id = ANY(%s)", (match_ids,))
        cur.execute(
            "DELETE FROM players WHERE player_id IN "
            "('bw_star', 'bw_zero', 'bw_illeg', 'bw_nobowl', 'bw_sub', 'bw_off', 'bw_page')"
        )
        cur.execute(
            "DELETE FROM team_aliases WHERE original_name IN "
            "('Old Hawks', 'Modern Hawks', 'Old Bears', 'Modern Bears')"
        )
        cur.execute("DELETE FROM teams WHERE team_id IN (9961, 9962)")
        cur.execute(
            "DELETE FROM venue_aliases WHERE original_name IN ('Heritage Oval', 'Modern Oval')"
        )
        cur.execute("DELETE FROM venues WHERE venue_id = 9961")


@pytest.fixture
def synthetic_bowling(database):
    conn = psycopg2.connect(database)
    conn.autocommit = True
    match_ids = [996001, 996002, 996003, 996004, *range(996100, 996155)]
    _cleanup_synthetic(conn, match_ids)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO teams (team_id, team_name) VALUES "
                "(9961, 'Modern Hawks'), (9962, 'Modern Bears')"
            )
            cur.execute(
                "INSERT INTO team_aliases (original_name, canonical_name) VALUES "
                "('Old Hawks', 'Modern Hawks'), ('Modern Hawks', 'Modern Hawks'), "
                "('Old Bears', 'Modern Bears'), ('Modern Bears', 'Modern Bears')"
            )
            cur.execute("INSERT INTO venues (venue_id, venue_name) VALUES (9961, 'Modern Oval')")
            cur.execute(
                "INSERT INTO venue_aliases (original_name, canonical_name) VALUES "
                "('Heritage Oval', 'Modern Oval'), ('Modern Oval', 'Modern Oval')"
            )
            cur.execute(
                "INSERT INTO players (player_id, player_name) VALUES "
                "('bw_star', 'Star Bowler'), "
                "('bw_zero', 'Wicketless Bowler'), "
                "('bw_illeg', 'Illegal Only'), "
                "('bw_nobowl', 'Non Bowler'), "
                "('bw_sub', 'Sub Fielder'), "
                "('bw_off', 'Official Only'), "
                "('bw_page', 'Paged Bowler')"
            )

            cur.execute(
                "INSERT INTO matches "
                "(match_id, team_1, team_2, venue, city, season, toss_winner, toss_decision, "
                "match_winner, match_date, scheduled_overs, outcome_type, result_method, eliminator_team) VALUES "
                "(996001, 'Old Bears', 'Old Hawks', 'Heritage Oval', 'City', '2020/21', "
                "'Old Bears', 'bat', 'Old Hawks', '2020-10-01', 20, 'winner', NULL, NULL), "
                "(996002, 'Modern Bears', 'Modern Hawks', 'Modern Oval', 'City', '2021', "
                "'Modern Bears', 'bat', 'Modern Hawks', '2021-04-05', 10, 'winner', 'D/L', NULL), "
                "(996003, 'Modern Hawks', 'Modern Bears', 'Modern Oval', 'City', '2022', "
                "'Modern Hawks', 'bat', 'Modern Hawks', '2022-04-10', 20, 'winner', NULL, NULL), "
                "(996004, 'Modern Hawks', 'Modern Bears', 'Modern Oval', 'City', '2023', "
                "'Modern Hawks', 'bat', 'Modern Hawks', '2023-04-12', 20, 'winner', NULL, NULL)"
            )
            cur.execute(
                "INSERT INTO match_innings "
                "(match_id, innings_number, batting_team, is_super_over, completed_legal_balls, "
                "wickets_fallen, is_all_out, has_miscounted_overs, miscounted_over_numbers, phase_eligibility) VALUES "
                "(996001, 1, 'Old Bears', FALSE, 120, 6, FALSE, FALSE, '{}', 'full_20'), "
                "(996001, 2, 'Old Hawks', FALSE, 110, 4, FALSE, FALSE, '{}', 'full_20'), "
                "(996002, 1, 'Modern Bears', FALSE, 60, 5, FALSE, FALSE, '{}', 'shortened'), "
                "(996002, 2, 'Modern Hawks', FALSE, 55, 2, FALSE, FALSE, '{}', 'shortened'), "
                "(996003, 1, 'Modern Hawks', FALSE, 120, 5, FALSE, FALSE, '{}', 'full_20'), "
                "(996003, 2, 'Modern Bears', FALSE, 118, 6, FALSE, FALSE, '{}', 'full_20'), "
                "(996004, 1, 'Modern Hawks', FALSE, 120, 3, FALSE, FALSE, '{}', 'full_20'), "
                "(996004, 2, 'Modern Bears', FALSE, 120, 5, FALSE, FALSE, '{}', 'full_20'), "
                "(996004, 3, 'Modern Hawks', TRUE, 6, 1, FALSE, FALSE, '{}', NULL)"
            )
            cur.execute(
                "INSERT INTO match_squads (match_id, team_name, player_id, player_name) VALUES "
                "(996001, 'Old Hawks', 'bw_star', 'Star Bowler'), "
                "(996001, 'Old Hawks', 'bw_zero', 'Wicketless Bowler'), "
                "(996001, 'Old Hawks', 'bw_illeg', 'Illegal Only'), "
                "(996001, 'Old Hawks', 'bw_nobowl', 'Non Bowler'), "
                "(996002, 'Modern Hawks', 'bw_star', 'Star Bowler'), "
                "(996003, 'Modern Hawks', 'bw_star', 'Star Bowler'), "
                "(996004, 'Modern Hawks', 'bw_star', 'Star Bowler')"
            )

            # Match spells:
            # 996001 (inn 1, full_20, aliases): 4 wickets (exact 4W), 20 runs, 24 legal, 26 total (1 wd=2, 1 nb=1), 1 four, 1 six, 1 maiden
            # 996002 (inn 1, shortened): 5 wickets (5W+), 18 runs, 18 legal, 19 total (1 wd=1), 0 four, 0 six, 1 maiden
            # 996003 (inn 2 defending, full_20): tied 4/20 in 18 legal balls (faster than 24 legal -> ranks ahead of 996001!)
            cur.execute(
                "INSERT INTO player_bowling_match_stats "
                "(match_id, player_id, player_name, innings_number, season, venue, opponent, is_shortened_innings, "
                "legal_balls, total_deliveries, runs_conceded, wickets, maidens, dot_balls, strict_dot_balls, "
                "fours_conceded, sixes_conceded, wides_balls, wides_runs, noballs_balls, noballs_runs, "
                "economy, strike_rate, average) VALUES "
                "(996001, 'bw_star', 'Star Bowler', 1, '2020/21', 'Heritage Oval', 'Old Bears', FALSE, "
                "24, 26, 20, 4, 1, 12, 10, 1, 1, 1, 2, 1, 1, 5.00, 6.00, 5.00), "
                "(996002, 'bw_star', 'Star Bowler', 1, '2021', 'Modern Oval', 'Modern Bears', TRUE, "
                "18, 19, 18, 5, 1, 9, 9, 0, 0, 1, 1, 0, 0, 6.00, 3.60, 3.60), "
                "(996003, 'bw_star', 'Star Bowler', 2, '2022', 'Modern Oval', 'Modern Bears', FALSE, "
                "18, 18, 20, 4, 0, 8, 7, 2, 1, 0, 0, 0, 0, 6.67, 4.50, 5.00), "
                "(996001, 'bw_zero', 'Wicketless Bowler', 1, '2020/21', 'Heritage Oval', 'Old Bears', FALSE, "
                "12, 12, 15, 0, 0, 4, 3, 1, 0, 0, 0, 0, 0, 7.50, NULL, NULL), "
                "(996001, 'bw_illeg', 'Illegal Only', 1, '2020/21', 'Heritage Oval', 'Old Bears', FALSE, "
                "0, 2, 7, 0, 0, 0, 0, 1, 0, 1, 2, 1, 1, NULL, NULL, NULL)"
            )
            cur.execute(
                "INSERT INTO player_career_stats (player_id, player_name, matches, innings, not_outs, runs, balls_faced) VALUES "
                "('bw_star', 'Star Bowler', 4, 0, 0, 0, 0), "
                "('bw_zero', 'Wicketless Bowler', 1, 0, 0, 0, 0), "
                "('bw_illeg', 'Illegal Only', 1, 0, 0, 0, 0), "
                "('bw_nobowl', 'Non Bowler', 1, 0, 0, 0, 0)"
            )
            # Career aggregate for bw_star: 42+18=60 legal, 63 total, 58 runs, 13 wkts, 2 maidens,
            # 29 dots, 26 strict, 3 fours, 2 sixes, 2 wb/3 wr, 1 nb/1 nr, 2x4W, 1x5W+, best 5/18 (996002)
            cur.execute(
                "INSERT INTO player_bowling_career_stats "
                "(player_id, player_name, matches_bowled, legal_balls, total_deliveries, runs_conceded, "
                "wickets, maidens, dot_balls, strict_dot_balls, fours_conceded, sixes_conceded, "
                "wides_balls, wides_runs, noballs_balls, noballs_runs, four_wicket_hauls, five_wicket_hauls, "
                "best_wickets, best_runs_conceded, best_legal_balls, best_match_id, "
                "economy, average, strike_rate, boundary_ball_pct_conceded) VALUES "
                "('bw_star', 'Star Bowler', 3, 60, 63, 58, 13, 2, 29, 26, 3, 2, 2, 3, 1, 1, 2, 1, "
                "5, 18, 18, 996002, 5.80, 4.46, 4.62, 8.20), "
                "('bw_zero', 'Wicketless Bowler', 1, 12, 12, 15, 0, 0, 4, 3, 1, 0, 0, 0, 0, 0, 0, 0, "
                "0, 15, 12, 996001, 7.50, NULL, NULL, 8.33), "
                "('bw_illeg', 'Illegal Only', 1, 0, 2, 7, 0, 0, 0, 0, 1, 0, 1, 2, 1, 1, 0, 0, "
                "0, 7, 0, 996001, NULL, NULL, NULL, 100.00)"
            )

            # Wickets for bw_star (13 credited + non-credited + Super Over excluded)
            wicket_rows = [
                # 996001 (4 credited: 2 caught, 1 caught and bowled, 1 bowled) + run out & retired hurt excluded
                (9960001, 996001, 1, "Old Bears", 0, 1, "B1", "Star Bowler", "F1", "caught"),
                (9960002, 996001, 1, "Old Bears", 0, 2, "B2", "Star Bowler", "F1", "caught"),
                (9960003, 996001, 1, "Old Bears", 0, 3, "B3", "Star Bowler", None, "caught and bowled"),
                (9960004, 996001, 1, "Old Bears", 0, 4, "B4", "Star Bowler", None, "bowled"),
                (9960005, 996001, 1, "Old Bears", 0, 5, "B5", "Star Bowler", "F1", "run out"),
                (9960006, 996001, 1, "Old Bears", 0, 6, "B6", "Star Bowler", None, "retired hurt"),
                # 996002 shortened (5 credited: 2 lbw, 1 stumped, 1 hit wicket, 1 bowled) + retired out excluded
                (9960007, 996002, 1, "Modern Bears", 0, 1, "B1", "Star Bowler", None, "lbw"),
                (9960008, 996002, 1, "Modern Bears", 0, 2, "B2", "Star Bowler", None, "lbw"),
                (9960009, 996002, 1, "Modern Bears", 0, 3, "B3", "Star Bowler", "WK", "stumped"),
                (9960010, 996002, 1, "Modern Bears", 0, 4, "B4", "Star Bowler", None, "hit wicket"),
                (9960011, 996002, 1, "Modern Bears", 0, 5, "B5", "Star Bowler", None, "bowled"),
                (9960012, 996002, 1, "Modern Bears", 0, 6, "B6", "Star Bowler", None, "retired out"),
                # 996003 (4 credited: 3 caught, 1 bowled) + obstructing the field excluded
                (9960013, 996003, 2, "Modern Bears", 0, 1, "B1", "Star Bowler", "F1", "caught"),
                (9960014, 996003, 2, "Modern Bears", 0, 2, "B2", "Star Bowler", "F1", "caught"),
                (9960015, 996003, 2, "Modern Bears", 0, 3, "B3", "Star Bowler", "F1", "caught"),
                (9960016, 996003, 2, "Modern Bears", 0, 4, "B4", "Star Bowler", None, "bowled"),
                (9960017, 996003, 2, "Modern Bears", 0, 5, "B5", "Star Bowler", None, "obstructing the field"),
                # 996004 Super Over wicket must be excluded
                (9960018, 996004, 3, "Modern Hawks", 0, 1, "B1", "Star Bowler", None, "bowled"),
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
            # Substitute-only fielder (not in match_squads)
            cur.execute(
                "INSERT INTO wicket_fielders (wicket_id, fielder_seq, fielder_id, fielder_name, is_substitute) "
                "VALUES (9960001, 1, 'bw_sub', 'Sub Fielder', TRUE)"
            )

            # 55 bowling spells for pagination & filter tests on bw_page
            for offset in range(55):
                mid = 996100 + offset
                day = 1 + (offset // 2)
                season = "2024" if offset < 30 else "2025"
                inn_num = 1 if offset % 2 == 0 else 2
                opp = "Old Bears" if offset % 3 == 0 else "Modern Bears"
                bowl_team = "Old Hawks" if offset % 5 == 0 else "Modern Hawks"
                ven = "Heritage Oval" if offset % 4 == 0 else "Modern Oval"
                t1, t2 = (opp, bowl_team) if inn_num == 1 else (bowl_team, opp)
                shortened = offset >= 50
                wkts = offset % 5
                runs = 20 + offset
                cur.execute(
                    "INSERT INTO matches "
                    "(match_id, team_1, team_2, venue, city, season, toss_winner, toss_decision, "
                    "match_winner, match_date, scheduled_overs, outcome_type, result_method, eliminator_team) "
                    "VALUES (%s, %s, %s, %s, 'City', %s, %s, 'bat', %s, %s, 20, 'winner', NULL, NULL)",
                    (mid, t1, t2, ven, season, t1, t1, f"{season}-04-{day:02d}"),
                )
                cur.execute(
                    "INSERT INTO match_innings "
                    "(match_id, innings_number, batting_team, is_super_over, completed_legal_balls, "
                    "wickets_fallen, is_all_out, has_miscounted_overs, miscounted_over_numbers, phase_eligibility) "
                    "VALUES (%s, %s, %s, FALSE, 120, 4, FALSE, FALSE, '{}', %s)",
                    (mid, inn_num, opp, "shortened" if shortened else "full_20"),
                )
                cur.execute(
                    "INSERT INTO match_squads (match_id, team_name, player_id, player_name) "
                    "VALUES (%s, %s, 'bw_page', 'Paged Bowler')",
                    (mid, bowl_team),
                )
                cur.execute(
                    "INSERT INTO player_bowling_match_stats "
                    "(match_id, player_id, player_name, innings_number, season, venue, opponent, is_shortened_innings, "
                    "legal_balls, total_deliveries, runs_conceded, wickets, maidens, dot_balls, strict_dot_balls, "
                    "fours_conceded, sixes_conceded, wides_balls, wides_runs, noballs_balls, noballs_runs, "
                    "economy, strike_rate, average) VALUES "
                    "(%s, 'bw_page', 'Paged Bowler', %s, %s, %s, %s, %s, 24, 24, %s, %s, 0, 8, 8, 2, 1, 0, 0, 0, 0, "
                    "%s, %s, %s)",
                    (
                        mid,
                        inn_num,
                        season,
                        ven,
                        opp,
                        shortened,
                        runs,
                        wkts,
                        round(6.0 * runs / 24, 2),
                        round(24.0 / wkts, 2) if wkts else None,
                        round(float(runs) / wkts, 2) if wkts else None,
                    ),
                )
            cur.execute(
                "INSERT INTO player_career_stats (player_id, player_name, matches, innings, not_outs, runs, balls_faced) "
                "VALUES ('bw_page', 'Paged Bowler', 55, 0, 0, 0, 0)"
            )
            cur.execute(
                "INSERT INTO player_bowling_career_stats "
                "(player_id, player_name, matches_bowled, legal_balls, total_deliveries, runs_conceded, "
                "wickets, maidens, dot_balls, strict_dot_balls, fours_conceded, sixes_conceded, "
                "wides_balls, wides_runs, noballs_balls, noballs_runs, four_wicket_hauls, five_wicket_hauls, "
                "best_wickets, best_runs_conceded, best_legal_balls, best_match_id, "
                "economy, average, strike_rate, boundary_ball_pct_conceded) VALUES "
                "('bw_page', 'Paged Bowler', 55, 1320, 1320, 2585, 110, 0, 440, 440, 110, 55, 0, 0, 0, 0, 11, 0, "
                "4, 24, 24, 996104, 11.75, 23.50, 12.00, 12.50)"
            )
        yield
    finally:
        _cleanup_synthetic(conn, match_ids)
        conn.close()


def test_bowling_eligibility_unknown_and_officials_only(client, synthetic_bowling):
    assert client.get("/players/bw_off").status_code == 200
    for template in BOWLING_ENDPOINTS:
        assert client.get(template.format(pid="does_not_exist")).status_code == 404
        assert client.get(template.format(pid="bw_off")).status_code == 404
        assert client.get(template.format(pid="u1")).status_code == 404
        assert client.get(template.format(pid="' OR 1=1--")).status_code == 404


def test_non_bowler_and_substitute_only_empty_responses(client, synthetic_bowling):
    for pid, expected_matches in (("bw_sub", 0), ("bw_nobowl", 1)):
        ov_resp = client.get(f"/players/{pid}/bowling/overview")
        assert ov_resp.status_code == 200
        ov = ov_resp.json()
        assert set(ov.keys()) == OVERVIEW_KEYS
        _assert_split_types(ov)
        assert ov["matches"] == expected_matches
        assert ov["innings"] == 0
        assert ov["matches_bowled"] == 0
        assert ov["overs"] == "0.0"
        assert ov["wickets"] == 0
        assert ov["average"] is None
        assert ov["economy"] is None
        assert ov["strike_rate"] is None
        assert ov["dot_ball_percentage"] is None
        assert ov["strict_dot_ball_percentage"] is None
        assert ov["boundary_ball_pct_conceded"] is None
        assert ov["best_wickets"] is None
        assert ov["best_runs_conceded"] is None
        assert ov["best_legal_balls"] is None
        assert ov["best_overs"] is None
        assert ov["best_bowling"] is None
        assert ov["best_match_id"] is None

        wt = client.get(f"/players/{pid}/bowling/wicket-types").json()
        assert wt == {
            "player_id": pid,
            "player_name": ov["player_name"],
            "innings": 0,
            "wickets": 0,
            "breakdown": [],
        }
        disc = client.get(f"/players/{pid}/bowling/discipline").json()
        assert set(disc.keys()) == DISCIPLINE_KEYS
        assert disc["innings"] == 0
        assert disc["legal_delivery_percentage"] is None
        assert disc["wide_delivery_percentage"] is None
        assert disc["noball_delivery_percentage"] is None
        assert disc["boundary_ball_pct_conceded"] is None
        assert disc["dot_ball_percentage"] is None
        assert disc["strict_dot_ball_percentage"] is None

        for suffix in ("seasons", "opponents", "venues", "innings-type", "best-performances"):
            resp = client.get(f"/players/{pid}/bowling/{suffix}")
            assert resp.status_code == 200
            assert resp.json() == []

        hist = client.get(f"/players/{pid}/bowling/innings")
        assert hist.status_code == 200
        assert hist.headers["X-Total-Count"] == "0"
        assert hist.json() == []


def test_bowling_overview_splits_wickets_discipline_and_best_ties(client, synthetic_bowling):
    ov = client.get("/players/bw_star/bowling/overview").json()
    assert set(ov.keys()) == OVERVIEW_KEYS
    _assert_split_types(ov)
    assert ov["matches"] == 4
    assert ov["matches_bowled"] == 3
    assert ov["innings"] == 3
    assert ov["legal_balls"] == 60
    assert ov["total_deliveries"] == 63
    assert ov["overs"] == "10.0"
    assert ov["runs_conceded"] == 58
    assert ov["wickets"] == 13
    assert ov["four_wicket_hauls"] == 2
    assert ov["five_wicket_hauls"] == 1
    assert ov["best_wickets"] == 5
    assert ov["best_runs_conceded"] == 18
    assert ov["best_legal_balls"] == 18
    assert ov["best_overs"] == "3.0"
    assert ov["best_bowling"] == "5/18"
    assert ov["best_match_id"] == 996002
    assert ov["average"] == 4.46
    assert ov["economy"] == 5.8
    assert ov["strike_rate"] == 4.62
    assert ov["dot_ball_percentage"] == 48.33
    assert ov["strict_dot_ball_percentage"] == 43.33
    assert ov["boundary_ball_pct_conceded"] == 8.2

    # Seasons chronological ASC & include_shortened toggle
    seasons_all = client.get("/players/bw_star/bowling/seasons").json()
    assert [r["season"] for r in seasons_all] == ["2020/21", "2021", "2022"]
    for row in seasons_all:
        assert set(row.keys()) == SPLIT_KEYS | {"season"}
        _assert_split_types(row)
    seasons_full = client.get("/players/bw_star/bowling/seasons", params={"include_shortened": "false"}).json()
    assert [r["season"] for r in seasons_full] == ["2020/21", "2022"]

    # Opponents & venues collapse historical aliases into canonical identities
    opps = client.get("/players/bw_star/bowling/opponents").json()
    assert len(opps) == 1
    assert opps[0]["opponent"] == "Modern Bears"
    assert opps[0]["wickets"] == 13
    venues = client.get("/players/bw_star/bowling/venues").json()
    assert len(venues) == 1
    assert venues[0]["venue"] == "Modern Oval"
    assert venues[0]["wickets"] == 13

    # Innings type: bowling_first vs defending
    it = client.get("/players/bw_star/bowling/innings-type").json()
    assert [(r["innings_number"], r["innings_type"], r["innings"]) for r in it] == [
        (1, "bowling_first", 2),
        (2, "defending", 1),
    ]
    it_full = client.get("/players/bw_star/bowling/innings-type", params={"include_shortened": "false"}).json()
    assert [(r["innings_number"], r["innings"]) for r in it_full] == [(1, 1), (2, 1)]

    # Wicket types keep 'caught and bowled' distinct from 'caught' and exclude non-bowler dismissals & Super Over
    wt_all = client.get("/players/bw_star/bowling/wicket-types").json()
    assert wt_all["innings"] == 3
    assert wt_all["wickets"] == 13
    assert sum(e["count"] for e in wt_all["breakdown"]) == 13
    assert wt_all["breakdown"] == [
        {"wicket_type": "caught", "count": 5, "percentage_of_wickets": 38.46},
        {"wicket_type": "bowled", "count": 3, "percentage_of_wickets": 23.08},
        {"wicket_type": "lbw", "count": 2, "percentage_of_wickets": 15.38},
        {"wicket_type": "caught and bowled", "count": 1, "percentage_of_wickets": 7.69},
        {"wicket_type": "hit wicket", "count": 1, "percentage_of_wickets": 7.69},
        {"wicket_type": "stumped", "count": 1, "percentage_of_wickets": 7.69},
    ]
    wt_full = client.get("/players/bw_star/bowling/wicket-types", params={"include_shortened": "false"}).json()
    assert wt_full["innings"] == 2
    assert wt_full["wickets"] == 8
    assert sum(e["count"] for e in wt_full["breakdown"]) == 8

    # Discipline ratios use total_deliveries for delivery %, legal+noballs for boundary %, legal for dot %
    disc = client.get("/players/bw_star/bowling/discipline").json()
    assert set(disc.keys()) == DISCIPLINE_KEYS
    assert disc["illegal_deliveries"] == 3
    assert disc["wides_balls"] == 2 and disc["wides_runs"] == 3
    assert disc["noballs_balls"] == 1 and disc["noballs_runs"] == 1
    assert disc["legal_delivery_percentage"] == 95.24  # 60 / 63
    assert disc["wide_delivery_percentage"] == 3.17    # 2 / 63
    assert disc["noball_delivery_percentage"] == 1.59  # 1 / 63
    assert disc["boundary_ball_pct_conceded"] == 8.2   # 5 / 61
    assert disc["dot_ball_percentage"] == 48.33        # 29 / 60
    assert disc["strict_dot_ball_percentage"] == 43.33 # 26 / 60

    # Best performances tie-breaker: 5/18 (996002), then 4/20 in 18 balls (996003) ahead of 4/20 in 24 balls (996001)
    best = client.get("/players/bw_star/bowling/best-performances").json()
    assert [b["match_id"] for b in best] == [996002, 996003, 996001]
    assert set(best[0].keys()) == BEST_KEYS
    assert best[2]["bowling_team"] == "Modern Hawks"
    assert best[2]["opponent"] == "Modern Bears"
    assert best[2]["venue"] == "Modern Oval"
    best_full = client.get("/players/bw_star/bowling/best-performances", params={"include_shortened": "false", "limit": 2}).json()
    assert [b["match_id"] for b in best_full] == [996003, 996001]
    best_s = client.get("/players/bw_star/bowling/best-performances", params={"season": "2020/21"}).json()
    assert [b["match_id"] for b in best_s] == [996001]


def test_wicketless_and_illegal_delivery_only_spells(client, synthetic_bowling):
    zw = client.get("/players/bw_zero/bowling/overview").json()
    assert zw["innings"] == 1 and zw["wickets"] == 0 and zw["legal_balls"] == 12
    assert zw["average"] is None and zw["strike_rate"] is None and zw["economy"] == 7.5
    assert zw["best_bowling"] == "0/15"
    assert client.get("/players/bw_zero/bowling/wicket-types").json()["breakdown"] == []

    il = client.get("/players/bw_illeg/bowling/overview").json()
    assert il["innings"] == 1 and il["legal_balls"] == 0 and il["total_deliveries"] == 2
    assert il["overs"] == "0.0"
    assert il["economy"] is None and il["average"] is None and il["strike_rate"] is None
    assert il["dot_ball_percentage"] is None and il["strict_dot_ball_percentage"] is None
    assert il["boundary_ball_pct_conceded"] == 100.0  # 1 four off noball / (0 legal + 1 noball)

    il_disc = client.get("/players/bw_illeg/bowling/discipline").json()
    assert il_disc["illegal_deliveries"] == 2
    assert il_disc["legal_delivery_percentage"] == 0.0
    assert il_disc["wide_delivery_percentage"] == 50.0
    assert il_disc["noball_delivery_percentage"] == 50.0
    assert il_disc["dot_ball_percentage"] is None
    assert il_disc["strict_dot_ball_percentage"] is None


def test_bowling_innings_pagination_filters_and_injection_safety(client, synthetic_bowling):
    page1_resp = client.get("/players/bw_page/bowling/innings")
    assert page1_resp.status_code == 200
    assert page1_resp.headers["X-Total-Count"] == "55"
    page1 = page1_resp.json()
    assert len(page1) == 50
    assert set(page1[0].keys()) == INNINGS_KEYS
    keys1 = [(r["match_date"], r["match_id"]) for r in page1]
    assert keys1 == sorted(keys1, reverse=True)
    assert {r["bowling_team"] for r in page1} == {"Modern Hawks"}
    assert {r["opponent"] for r in page1} == {"Modern Bears"}
    assert {r["venue"] for r in page1} == {"Modern Oval"}

    page2 = client.get("/players/bw_page/bowling/innings", params={"skip": 50})
    assert page2.headers["X-Total-Count"] == "55"
    assert len(page2.json()) == 5
    assert {r["match_id"] for r in page1}.isdisjoint({r["match_id"] for r in page2.json()})

    asc = client.get("/players/bw_page/bowling/innings", params={"sort": "asc", "limit": 200}).json()
    assert len(asc) == 55
    asc_keys = [(r["match_date"], r["match_id"]) for r in asc]
    assert asc_keys == sorted(asc_keys)

    no_short = client.get("/players/bw_page/bowling/innings", params={"include_shortened": "false", "limit": 200})
    assert no_short.headers["X-Total-Count"] == "50"
    assert all(not r["is_shortened_innings"] for r in no_short.json())

    # Alias and canonical filters agree
    assert (
        client.get("/players/bw_page/bowling/innings", params={"opponent": "Old Bears"}).headers["X-Total-Count"]
        == client.get("/players/bw_page/bowling/innings", params={"opponent": "Modern Bears"}).headers["X-Total-Count"]
        == "55"
    )
    assert (
        client.get("/players/bw_page/bowling/innings", params={"venue": "Heritage Oval"}).headers["X-Total-Count"]
        == client.get("/players/bw_page/bowling/innings", params={"venue": "Modern Oval"}).headers["X-Total-Count"]
        == "55"
    )

    filtered = client.get(
        "/players/bw_page/bowling/innings",
        params={"season": "2024", "innings_type": "defending", "min_wickets": 3},
    )
    assert filtered.status_code == 200
    assert len(filtered.json()) > 0
    for r in filtered.json():
        assert r["season"] == "2024" and r["innings_type"] == "defending" and r["wickets"] >= 3

    for literal in ("' OR '1'='1", "%_\\'"):
        r = client.get("/players/bw_page/bowling/innings", params={"opponent": literal})
        assert r.status_code == 200 and r.headers["X-Total-Count"] == "0" and r.json() == []
        vr = client.get("/players/bw_page/bowling/innings", params={"venue": literal})
        assert vr.status_code == 200 and vr.headers["X-Total-Count"] == "0" and vr.json() == []

    bad_params = [
        {"season": "2026' OR 1=1--"},
        {"innings_type": "chasing"},
        {"min_wickets": -1},
        {"min_wickets": 11},
        {"limit": 0},
        {"limit": 201},
        {"skip": -1},
        {"sort": "wickets"},
        {"opponent": "   "},
        {"venue": "   "},
    ]
    for params in bad_params:
        assert client.get("/players/bw_page/bowling/innings", params=params).status_code == 422, params
    assert client.get("/players/bw_star/bowling/best-performances", params={"limit": 51}).status_code == 422
    assert client.get("/players/bw_star/bowling/best-performances", params={"season": "bad"}).status_code == 422


def test_bowling_pipeline_edge_cases_end_to_end(tmp_path):
    """Verify real extraction -> backfill -> stats_pipeline -> bowling_service on edge cases."""
    def ball(batter, ns, bowler, bruns=0, extras=None, non_boundary=False, out=None):
        ex = extras or {}
        ex_sum = sum(ex.values())
        d = {
            "batter": batter,
            "non_striker": ns,
            "bowler": bowler,
            "runs": {"batter": bruns, "extras": ex_sum, "total": bruns + ex_sum},
        }
        if ex:
            d["extras"] = ex
        if non_boundary:
            d["runs"]["non_boundary"] = True
        if out:
            d["wickets"] = [{"player_out": out[0], "kind": out[1]}]
        return d

    raw_match = {
        "info": {
            "dates": ["2026-04-01"],
            "teams": ["AlphaXI", "BetaXI"],
            "venue": "Edge Ground",
            "city": "City",
            "season": "2026",
            "overs": 20,
            "outcome": {"winner": "AlphaXI"},
            "toss": {"winner": "AlphaXI", "decision": "bat"},
            "players": {"AlphaXI": ["Bat1", "Bat2", "Bat3"], "BetaXI": ["Bowl1", "Bowl2", "Bowl3"]},
            "registry": {
                "people": {
                    "Bat1": "eb1", "Bat2": "eb2", "Bat3": "eb3",
                    "Bowl1": "ew1", "Bowl2": "ew2", "Bowl3": "ew3",
                }
            },
            "miscounted_overs": {"1": {"balls": 5}},
        },
        "innings": [
            {
                "team": "AlphaXI",
                "overs": [
                    # Over 0 (Bowl1): strict 6-legal maiden with bye, legbye, and penalty (0 bowler runs, 3 strict dots)
                    {
                        "over": 0,
                        "deliveries": [
                            ball("Bat1", "Bat2", "Bowl1", extras={"byes": 2}),
                            ball("Bat1", "Bat2", "Bowl1", extras={"legbyes": 1}),
                            ball("Bat1", "Bat2", "Bowl1", extras={"penalty": 5}),
                            ball("Bat1", "Bat2", "Bowl1"),
                            ball("Bat1", "Bat2", "Bowl1"),
                            ball("Bat1", "Bat2", "Bowl1"),
                        ],
                    },
                    # Over 1 (Bowl2): miscounted 5-ball 0-run over -> NOT a maiden
                    {
                        "over": 1,
                        "deliveries": [ball("Bat1", "Bat2", "Bowl2") for _ in range(5)],
                    },
                    # Over 2: split over (Bowl1 3 balls, Bowl3 3 balls, 0 runs) -> NOT a maiden
                    {
                        "over": 2,
                        "deliveries": (
                            [ball("Bat1", "Bat2", "Bowl1") for _ in range(3)]
                            + [ball("Bat1", "Bat2", "Bowl3") for _ in range(3)]
                        ),
                    },
                    # Over 3 (Bowl1): multi-run wide (5), no-ball (2) + true 4, non-boundary 4 & 6
                    {
                        "over": 3,
                        "deliveries": [
                            ball("Bat1", "Bat2", "Bowl1", extras={"wides": 5}),
                            ball("Bat1", "Bat2", "Bowl1", bruns=4, extras={"noballs": 2}),
                            ball("Bat1", "Bat2", "Bowl1", bruns=4, non_boundary=True),
                            ball("Bat1", "Bat2", "Bowl1", bruns=6, non_boundary=True),
                        ],
                    },
                ],
            },
            # Regular 2nd innings (so Super Over is innings 3, matching Cricsheet invariant)
            {
                "team": "BetaXI",
                "overs": [
                    {
                        "over": 0,
                        "deliveries": [ball("Bowl1", "Bowl2", "Bat1", bruns=1)],
                    }
                ],
            },
            # Super Over bowling must be completely excluded
            {
                "team": "AlphaXI",
                "super_over": True,
                "overs": [
                    {
                        "over": 0,
                        "deliveries": [
                            ball("Bat1", "Bat2", "Bowl1", bruns=6, out=("Bat1", "bowled")),
                        ],
                    }
                ],
            },
        ],
    }
    raw_dir = tmp_path / "data" / "raw"
    raw_dir.mkdir(parents=True)
    (raw_dir / "1.json").write_text(json.dumps(raw_match))
    extract(tmp_path)
    edge_url = recreate("cricketiq_bowling_edge_test")
    engine = create_engine(edge_url)
    try:
        build_database(edge_url, tmp_path)
        with Session(engine) as session:
            b1 = bowling_service.get_bowling_overview(session, "ew1")
            # 6 + 3 + 2 legal = 11 legal, +1 wd +1 nb = 13 total; runs = 5+2+4+4+6 = 21; 1 maiden; 1 true four, 0 six
            assert b1["legal_balls"] == 11
            assert b1["total_deliveries"] == 13
            assert b1["overs"] == "1.5"
            assert b1["runs_conceded"] == 21
            assert b1["maidens"] == 1
            assert b1["dot_balls"] == 9         # 6 (ov 0 incl. bye/lb/pen) + 3 (ov 2)
            assert b1["strict_dot_balls"] == 6  # 3 (ov 0) + 3 (ov 2)
            assert b1["wides_balls"] == 1 and b1["wides_runs"] == 5
            assert b1["noballs_balls"] == 1 and b1["noballs_runs"] == 2
            assert b1["fours_conceded"] == 1 and b1["sixes_conceded"] == 0
            assert b1["wickets"] == 0           # Super Over wicket excluded
            assert b1["boundary_ball_pct_conceded"] == Decimal("8.33")  # 1 / (11 + 1)
            validated = BowlingOverviewResponse.model_validate(b1)
            assert validated.boundary_ball_pct_conceded == 8.33
            assert type(validated.boundary_ball_pct_conceded) is float

            b2 = bowling_service.get_bowling_overview(session, "ew2")
            assert b2["legal_balls"] == 5 and b2["runs_conceded"] == 0 and b2["maidens"] == 0

            b3 = bowling_service.get_bowling_overview(session, "ew3")
            assert b3["legal_balls"] == 3 and b3["runs_conceded"] == 0 and b3["maidens"] == 0
    finally:
        engine.dispose()
        from conftest import drop_disposable_database
        drop_disposable_database("cricketiq_bowling_edge_test")
