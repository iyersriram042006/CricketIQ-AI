export const BATTING_MATCHUPS_FIXTURE = [
  { opponent_id: "opp-1", opponent_name: "Same Name", matches: 2, total_deliveries: 20, legal_balls: 18, balls_faced: 18, runs: 30, runs_conceded: 30, dismissals: 1, fours: 2, sixes: 1, batting_dot_balls: 5, bowler_dot_balls: 5, strict_dot_balls: 4, batting_strike_rate: 166.67, batting_average: 30, bowling_average: 30, bowling_economy: 10, bowling_strike_rate: 18, batting_dot_ball_percentage: 27.78, bowler_dot_ball_percentage: 27.78, strict_dot_ball_percentage: 22.22, boundary_percentage: 16.67, boundary_run_percentage: 46.67, sample_size_tier: "small" },
  { opponent_id: "opp-2", opponent_name: "Same Name", matches: 1, total_deliveries: 1, legal_balls: 0, balls_faced: 0, runs: 0, runs_conceded: 1, dismissals: 0, fours: 0, sixes: 0, batting_dot_balls: 0, bowler_dot_balls: 0, strict_dot_balls: 0, batting_strike_rate: null, batting_average: null, bowling_average: null, bowling_economy: null, bowling_strike_rate: null, batting_dot_ball_percentage: null, bowler_dot_ball_percentage: null, strict_dot_ball_percentage: null, boundary_percentage: null, boundary_run_percentage: null, sample_size_tier: "very_small" },
];
export const BOWLING_MATCHUPS_FIXTURE = [{ ...BATTING_MATCHUPS_FIXTURE[0], opponent_id: "batter-1", opponent_name: "Opponent Batter", legal_balls: 30, total_deliveries: 32, balls_faced: 30, runs_conceded: 25, runs: 25, dismissals: 2, bowling_average: 12.5, bowling_economy: 5, bowling_strike_rate: 15, sample_size_tier: "moderate" }];
const metadata = { player_id: "ba607b88", player_name: "V Kohli", cohort: "full_20", excluded_shortened_innings: 54, excluded_abandoned_innings: 8, excluded_super_over_innings: 34, pp_expanded_trailing_zero_innings: 2 };
const battingPhase = { matches: 2, innings: 2, runs: 25, balls_faced: 20, dismissals: 0, average: null, strike_rate: 125, fours: 2, sixes: 1, dot_balls: 5, dot_ball_percentage: 25, boundary_percentage: 15, boundary_run_percentage: 56, sample_size: 20 };
const bowlingPhase = { matches: 2, innings: 2, legal_balls: 12, total_deliveries: 13, overs: "2.0", runs_conceded: 10, wickets: 0, average: null, economy: 5, strike_rate: null, dot_balls: 4, strict_dot_balls: 3, dot_ball_percentage: 33.33, strict_dot_ball_percentage: 25, fours_conceded: 1, sixes_conceded: 0, boundary_ball_pct_conceded: 8.33, wides_balls: 1, wides_runs: 1, noballs_balls: 0, noballs_runs: 0 };
export const BATTING_PHASES_FIXTURE = { ...metadata, phases: ["powerplay", "middle", "death"].map((phase) => ({ ...battingPhase, phase })) };
export const BOWLING_PHASES_FIXTURE = { ...metadata, phases: ["powerplay", "middle", "death"].map((phase) => ({ ...bowlingPhase, phase })) };
export function advancedFixture(url) {
  const path = url.split("?")[0];
  if (path.endsWith("/batting/matchups")) return { data: BATTING_MATCHUPS_FIXTURE, headers: { "x-total-count": "2" } };
  if (path.endsWith("/bowling/matchups")) return { data: BOWLING_MATCHUPS_FIXTURE, headers: { "x-total-count": "1" } };
  if (path.endsWith("/batting/phases")) return { data: BATTING_PHASES_FIXTURE };
  if (path.endsWith("/bowling/phases")) return { data: BOWLING_PHASES_FIXTURE };
  return null;
}
