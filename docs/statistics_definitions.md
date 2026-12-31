# Statistics definitions

Source: Cricsheet JSON (parsed losslessly with `parse_float=str`). Applies to `player_match_stats`, `player_career_stats`, `player_stats`, `player_bowling_match_stats`, `player_bowling_career_stats`, `player_fielding_career_stats`, `match_innings`, `wicket_fielders`, and the API.

## Execution order (migrations, backfill, and rebuild)

1. `backend/migrations/001_analytics_repair.sql` through `005_indexes.sql` (historical; never rerun `001` after `002`)
2. `backend/migrations/006_phase3_schema_expand.sql` (transitional nullable expansion; no `DEFAULT 0` on new extras)
3. `backend/scripts/Migration/backfill_phase3_from_raw.py` (dry-run default, then `--apply`; verifies positional deliveries, 7-tuple wickets, lossless powerplay tokens, and existing normalized rows)
4. `backend/migrations/007_phase3_validate_and_aggregates.sql` (enforces `NOT NULL` with no default + arithmetic CHECKs + creates empty bowling/fielding aggregate tables)
5. `backend/migrations/008_phase3_indexes.sql` (creates 5 non-redundant Phase 3 indexes; rejects execution before `007`)
6. `backend/scripts/Analytics/stats_pipeline.py` (dry-run default, then `--apply`; transactional rebuild of all batting, bowling, fielding aggregates and `player_stats` MV)

## Global rules and NULL/zero semantics

| Term | Definition |
|---|---|
| Scope | Regular innings (`innings_number <= 2`, verified against raw `super_over` flag). Super Overs are excluded from all player aggregates. No-result matches are included in player statistics. |
| Player identity | Cricsheet registry ID resolved per match via `match_squads` `(match_id, player_name)` for deliveries/wickets, and match-scoped `info.registry.people` stored directly on `wicket_fielders.fielder_id` (required because substitute fielders are absent from `match_squads`). |
| Eligibility | Batting/bowling career tables cover players in `match_squads` (809 in baseline IPL data). `player_fielding_career_stats` covers all players with fielding events including substitute-only fielders (7 in baseline data). Officials-only IDs (148) are excluded from all player aggregate tables; legacy `/players/{id}` lookup remains unchanged. |
| NULL vs zero | Counts default to `0` for qualifying rows. Ratios use `NULLIF(denominator, 0)` and return `NULL` when undefined (never `0`). `highest_score` and `highest_score_not_out` are `NULL` when `innings = 0`. Unknown historical extras remain `NULL` between `006` and backfill. |
| Overs arithmetic | Overs strings (e.g., `19.4`) are strictly display formatting of integer `legal_balls`: `CONCAT(legal_balls / 6, '.', legal_balls % 6)`. All calculations use integer `legal_balls`. |

## Batting definitions

| Term | Definition |
|---|---|
| Matches (player) | Distinct `match_id` where Cricsheet lists the player in `info.players` (starting XI plus match/impact substitutes). Listing count, not verified official IPL appearance count. |
| Innings | Regular innings where the player appears as batter, non-striker, or dismissed player. |
| Runs | Runs off the bat (`batter_runs`), including no-balls and `non_boundary` deliveries. |
| Balls faced | Deliveries faced excluding wides (`wides = 0`). No-balls count. |
| Fours, sixes | `4` or `6` off the bat where `NOT non_boundary`. |
| Batter dot balls | Non-wide deliveries with `batter_runs = 0` (byes and leg-byes included). |
| Dismissal | Any wicket kind except `retired hurt` and `retired not out`. `retired out` counts. |
| Not out | Regular innings without a dismissal. |
| Batting average | `runs / outs`. `NULL` when never dismissed. |
| Strike rate | `100 * runs / balls_faced`. `NULL` with `0` balls faced. |
| Highest score & not-out | `MAX(runs)`. `highest_score_not_out` is `true` if **any** innings matching `highest_score` was not out (tie prefers not-out, e.g., `113*` over `113`). `NULL` when `innings = 0`. |
| Duck | Dismissed for `0`, including without facing (`0` balls). |
| Boundary % (`boundary_percentage`) | **Preserved** boundary-ball percentage: `100 * (fours + sixes) / balls_faced`. (`boundary_run_percentage` is computed additively at API time: `100 * (4 * fours + 6 * sixes) / runs`.) |
| Batting position | Deterministic 1-based ordinal of first appearance within `(match_id, innings_number)` ordered by `(delivery_seq ASC, role_rank ASC, name ASC)` where `role_rank` is `0` = batter, `1` = non-striker, `2` = dismissed-only. |
| Batting position basis | `opening_striker` (`seq=1, batter`), `opening_non_striker` (`seq=1, non_striker`), `first_seen_batter`, `first_seen_non_striker`, `dismissed_only`, or `ambiguous_simultaneous` (multiple brand-new batters first appearing on the same delivery with `seq > 1`). Retired batters returning retain their original entry position (`MIN(delivery_seq)`). |
| Shortened innings flag | `is_shortened_innings = (match_innings.phase_eligibility <> 'full_20')`. |

## Bowling definitions

