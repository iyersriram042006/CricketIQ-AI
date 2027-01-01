const count = (value) => Number.isInteger(value) && value >= 0;
const ratio = (value) => value === null || (typeof value === "number" && Number.isFinite(value));
const sameIdentity = (id, value) => value.player_id === id && typeof value.player_name === "string";

export const validBatting = (id) => (value) => sameIdentity(id, value)
  && ["matches", "innings", "not_outs", "runs", "balls_faced", "fours", "sixes", "hundreds", "fifties", "thirties", "ducks", "dot_balls", "singles", "doubles", "triples"].every((key) => count(value[key]))
  && ratio(value.average) && ratio(value.strike_rate) && ratio(value.boundary_percentage) && ratio(value.balls_per_boundary)
  && (value.highest_score === null || count(value.highest_score))
  && (value.highest_score_not_out === null || typeof value.highest_score_not_out === "boolean");
export const validBowling = (id) => (value) => sameIdentity(id, value)
  && ["matches_bowled", "wickets"].every((key) => count(value[key]))
  && typeof value.overs === "string" && ratio(value.economy)
  && (value.best_bowling === null || typeof value.best_bowling === "string");
export const validFielding = (id) => (value) => sameIdentity(id, value)
  && ["involvements_total", "catches_total", "stumpings_total", "run_outs_total"].every((key) => count(value[key]));
