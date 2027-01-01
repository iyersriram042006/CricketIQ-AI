import { PLAYER_CAREER_FIXTURE } from "./fixtures";

export const BATTING_OVERVIEW_FIXTURE = {
  ...PLAYER_CAREER_FIXTURE, dismissals: 230, highest_score_not_out: true,
  dot_ball_percentage: 32.6, boundary_run_percentage: 56.5,
};
export const BOWLING_OVERVIEW_FIXTURE = {
  player_id: "ba607b88", player_name: "V Kohli", matches: 282,
  innings: 2, matches_bowled: 2, legal_balls: 16, total_deliveries: 16,
  overs: "2.4", runs_conceded: 22, wickets: 0, average: null,
  economy: 8.25, strike_rate: null, maidens: 0, dot_balls: 4,
  strict_dot_balls: 4, dot_ball_percentage: 25, strict_dot_ball_percentage: 25,
  fours_conceded: 2, sixes_conceded: 0, boundary_ball_pct_conceded: 12.5,
  wides_balls: 0, wides_runs: 0, noballs_balls: 0, noballs_runs: 0,
  four_wicket_hauls: 0, five_wicket_hauls: 0, best_wickets: 0,
  best_runs_conceded: 14, best_legal_balls: 10, best_overs: "1.4",
  best_bowling: "0/14", best_match_id: 1,
};
export const FIELDING_OVERVIEW_FIXTURE = {
  player_id: "ba607b88", player_name: "V Kohli", matches: 282,
  matches_with_involvements: 10,
  catches_primary: 10, catches_substitute: 0, catches_cnb: 0, catches_total: 10,
  stumpings_primary: 0, stumpings_substitute: 0, stumpings_total: 0,
  run_outs_solo_primary: 2, run_outs_solo_substitute: 0,
  run_outs_assisted_primary: 0, run_outs_assisted_substitute: 0,
  run_outs_total_primary: 2, run_outs_total_substitute: 0, run_outs_total: 2,
  involvements_primary: 12, involvements_substitute: 0, involvements_total: 12,
};
const metrics = {
  innings: 2, not_outs: 1, dismissals: 1, runs: 125, balls_faced: 100,
  highest_score: 75, highest_score_not_out: true, average: 125,
  strike_rate: 125, hundreds: 0, fifties: 1, thirties: 0, ducks: 0,
  fours: 10, sixes: 3, dot_balls: 30, dot_ball_percentage: 30,
  boundary_percentage: 13, boundary_run_percentage: 46.4, balls_per_boundary: 7.69,
};
export const BATTING_SEASONS_FIXTURE = [
  { ...metrics, season: "2025", runs: 50, highest_score: 50, highest_score_not_out: false, strike_rate: 100 },
  { ...metrics, season: "2024", runs: 75 },
];
export const BATTING_POSITIONS_FIXTURE = [
  { ...metrics, batting_position: 3, attribution_status: "exact", attribution_bases: ["first_seen_batter"] },
  { ...metrics, batting_position: null, attribution_status: "ambiguous", attribution_bases: ["ambiguous_simultaneous"] },
];
export const BATTING_DISMISSALS_FIXTURE = {
  player_id: "ba607b88", player_name: "V Kohli", innings: 2, not_outs: 1,
  dismissals: 1, dismissals_percentage_of_innings: 50,
  not_outs_percentage_of_innings: 50,
  breakdown: [{ dismissal_type: "caught", count: 1, percentage_of_dismissals: 100, percentage_of_innings: 50 }],
};
export const BATTING_INNINGS_TYPES_FIXTURE = [
  { ...metrics, innings_type: "batting_first", innings_number: 1 },
  { ...metrics, innings_type: "chasing", innings_number: 2 },
];
export const BATTING_OPPONENTS_FIXTURE = [
  { ...metrics, opponent: "Mumbai Indians" },
];
export const BATTING_VENUES_FIXTURE = [
  { ...metrics, venue: "Wankhede Stadium" },
];
export const BATTING_INNINGS_FIXTURE = [
  {
    match_id: 1001, match_date: "2025-05-01", season: "2025", batting_team: "Royal Challengers Bengaluru",
    opponent: "Mumbai Indians", venue: "Wankhede Stadium", innings_number: 2,
    innings_type: "chasing", batting_position: 3, batting_position_basis: "first_seen_batter",
    is_position_ambiguous: false, runs: 75, balls_faced: 55, fours: 7, sixes: 2,
    strike_rate: 136.36, not_out: true, dismissal_type: null, is_shortened_innings: false,
  },
  {
    match_id: 1000, match_date: "2024-05-01", season: "2024", batting_team: "Royal Challengers Bengaluru",
    opponent: "Mumbai Indians", venue: "Wankhede Stadium", innings_number: 1,
    innings_type: "batting_first", batting_position: 2, batting_position_basis: "ambiguous_simultaneous",
    is_position_ambiguous: true, runs: 50, balls_faced: 45, fours: 3, sixes: 1,
    strike_rate: 111.11, not_out: false, dismissal_type: "caught", is_shortened_innings: true,
  },
];
export function battingDetailFixture(url) {
  const path = url.split("?")[0];
  if (path.endsWith("/batting/seasons")) return { data: BATTING_SEASONS_FIXTURE };
  if (path.endsWith("/batting/positions")) return { data: BATTING_POSITIONS_FIXTURE };
  if (path.endsWith("/batting/dismissals")) return { data: BATTING_DISMISSALS_FIXTURE };
  if (path.endsWith("/batting/innings-type")) return { data: BATTING_INNINGS_TYPES_FIXTURE };
  if (path.endsWith("/batting/opponents")) return { data: BATTING_OPPONENTS_FIXTURE };
  if (path.endsWith("/batting/venues")) return { data: BATTING_VENUES_FIXTURE };
  if (path.endsWith("/batting/innings")) return { data: BATTING_INNINGS_FIXTURE, headers: { "x-total-count": "2" } };
  return null;
}
