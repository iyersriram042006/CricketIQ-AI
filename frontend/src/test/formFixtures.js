// Twelve historical innings exist; the form endpoint returns the latest ten.
// The oldest displayed rolling windows still depend on innings outside that response.
const battingRuns = [20, 30, 10, 40, 0, 15, 35, 20, 25, 30, 50, 75];
const bowlingWickets = [0, 1, 2, 0, 1, 0, 1, 2, 0, 1, 1, 0];
const rounded = (value) => Math.round(value * 100) / 100;
const sum = (values) => values.reduce((total, value) => total + value, 0);
const battingWindow = (index, size) => {
  if (index + 1 < size) return null;
  const runs = sum(battingRuns.slice(index + 1 - size, index + 1));
  const balls = size * 40 + (index === 11 ? 2 : 0);
  const dismissals = size - (index === 11 ? 1 : 0);
  return { sample_size: size, runs, mean_runs_per_innings: rounded(runs / size), average: rounded(runs / dismissals), strike_rate: rounded(100 * runs / balls) };
};
const bowlingWindow = (index, size) => {
  if (index + 1 < size) return null;
  const wickets = sum(bowlingWickets.slice(index + 1 - size, index + 1));
  const legalBalls = size * 12 - (index === 11 ? 12 : 0);
  const conceded = size * 10 - (index === 11 ? 9 : 0);
  return { sample_size: size, wickets, mean_wickets_per_innings: rounded(wickets / size), economy: legalBalls ? rounded(6 * conceded / legalBalls) : null, average: wickets ? rounded(conceded / wickets) : null, strike_rate: wickets ? rounded(legalBalls / wickets) : null };
};
export const BATTING_FORM_FIXTURE = battingRuns.map((runs, index) => ({
  match_id: 1001 + index, match_date: `2025-05-${String(index + 1).padStart(2, "0")}`, season: "2025",
  opponent: index === 11 ? "Mumbai Indians" : "Chennai Super Kings", venue: index === 11 ? "Wankhede Stadium" : null,
  runs, balls_faced: index === 11 ? 42 : 40, fours: index === 11 ? 6 : Math.floor(runs / 15), sixes: index === 11 ? 2 : 0,
  strike_rate: rounded(100 * runs / (index === 11 ? 42 : 40)), not_out: index === 11, dismissal_type: index === 11 ? null : "caught",
  cumulative_runs: sum(battingRuns.slice(0, index + 1)), rolling_5: battingWindow(index, 5), rolling_10: battingWindow(index, 10),
})).slice(-10).reverse();
export const BOWLING_FORM_FIXTURE = bowlingWickets.map((wickets, index) => ({
  match_id: 2001 + index, match_date: `2025-05-${String(index + 1).padStart(2, "0")}`, season: "2025",
  opponent: index === 11 ? "Mumbai Indians" : "Chennai Super Kings", venue: index === 11 ? "Wankhede Stadium" : null,
  wickets, legal_balls: index === 11 ? 0 : 12, overs: index === 11 ? "0.0" : "2.0", runs_conceded: index === 11 ? 1 : 10,
  economy: index === 11 ? null : 5, average: wickets ? rounded(10 / wickets) : null,
  strike_rate: wickets ? rounded(12 / wickets) : null, dot_ball_percentage: index === 11 ? null : 25,
  rolling_5: bowlingWindow(index, 5), rolling_10: bowlingWindow(index, 10),
})).slice(-10).reverse();
export const BATTING_CONSISTENCY_FIXTURE = {
  player_id: "ba607b88", player_name: "V Kohli", cohort: "career", sample_size: 12,
  mean_runs_per_innings: 29.17, median_runs: 27.5, stddev_runs_pop: 18.91,
  q1_runs: 18.75, q3_runs: 36.25, iqr_runs: 17.5, min_runs: 0, max_runs: 75,
  ducks: 1, duck_percentage: 8.33, thirty_plus: 6, thirty_plus_percentage: 50,
  fifty_plus: 2, fifty_plus_percentage: 16.67, hundred_plus: 0, hundred_plus_percentage: 0,
  not_outs: 1, average: 31.82, strike_rate: 72.61,
};
export const BOWLING_CONSISTENCY_FIXTURE = {
  player_id: "ba607b88", player_name: "V Kohli", cohort: "career", sample_size: 12,
  mean_wickets_per_innings: 0.75, median_wickets: 1, stddev_wickets_pop: 0.72,
  q1_wickets: 0, q3_wickets: 1, iqr_wickets: 1,
  wicketless_innings: 5, wicketless_percentage: 41.67, one_plus_wickets: 7, one_plus_wickets_percentage: 58.33,
  two_plus_wickets: 2, two_plus_wickets_percentage: 16.67, four_wicket_hauls: 0, five_wicket_hauls: 0,
  aggregate_economy: 5.05, median_economy: 5, stddev_economy_pop: 0, economy_sample_size: 11,
};
export function formDetailFixture(url) {
  const path = url.split("?")[0];
  if (path.endsWith("/batting/form")) return { data: BATTING_FORM_FIXTURE };
  if (path.endsWith("/bowling/form")) return { data: BOWLING_FORM_FIXTURE };
  if (path.endsWith("/batting/consistency")) return { data: BATTING_CONSISTENCY_FIXTURE };
  if (path.endsWith("/bowling/consistency")) return { data: BOWLING_CONSISTENCY_FIXTURE };
  return null;
}
