import { BOWLING_OVERVIEW_FIXTURE } from "./battingFixtures";

export const BOWLING_ANALYTICS_OVERVIEW_FIXTURE = { ...BOWLING_OVERVIEW_FIXTURE,
  total_deliveries: 19, wickets: 3, average: 7.33, strike_rate: 5.33,
  strict_dot_balls: 3, strict_dot_ball_percentage: 18.75, boundary_ball_pct_conceded: 11.76,
  wides_balls: 2, wides_runs: 3, noballs_balls: 1, noballs_runs: 1,
  best_wickets: 2, best_bowling: "2/14", best_match_id: 1001,
};
const metrics = { ...BOWLING_ANALYTICS_OVERVIEW_FIXTURE };
for (const key of ["player_id", "player_name", "matches", "best_wickets", "best_runs_conceded", "best_legal_balls", "best_overs", "best_bowling", "best_match_id"]) delete metrics[key];
export const BOWLING_SEASONS_FIXTURE = [
  { ...metrics, season: "2025", innings: 1, matches_bowled: 1, legal_balls: 10, total_deliveries: 11, overs: "1.4", runs_conceded: 14, wickets: 2, average: 7, economy: 8.4, strike_rate: 5, dot_balls: 3, strict_dot_balls: 2, dot_ball_percentage: 30, strict_dot_ball_percentage: 20, fours_conceded: 1, boundary_ball_pct_conceded: 10, wides_balls: 1, wides_runs: 1, noballs_balls: 0, noballs_runs: 0 },
  { ...metrics, season: "2024", innings: 1, matches_bowled: 1, legal_balls: 6, total_deliveries: 8, overs: "1.0", runs_conceded: 8, wickets: 1, average: 8, economy: 8, strike_rate: 6, dot_balls: 1, strict_dot_balls: 1, dot_ball_percentage: 16.67, strict_dot_ball_percentage: 16.67, fours_conceded: 1, boundary_ball_pct_conceded: 14.29, wides_balls: 1, wides_runs: 2, noballs_balls: 1, noballs_runs: 1 },
];
export const BOWLING_OPPONENTS_FIXTURE = [{ ...metrics, opponent: "Mumbai Indians" }];
export const BOWLING_VENUES_FIXTURE = [{ ...metrics, venue: "Wankhede Stadium" }];
export const BOWLING_INNINGS_TYPES_FIXTURE = [{ ...BOWLING_SEASONS_FIXTURE[0], innings_type: "bowling_first", innings_number: 1 }, { ...BOWLING_SEASONS_FIXTURE[1], innings_type: "defending", innings_number: 2 }];
export const BOWLING_WICKET_TYPES_FIXTURE = { player_id: "ba607b88", player_name: "V Kohli", innings: 2, wickets: 3, breakdown: [{ wicket_type: "bowled", count: 2, percentage_of_wickets: 66.67 }, { wicket_type: "caught and bowled", count: 1, percentage_of_wickets: 33.33 }] };
export const BOWLING_DISCIPLINE_FIXTURE = { player_id: "ba607b88", player_name: "V Kohli", innings: 2, legal_balls: 16, total_deliveries: 19, illegal_deliveries: 3, wides_balls: 2, wides_runs: 3, noballs_balls: 1, noballs_runs: 1, legal_delivery_percentage: 84.21, wide_delivery_percentage: 10.53, noball_delivery_percentage: 5.26, fours_conceded: 2, sixes_conceded: 0, boundary_ball_pct_conceded: 11.76, dot_balls: 4, strict_dot_balls: 3, dot_ball_percentage: 25, strict_dot_ball_percentage: 18.75 };
export const BOWLING_BEST_FIXTURE = [{ match_id: 1001, match_date: "2025-05-01", season: "2025", bowling_team: "Royal Challengers Bengaluru", opponent: "Mumbai Indians", venue: "Wankhede Stadium", wickets: 2, runs_conceded: 14, legal_balls: 10, overs: "1.4", maidens: 0, economy: 8.4, strike_rate: 5, is_shortened_innings: false }, { match_id: 1000, match_date: "2024-05-01", season: "2024", bowling_team: "Royal Challengers Bengaluru", opponent: "Mumbai Indians", venue: null, wickets: 1, runs_conceded: 8, legal_balls: 6, overs: "1.0", maidens: 0, economy: 8, strike_rate: 6, is_shortened_innings: true }];
export const BOWLING_INNINGS_FIXTURE = BOWLING_BEST_FIXTURE.map((r, i) => ({ ...BOWLING_SEASONS_FIXTURE[i], ...r, innings_number: i + 1, innings_type: i === 0 ? "bowling_first" : "defending" }));
export function bowlingDetailFixture(url) {
  const path = url.split("?")[0];
  if (path.endsWith("/bowling/seasons")) return { data: BOWLING_SEASONS_FIXTURE };
  if (path.endsWith("/bowling/opponents")) return { data: BOWLING_OPPONENTS_FIXTURE };
  if (path.endsWith("/bowling/venues")) return { data: BOWLING_VENUES_FIXTURE };
  if (path.endsWith("/bowling/innings-type")) return { data: BOWLING_INNINGS_TYPES_FIXTURE };
  if (path.endsWith("/bowling/wicket-types")) return { data: BOWLING_WICKET_TYPES_FIXTURE };
  if (path.endsWith("/bowling/discipline")) return { data: BOWLING_DISCIPLINE_FIXTURE };
  if (path.endsWith("/bowling/best-performances")) return { data: BOWLING_BEST_FIXTURE };
  if (path.endsWith("/bowling/innings")) return { data: BOWLING_INNINGS_FIXTURE, headers: { "x-total-count": "2" } };
  return null;
}
