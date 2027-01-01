const count = (value) => Number.isInteger(value) && value >= 0;
const ratio = (value) => value === null || (typeof value === "number" && Number.isFinite(value));
const text = (value) => typeof value === "string" && value.trim().length > 0;
const nullableText = (value) => value === null || typeof value === "string";

export const validMetrics = (row) =>
  ["innings", "not_outs", "dismissals", "runs", "balls_faced", "hundreds", "fifties", "thirties", "ducks", "fours", "sixes", "dot_balls"].every((key) => count(row[key])) &&
  ["average", "strike_rate", "dot_ball_percentage", "boundary_percentage", "boundary_run_percentage", "balls_per_boundary"].every((key) => ratio(row[key])) &&
  (row.highest_score === null || count(row.highest_score)) &&
  (row.highest_score_not_out === null || typeof row.highest_score_not_out === "boolean");

export const validSeasons = (rows) => rows.every((row) => validMetrics(row) && nullableText(row.season));
export const validPositions = (rows) => rows.every((row) => validMetrics(row) &&
  (row.batting_position === null || count(row.batting_position)) &&
  ["exact", "ambiguous"].includes(row.attribution_status) &&
  (row.attribution_status !== "ambiguous" || row.batting_position === null) &&
  Array.isArray(row.attribution_bases) && row.attribution_bases.every(text));
export const validInningsTypes = (rows) => rows.every((row) => validMetrics(row) &&
  ((row.innings_type === "batting_first" && row.innings_number === 1) ||
   (row.innings_type === "chasing" && row.innings_number === 2)));
export const validOpponents = (rows) => rows.every((row) => validMetrics(row) && text(row.opponent));
export const validVenues = (rows) => rows.every((row) => validMetrics(row) && nullableText(row.venue));
export const validDismissals = (data, playerId) => data.player_id === playerId &&
  text(data.player_name) && ["innings", "not_outs", "dismissals"].every((key) => count(data[key])) &&
  ratio(data.dismissals_percentage_of_innings) && ratio(data.not_outs_percentage_of_innings) &&
  Array.isArray(data.breakdown) && data.breakdown.every((row) =>
    text(row.dismissal_type) && count(row.count) &&
    ratio(row.percentage_of_dismissals) && ratio(row.percentage_of_innings));

export const validInningsRows = (rows) => rows.every((row) =>
  count(row.match_id) && nullableText(row.match_date) && nullableText(row.season) &&
  text(row.batting_team) && text(row.opponent) && nullableText(row.venue) &&
  [1, 2].includes(row.innings_number) &&
  ["batting_first", "chasing"].includes(row.innings_type) &&
  count(row.batting_position) && text(row.batting_position_basis) &&
  typeof row.is_position_ambiguous === "boolean" &&
  ["runs", "balls_faced", "fours", "sixes"].every((key) => count(row[key])) &&
  ratio(row.strike_rate) && typeof row.not_out === "boolean" &&
  nullableText(row.dismissal_type) && typeof row.is_shortened_innings === "boolean");

export const DISMISSAL_TYPES = [
  "caught", "bowled", "lbw", "run out", "stumped", "hit wicket", "retired out",
  "obstructing the field", "caught and bowled", "hit the ball twice", "timed out",
];
export const INNINGS_TYPES = ["batting_first", "chasing"];
export const formatScore = (runs, notOut) => runs === null || runs === undefined
  ? "–" : `${runs.toLocaleString("en-US")}${notOut === true ? "*" : ""}`;
export const seasonOrder = (a, b) => (a.season ?? "9999").localeCompare(b.season ?? "9999");
