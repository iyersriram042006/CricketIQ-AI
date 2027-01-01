import { FIELDING_OVERVIEW_FIXTURE } from "./battingFixtures";
export const FIELDING_ANALYTICS_OVERVIEW_FIXTURE = { ...FIELDING_OVERVIEW_FIXTURE, matches_with_involvements: 2, catches_primary: 2, catches_substitute: 1, catches_cnb: 1, catches_total: 4, stumpings_primary: 1, stumpings_substitute: 0, stumpings_total: 1, run_outs_solo_primary: 1, run_outs_solo_substitute: 0, run_outs_assisted_primary: 1, run_outs_assisted_substitute: 1, run_outs_total_primary: 2, run_outs_total_substitute: 1, run_outs_total: 3, involvements_primary: 6, involvements_substitute: 2, involvements_total: 8 };
const { player_id, player_name } = FIELDING_ANALYTICS_OVERVIEW_FIXTURE;
const metrics = { ...FIELDING_ANALYTICS_OVERVIEW_FIXTURE };
for (const key of ["player_id", "player_name", "matches", "matches_with_involvements"]) delete metrics[key];
export const FIELDING_SEASONS_FIXTURE = [
  { ...metrics, season: "2025", catches_primary: 1, catches_substitute: 0, catches_cnb: 1, catches_total: 2, stumpings_primary: 1, stumpings_total: 1, run_outs_solo_primary: 1, run_outs_assisted_primary: 0, run_outs_assisted_substitute: 0, run_outs_total_primary: 1, run_outs_total_substitute: 0, run_outs_total: 1, involvements_primary: 4, involvements_substitute: 0, involvements_total: 4 },
  { ...metrics, season: "2024", catches_primary: 1, catches_substitute: 1, catches_cnb: 0, catches_total: 2, stumpings_primary: 0, stumpings_total: 0, run_outs_solo_primary: 0, run_outs_assisted_primary: 1, run_outs_assisted_substitute: 1, run_outs_total_primary: 1, run_outs_total_substitute: 1, run_outs_total: 2, involvements_primary: 2, involvements_substitute: 2, involvements_total: 4 },
];
export const FIELDING_OPPONENTS_FIXTURE = [{ ...metrics, opponent: "Mumbai Indians" }];
export const FIELDING_VENUES_FIXTURE = [{ ...metrics, venue: "Wankhede Stadium" }];
export const FIELDING_DISMISSALS_FIXTURE = { player_id, player_name, involvements_total: 8, breakdown: [{ category: "caught", count: 3, primary_count: 2, substitute_count: 1, percentage_of_involvements: 37.5 }, { category: "caught and bowled", count: 1, primary_count: 1, substitute_count: 0, percentage_of_involvements: 12.5 }, { category: "stumped", count: 1, primary_count: 1, substitute_count: 0, percentage_of_involvements: 12.5 }, { category: "run out (solo)", count: 1, primary_count: 1, substitute_count: 0, percentage_of_involvements: 12.5 }, { category: "run out (assisted)", count: 2, primary_count: 1, substitute_count: 1, percentage_of_involvements: 25 }] };
export const FIELDING_MATCHES_FIXTURE = [{ ...FIELDING_SEASONS_FIXTURE[0], match_id: 1001, match_date: "2025-05-01", fielding_team: "Royal Challengers Bengaluru", opponent: "Mumbai Indians", venue: "Wankhede Stadium", innings_number: 1, is_shortened_innings: false }, { ...FIELDING_SEASONS_FIXTURE[1], match_id: 1000, match_date: "2024-05-01", fielding_team: "Royal Challengers Bengaluru", opponent: "Mumbai Indians", venue: null, innings_number: 2, is_shortened_innings: true }];
export function fieldingDetailFixture(url) {
  const path = url.split("?")[0];
  if (path.endsWith("/fielding/seasons")) return { data: FIELDING_SEASONS_FIXTURE };
  if (path.endsWith("/fielding/opponents")) return { data: FIELDING_OPPONENTS_FIXTURE };
  if (path.endsWith("/fielding/venues")) return { data: FIELDING_VENUES_FIXTURE };
  if (path.endsWith("/fielding/dismissal-types")) return { data: FIELDING_DISMISSALS_FIXTURE };
  if (path.endsWith("/fielding/matches")) return { data: FIELDING_MATCHES_FIXTURE, headers: { "x-total-count": "2" } };
  return null;
}