| Term | Definition |
|---|---|
| Matches bowled | Distinct regular matches in which the player bowled at least one delivery (including a wide or no-ball). |
| Legal balls / total deliveries | `legal_balls`: `wides = 0 AND noballs = 0`. `total_deliveries`: all deliveries bowled incl. wides/no-balls. |
| Runs conceded | `batter_runs + wides + noballs`. Excludes `byes`, `legbyes`, and `penalty`. |
| Bowler-credited wickets | `bowled`, `caught`, `caught and bowled`, `lbw`, `stumped`, `hit wicket`. |
| Bowler dot balls (`dot_balls`) | Legal deliveries (`wides = 0 AND noballs = 0`) with zero bowler-conceded runs (`batter_runs = 0`). Byes, leg-byes, and penalty extras still count as bowler dots. |
| Strict dot balls (`strict_dot_balls`) | Legal deliveries with `total_runs = 0` (zero team runs of any kind). |
| Maidens (CricketIQ convention) | Complete over group `(match_id, innings_number, over_number, bowler_id)` with **strictly 6 legal balls**, zero bowler-conceded runs, a single bowler, and **not** flagged in `miscounted_overs`. Any zero-run miscounted over is reported as a pipeline exception. |
| Wides / no-balls | Tracked separately as delivery counts (`wides_balls`, `noballs_balls`) and extra runs (`wides_runs`, `noballs_runs`). |
| Fours / sixes conceded | True bat boundaries (`NOT non_boundary`), including boundaries hit off no-balls. |
| Boundary ball % conceded | `100 * (fours_conceded + sixes_conceded) / (legal_balls + noballs_balls)` (always bounded in `[0, 100]`, `NULL` if denominator is `0`). |
| Bowling average / economy / SR | Career ratios are computed from summed career numerators and denominators (never averages of match ratios): `runs_conceded / wickets`, `6 * runs_conceded / legal_balls`, `legal_balls / wickets`. `NULL` when denominator is `0`. |
| 4W / 5W+ hauls | **Mutually exclusive**: `four_wicket_hauls` = spells with **exact** `4` wickets; `five_wicket_hauls` = spells with **`5` or more** wickets. |
| Best bowling figures | Ordered by `wickets DESC, runs_conceded ASC, legal_balls ASC, match_date DESC NULLS LAST, match_id DESC`. |

## Fielding involvements & substitute attribution

| Term | Definition |
|---|---|
| Catches | Split into `catches_primary` (non-substitute `caught`), `catches_substitute` (substitute `caught`), and `catches_cnb` (`caught and bowled`, attributed once to the bowler — never doubled). `catches_total = catches_primary + catches_cnb + catches_substitute`. |
| Stumpings | Split into `stumpings_primary` and `stumpings_substitute`; `stumpings_total` is their sum. |
| Run-out involvements | For each regular `run out`, let `n` = count of rows in `wicket_fielders`. If `n = 1`, attributed as **solo**; if `n >= 2`, each listed fielder receives an **assisted** involvement. Split by `is_substitute`. **Never** infer direct hits from `n = 1`. Assisted counts represent involvements, not unique dismissals. |
| Unattributed run-outs | Run-outs with `0` listed fielders (`182` total in baseline data) are preserved without placeholder player rows. |
| Combined involvements | `involvements_total = catches_total + stumpings_total + run_outs_total`. Substitute events are included in combined totals alongside explicit `primary` and `substitute` breakdowns. |

## Powerplays & shortened-innings policy

- Raw JSON powerplay tokens are parsed losslessly (`parse_float=str`) and retained verbatim as `text` (`pp_from_raw_token`, `pp_to_raw_token`). In `1529271` inn 1 and `829737` inn 2, the raw JSON source text literally contains `"to": 5.1` (not `"5.10"`); multi-signal validation resolves both to `pp_to_over_num = 5, pp_to_ball_seq = 10` and marks `pp_to_resolution = 'expanded_trailing_zero'`.
- `target.overs` is stored both verbatim (`target_overs_raw`) and as unambiguous integer `target_legal_balls` (e.g., `'9.2'` → `56`).
- `phase_eligibility` classifies regular innings structurally (no hardcoded counts): `full_20` (standard 20-over innings, including natural all-outs, early successful chases like `336021` inn 2, miscounted full-20 innings like `335987`/`501202`, and completed 20-over first innings in no-result matches), `shortened` (reduced scheduled/target overs, D/L truncation, or powerplay ending partway through over 5 without innings completion), and `abandoned_no_result` (incomplete no-result innings). Standard phase analytics default to `full_20` and never silently prorate shortened middle/death overs.

## Limits of the source data

- A batter who came in but saw no delivery and was not dismissed leaves no trace, so that innings is not counted.
- `absent_hurt` players did not bat: no innings and no dismissal.
- Innings-level `penalty_runs` are not loaded (none in the current data).
- A match abandoned without play is absent from the data, so appearances can differ from official records.
- Original `"5.10"` formatting cannot be recovered from Cricsheet JSON when already serialized as `"5.1"`; resolution metadata records the inference explicitly.
- Substitute fielding is excluded from official ESPNcricinfo career tables; CricketIQ includes substitute counts in combined totals with explicit `primary` vs `substitute` breakdowns.
- These rules have not been compared line by line with official IPL records.
