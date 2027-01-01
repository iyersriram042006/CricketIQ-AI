import { validBowlingMetrics } from "./bowlingContracts";
import { validFieldingMetrics } from "./fieldingContracts";

const count = (value) => Number.isInteger(value) && value >= 0;
const ratio = (value) => value === null || (typeof value === "number" && Number.isFinite(value));
const sameIdentity = (id, value) => value.player_id === id && typeof value.player_name === "string";

export const validBatting = (id) => (value) => sameIdentity(id, value)
  && ["matches", "innings", "not_outs", "runs", "balls_faced", "fours", "sixes", "hundreds", "fifties", "thirties", "ducks", "dot_balls", "singles", "doubles", "triples"].every((key) => count(value[key]))
  && ratio(value.average) && ratio(value.strike_rate) && ratio(value.boundary_percentage) && ratio(value.balls_per_boundary)
  && (value.highest_score === null || count(value.highest_score))
  && (value.highest_score_not_out === null || typeof value.highest_score_not_out === "boolean");
export const validBowling = (id) => (value) => sameIdentity(id, value)
  && count(value.matches) && validBowlingMetrics(value)
  && ["best_wickets", "best_runs_conceded", "best_legal_balls", "best_match_id"].every((key) => value[key] === null || count(value[key]))
  && (value.best_overs === null || (typeof value.best_overs === "string" && /^\d+\.[0-5]$/.test(value.best_overs)))
  && (value.best_bowling === null || (typeof value.best_bowling === "string" && /^\d+\/\d+$/.test(value.best_bowling)));
export const validFielding = (id) => (value) => sameIdentity(id, value)
  && count(value.matches) && count(value.matches_with_involvements) && validFieldingMetrics(value);
