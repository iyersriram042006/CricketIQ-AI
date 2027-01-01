const count = (value) => Number.isInteger(value) && value >= 0;
const ratio = (value) => value === null || (typeof value === "number" && Number.isFinite(value));
const text = (value) => typeof value === "string" && value.trim().length > 0;
const nullableText = (value) => value === null || typeof value === "string";
const overs = (value) => typeof value === "string" && /^\d+\.[0-5]$/.test(value);
const date = (value) => value === null || (typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value));
export const BOWLING_INNINGS_TYPES = ["bowling_first", "defending"];
export const WICKET_TYPES = ["bowled", "caught", "caught and bowled", "lbw", "stumped", "hit wicket"];
export const seasonOrder = (a, b) => a.season.localeCompare(b.season);

export const validBowlingMetrics = (row) => row &&
  ["innings", "matches_bowled", "legal_balls", "total_deliveries", "runs_conceded", "wickets", "maidens", "dot_balls", "strict_dot_balls", "fours_conceded", "sixes_conceded", "wides_balls", "wides_runs", "noballs_balls", "noballs_runs", "four_wicket_hauls", "five_wicket_hauls"].every((key) => count(row[key])) &&
  ["average", "economy", "strike_rate", "dot_ball_percentage", "strict_dot_ball_percentage", "boundary_ball_pct_conceded"].every((key) => ratio(row[key])) && overs(row.overs);
export const validSeasons = (rows) => rows.every((row) => validBowlingMetrics(row) && text(row.season));
export const validOpponents = (rows) => rows.every((row) => validBowlingMetrics(row) && text(row.opponent));
export const validVenues = (rows) => rows.every((row) => validBowlingMetrics(row) && nullableText(row.venue));
export const validInningsTypes = (rows) => rows.every((row) => validBowlingMetrics(row) &&
  ((row.innings_type === "bowling_first" && row.innings_number === 1) || (row.innings_type === "defending" && row.innings_number === 2)));
export const validWicketTypes = (data, id) => data.player_id === id && text(data.player_name) && count(data.innings) && count(data.wickets) &&
  Array.isArray(data.breakdown) && data.breakdown.every((row) => WICKET_TYPES.includes(row.wicket_type) && count(row.count) && ratio(row.percentage_of_wickets));
export const validDiscipline = (data, id) => data.player_id === id && text(data.player_name) &&
  ["innings", "legal_balls", "total_deliveries", "illegal_deliveries", "wides_balls", "wides_runs", "noballs_balls", "noballs_runs", "fours_conceded", "sixes_conceded", "dot_balls", "strict_dot_balls"].every((key) => count(data[key])) &&
  ["legal_delivery_percentage", "wide_delivery_percentage", "noball_delivery_percentage", "boundary_ball_pct_conceded", "dot_ball_percentage", "strict_dot_ball_percentage"].every((key) => ratio(data[key]));
export const validBestPerformances = (rows) => rows.every((row) => count(row.match_id) && date(row.match_date) && text(row.season) && text(row.bowling_team) && text(row.opponent) && nullableText(row.venue) &&
  ["wickets", "runs_conceded", "legal_balls", "maidens"].every((key) => count(row[key])) && overs(row.overs) && ratio(row.economy) && ratio(row.strike_rate) && typeof row.is_shortened_innings === "boolean");
export const validInningsRows = (rows) => rows.every((row) => count(row.match_id) && date(row.match_date) && text(row.season) && text(row.bowling_team) && text(row.opponent) && nullableText(row.venue) &&
  [1, 2].includes(row.innings_number) && BOWLING_INNINGS_TYPES.includes(row.innings_type) &&
  ["legal_balls", "total_deliveries", "runs_conceded", "wickets", "maidens", "dot_balls", "strict_dot_balls", "fours_conceded", "sixes_conceded", "wides_balls", "wides_runs", "noballs_balls", "noballs_runs"].every((key) => count(row[key])) && overs(row.overs) &&
  ["dot_ball_percentage", "strict_dot_ball_percentage", "boundary_ball_pct_conceded", "average", "economy", "strike_rate"].every((key) => ratio(row[key])) && typeof row.is_shortened_innings === "boolean");
