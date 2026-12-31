# Statistics definitions

Source: Cricsheet JSON (parsed losslessly with `parse_float=str`). Applies to `player_match_stats`, `player_career_stats`, `player_stats`, `player_bowling_match_stats`, `player_bowling_career_stats`, `player_fielding_career_stats`, `match_innings`, `wicket_fielders`, and the API.

## Execution order (migrations, backfill, and rebuild)

1. `backend/migrations/001_analytics_repair.sql` through `005_indexes.sql` (historical; never rerun `001` after `002`)
2. `backend/migrations/006_phase3_schema_expand.sql` (transitional nullable expansion; no `DEFAULT 0` on new extras)
3. `backend/scripts/Migration/backfill_phase3_from_raw.py` (dry-run default, then `--apply`; verifies positional deliveries, 7-tuple wickets, lossless powerplay tokens, and existing normalized rows)
4. `backend/migrations/007_phase3_validate_and_aggregates.sql` (enforces `NOT NULL` with no default + arithmetic CHECKs + creates empty bowling/fielding aggregate tables)
5. `backend/migrations/008_phase3_indexes.sql` (creates 5 non-redundant Phase 3 indexes; rejects execution before `007`)
6. `backend/scripts/Analytics/stats_pipeline.py` (dry-run default, then `--apply`; transactional rebuild of all batting, bowling, fielding aggregates and `player_stats` MV)
7. `backend/migrations/009_wicket_identity_expand.sql` (adds nullable exact wicket event positions)
8. `backend/scripts/Migration/backfill_wicket_identity_from_raw.py` (validated dry-run, then `--apply` with the printed raw manifest SHA-256)
9. `backend/migrations/010_wicket_identity_constraints.sql`, then `011_wicket_identity_validate.sql` (unique event key, positive sequences, composite delivery FK, validated constraints, and final `NOT NULL`)
10. Re-run `stats_pipeline.py` on the enforced schema to verify unchanged aggregates. The pipeline explicitly checks the schema stage: the historical post-006/pre-009 build uses its historical dismissed-only label fallback; the enforced post-011 build uses `wickets.delivery_seq` directly. Partial identity stages are rejected.

The Phase 3 historical backfill remains a **pre-009** operation. New identity-aware CSV loading requires post-011 schema and exact extraction headers; it does not replace the historical production rollout sequence.

## Global rules and NULL/zero semantics

| Term | Definition |
|---|---|
| Scope | Regular innings (`innings_number <= 2`, verified against raw `super_over` flag). Super Overs are excluded from all player aggregates. No-result matches are included in player statistics. |
| Player identity | Cricsheet registry ID resolved per match via `match_squads` `(match_id, player_name)` for deliveries/wickets, and match-scoped `info.registry.people` stored directly on `wicket_fielders.fielder_id` (required because substitute fielders are absent from `match_squads`). |
| Eligibility | Batting/bowling career tables cover players in `match_squads` (809 in baseline IPL data). `player_fielding_career_stats` covers all players with fielding events including substitute-only fielders (7 in baseline data). Officials-only IDs (148) are excluded from all player aggregate tables; legacy `/players/{id}` lookup remains unchanged. |
| NULL vs zero | Counts default to `0` for qualifying rows. Ratios use `NULLIF(denominator, 0)` and return `NULL` when undefined (never `0`). `highest_score` and `highest_score_not_out` are `NULL` when `innings = 0`. Unknown historical extras remain `NULL` between `006` and backfill. |
| Overs arithmetic | Overs strings (e.g., `19.4`) are strictly display formatting of integer `legal_balls`: `CONCAT(legal_balls / 6, '.', legal_balls % 6)`. All calculations use integer `legal_balls`. |
| Exact wicket event identity | `deliveries.delivery_seq` is the one-based array position within a match innings. `wickets.(match_id, innings_number, delivery_seq, wicket_event_seq)` identifies a single wicket event; `wicket_event_seq` is the one-based index within that delivery's raw `wickets[]` array. Both sequences are positive and non-null in the final schema. `wicket_id` and `wicket_fielders.wicket_id` remain stable. Ball labels can repeat after wides or no-balls and must not be used as chronological keys. Multiple wickets may share a delivery with different event ordinals. |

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

## Advanced batting analytics API (Step 3C)

Eight read-only endpoints under `tags=["Batting Analytics"]` expose verified Phase 3 batting aggregates (`player_career_stats`, `player_match_stats`, `match_innings`, `matches`, `team_aliases`, `venue_aliases`) with explicit Pydantic v2 `response_model` schemas and parameterized SQL. All existing legacy player endpoints keep their original routes, schemas, `boundary_percentage` semantics, and eligibility rules.

### Legacy player API correctness fixes

- `GET /players/{player_id}/recent-innings`: resolves `opponent` via `LEFT JOIN team_aliases` (`COALESCE(ta.canonical_name, pms.opponent)`) so historical franchise names map to canonical names compatible with team profile routes. Schema unchanged.
- `GET /players/{player_id}/vs-bowler`: returns canonical `players.player_name` for `bowler` even when queried by `player_id` or zero-encounter ID. Preserves ID/name lookup, `404` unknown player/bowler, `409` ambiguous duplicate name, `422` validation, and matchup SQL.

### Endpoints

| Endpoint | Response model | Filters / pagination | Ordering |
|---|---|---|---|
| `GET /players/{player_id}/batting/overview` | `BattingOverviewResponse` | None — all-career summary reading `player_career_stats` (includes shortened innings, excludes Super Overs; `include_shortened` is not currently supported) | Single object |
| `GET /players/{player_id}/batting/seasons` | `list[BattingSeasonStatResponse]` | `include_shortened: bool = true` | `season ASC NULLS LAST` |
| `GET /players/{player_id}/batting/positions` | `list[BattingPositionStatResponse]` | `include_shortened: bool = true` | Exact positions `ASC NULLS LAST`, then `ambiguous` bucket |
| `GET /players/{player_id}/batting/dismissals` | `BattingDismissalsResponse` | `include_shortened: bool = true` | `count DESC, dismissal_type ASC` |
| `GET /players/{player_id}/batting/innings-type` | `list[BattingInningsTypeStatResponse]` | `include_shortened: bool = true` | `innings_number ASC` (`1` = `batting_first`, `2` = `chasing`) |
| `GET /players/{player_id}/batting/opponents` | `list[BattingOpponentStatResponse]` | `include_shortened: bool = true` | `runs DESC, canonical_opponent ASC` |
| `GET /players/{player_id}/batting/venues` | `list[BattingVenueStatResponse]` | `include_shortened: bool = true` | `runs DESC, canonical_venue ASC NULLS LAST` |
| `GET /players/{player_id}/batting/innings` | `list[BattingInningsEntry]` | `skip` (`0..1000000`, default `0`), `limit` (`1..200`, default `50`), `sort` (`asc`/`desc`, default `desc`), `include_shortened` (`true`), `season` (`^\d{4}(/\d{2})?$`), `opponent` (canonical or alias), `venue` (canonical or alias), `innings_type` (`batting_first`/`chasing`), `not_out` (`bool`), `dismissal_type` (11 dismissal kinds; rejects `retired hurt`/`retired not out`), `min_runs` (`0..500`); sets `X-Total-Count` header | `m.match_date DESC NULLS LAST, pms.match_id DESC` (or `ASC` when `sort=asc`) |

### API metric, eligibility, and empty-data semantics

- **Eligibility:** Derived purely from data via `EXISTS (match_squads) OR EXISTS (wicket_fielders)` (`816` players in baseline IPL data: `809` squad players + `7` substitute-only fielders). Unknown IDs and officials-only IDs (`148`) return HTTP `404` (`{"detail": "Player not found"}`).
- **Empty batting data:** Eligible players with zero batting innings (squad non-batters and substitute-only fielders) return HTTP `200`: `overview` returns integer `0` counts (`matches = 0` for substitute-only fielders absent from `match_squads`, `matches > 0` for squad non-batters), `null` for `highest_score`, `highest_score_not_out`, and all ratio fields; `dismissals` returns `innings = 0`, `not_outs = 0`, `dismissals = 0`, `null` percentages, and `breakdown = []`; list endpoints return `[]`; `/batting/innings` returns `[]` with `X-Total-Count: 0`.
- **Additional API ratios (PostgreSQL `ROUND(..., 2)` on `numeric`):**
  - `dot_ball_percentage`: `100.0 * dot_balls / NULLIF(balls_faced, 0)`
  - `boundary_percentage`: preserved boundary-ball % (`100.0 * (fours + sixes) / NULLIF(balls_faced, 0)`)
  - `boundary_run_percentage`: `100.0 * (4 * fours + 6 * sixes) / NULLIF(runs, 0)`
  - `balls_per_boundary`: `balls_faced / NULLIF(fours + sixes, 0)`
  - Split `average`, `strike_rate`, `dot_ball_percentage`, `boundary_percentage`, `boundary_run_percentage`, and `balls_per_boundary` are computed from summed group numerators and denominators (never averaged match ratios).
- **Dismissal denominators:** `percentage_of_dismissals = 100.0 * count / NULLIF(dismissals, 0)` and `percentage_of_innings = 100.0 * count / NULLIF(innings, 0)`. Summary fields `dismissals_percentage_of_innings` and `not_outs_percentage_of_innings` use `innings` as denominator and sum with `breakdown[*].count == dismissals == innings - not_outs`. `retired hurt` and `retired not out` are excluded from dismissals and counted as not-outs; `retired out` is included as a dismissal.
- **Ambiguous batting positions:** In `/batting/positions`, rows with `batting_position_basis` in `('ambiguous_simultaneous', 'dismissed_only')` are grouped separately with `batting_position = null`, `attribution_status = "ambiguous"`, and sorted `attribution_bases`. Exact bases retain their integer `batting_position` with `attribution_status = "exact"`. In `/batting/innings`, each row exposes the recorded deterministic `batting_position`, `batting_position_basis`, and `is_position_ambiguous`.
- **Innings type:** `innings_number = 1` maps to `"batting_first"` and `innings_number = 2` maps to `"chasing"` strictly from verified regular innings metadata (`innings_number <= 2`), without inferring chase success.
- **Canonical teams & venues:** `opponent`, `batting_team`, and `venue` resolve via `team_aliases` / `venue_aliases`; `/batting/innings` `opponent` and `venue` query filters resolve both aliases and canonical names symmetrically.

## Advanced bowling analytics API (Step 3D)

Nine read-only endpoints under `tags=["Bowling Analytics"]` expose verified Phase 3 bowling aggregates (`player_bowling_career_stats`, `player_bowling_match_stats`, `player_career_stats`, `wickets`, `match_squads`, `match_innings`, `matches`, `team_aliases`, `venue_aliases`) with explicit Pydantic v2 `response_model` schemas and parameterized SQL. All existing batting and legacy endpoints remain unchanged.

### Endpoints

| Endpoint | Response model | Filters / pagination | Ordering |
|---|---|---|---|
| `GET /players/{player_id}/bowling/overview` | `BowlingOverviewResponse` | None — all-career summary reading `player_bowling_career_stats` (includes shortened innings, excludes Super Overs; `include_shortened` is not currently supported) | Single object |
| `GET /players/{player_id}/bowling/seasons` | `list[BowlingSeasonStatResponse]` | `include_shortened: bool = true` | `season ASC` |
| `GET /players/{player_id}/bowling/opponents` | `list[BowlingOpponentStatResponse]` | `include_shortened: bool = true` | `wickets DESC, runs_conceded ASC, canonical_opponent ASC` |
| `GET /players/{player_id}/bowling/venues` | `list[BowlingVenueStatResponse]` | `include_shortened: bool = true` | `wickets DESC, runs_conceded ASC, canonical_venue ASC NULLS LAST` |
| `GET /players/{player_id}/bowling/innings-type` | `list[BowlingInningsTypeStatResponse]` | `include_shortened: bool = true` | `innings_number ASC` (`1` = `bowling_first`, `2` = `defending`) |
| `GET /players/{player_id}/bowling/wicket-types` | `BowlingWicketTypesResponse` | `include_shortened: bool = true` | `count DESC, wicket_type ASC` |
| `GET /players/{player_id}/bowling/discipline` | `BowlingDisciplineResponse` | `include_shortened: bool = true` | Single object |
| `GET /players/{player_id}/bowling/best-performances` | `list[BowlingBestPerformanceEntry]` | `limit` (`1..50`, default `10`), `season` (`^\d{4}(/\d{2})?$`), `include_shortened: bool = true` | `wickets DESC, runs_conceded ASC, legal_balls ASC, m.match_date DESC NULLS LAST, match_id DESC` |
| `GET /players/{player_id}/bowling/innings` | `list[BowlingInningsEntry]` | `skip` (`0..1000000`, default `0`), `limit` (`1..200`, default `50`), `sort` (`asc`/`desc`, default `desc`), `include_shortened` (`true`), `season` (`^\d{4}(/\d{2})?$`), `opponent` (canonical or alias), `venue` (canonical or alias), `innings_type` (`bowling_first`/`defending`), `min_wickets` (`0..10`); sets `X-Total-Count` header | `m.match_date DESC NULLS LAST, match_id DESC` (or `ASC` when `sort=asc`) |

### Denominators, eligibility, and NULL/zero semantics

- **Eligibility:** Reuses `ensure_eligible_player` (`EXISTS match_squads OR EXISTS wicket_fielders`: `816` baseline players; `148` officials-only and unknown IDs return HTTP `404`).
- **Empty data vs zero wickets:** Eligible non-bowlers (`matches > 0` for squad players, `matches = 0` for substitute-only fielders) return HTTP `200` with `innings = 0`, `matches_bowled = 0`, `overs = "0.0"`, zero counts, `null` ratios, `null` `best_*` fields, `breakdown = []`, `[]` lists, and `X-Total-Count: 0`. Wicketless bowlers retain `innings > 0`, `best_wickets = 0`, `best_bowling = "0/<runs>"`, `economy` (when `legal_balls > 0`), and `null` `average`/`strike_rate`.
- **Overs notation:** String display `CONCAT(legal_balls / 6, '.', legal_balls % 6)` (never decimal arithmetic).
- **Split and career ratios (summed numerators/denominators, PostgreSQL `ROUND(..., 2)`):**
  - `average`: `runs_conceded / NULLIF(wickets, 0)`
  - `economy`: `6.0 * runs_conceded / NULLIF(legal_balls, 0)`
  - `strike_rate`: `legal_balls / NULLIF(wickets, 0)`
  - `dot_ball_percentage`: `100.0 * dot_balls / NULLIF(legal_balls, 0)`
  - `strict_dot_ball_percentage`: `100.0 * strict_dot_balls / NULLIF(legal_balls, 0)`
  - `boundary_ball_pct_conceded`: `100.0 * (fours_conceded + sixes_conceded) / NULLIF(legal_balls + noballs_balls, 0)`
- **Discipline denominators:** `illegal_deliveries = wides_balls + noballs_balls` (delivery counts, never runs). `legal_delivery_percentage`, `wide_delivery_percentage`, and `noball_delivery_percentage` use `total_deliveries` as denominator. `dot_ball_percentage` and `strict_dot_ball_percentage` use `legal_balls`. `boundary_ball_pct_conceded` uses `legal_balls + noballs_balls`. Byes, leg-byes, and penalty runs are excluded from `runs_conceded`.
- **Wicket types:** Only the 6 bowler-credited dismissal kinds (`bowled`, `caught`, `caught and bowled`, `lbw`, `stumped`, `hit wicket`) in regular innings (`innings_number <= 2`), never merging `caught and bowled` with `caught`; `percentage_of_wickets = 100.0 * count / NULLIF(wickets, 0)`. Reconciles exactly with aggregate `wickets`.
- **Innings type & aliases:** `innings_number = 1` maps to `"bowling_first"`, `2` to `"defending"` (no defense-success inference). `bowling_team`, `opponent`, and `venue` resolve via `team_aliases`/`venue_aliases`; query filters resolve aliases and canonical names symmetrically.

### Independent verification commands (read-only)

```bash
VERIFY_DATABASE_URL=postgresql://user@localhost:5432/cricketiq_phase3_acceptance \
  python3 backend/scripts/Verification/reconcile_step3c.py

VERIFY_DATABASE_URL=postgresql://user@localhost:5432/cricketiq_phase3_acceptance \
  python3 backend/scripts/Verification/reconcile_step3d.py --include-perf
```

Both scripts enforce `default_transaction_read_only=on` and `conn.set_session(readonly=True)`, derive paths relative to the repository root, and share no calculation logic with production code.

## Advanced fielding analytics API (Step 3E)

Six read-only endpoints under `tags=["Fielding Analytics"]` expose verified Phase 3 fielding data (`player_fielding_career_stats`, `wicket_fielders`, `wickets`, `match_squads`, `match_innings`, `matches`, `team_aliases`, `venue_aliases`) with explicit Pydantic v2 `response_model` schemas and parameterized SQL. No new fielding aggregate table is required (`< 4 ms` local PostgreSQL execution time).

### Endpoints

| Endpoint | Response model | Filters / pagination | Ordering |
|---|---|---|---|
| `GET /players/{player_id}/fielding/overview` | `FieldingOverviewResponse` | None — all-career summary reading `player_fielding_career_stats` (incl. shortened innings, excl. Super Overs) plus `matches_with_involvements` | Single object |
| `GET /players/{player_id}/fielding/seasons` | `list[FieldingSeasonStatResponse]` | `include_shortened: bool = true` | `season ASC` |
| `GET /players/{player_id}/fielding/opponents` | `list[FieldingOpponentStatResponse]` | `include_shortened: bool = true` | `involvements_total DESC, opponent ASC` |
| `GET /players/{player_id}/fielding/venues` | `list[FieldingVenueStatResponse]` | `include_shortened: bool = true` | `involvements_total DESC, venue ASC NULLS LAST` |
| `GET /players/{player_id}/fielding/dismissal-types` | `FieldingDismissalTypesResponse` | `include_shortened: bool = true` | `count DESC, category ASC` |
| `GET /players/{player_id}/fielding/matches` | `list[FieldingMatchEntry]` | `skip` (`0..1000000`, def `0`), `limit` (`1..200`, def `50`), `sort` (`asc`/`desc`, def `desc`), `include_shortened` (`true`), `season` (`^\d{4}(/\d{2})?$`), `opponent` (alias/canonical), `venue` (alias/canonical), `attribution` (`primary`/`substitute`), `min_involvements` (`1..20`); sets `X-Total-Count` header | `m.match_date DESC NULLS LAST, match_id DESC` (or `ASC` when `sort=asc`) |

### Attribution, denominators, empty-data semantics, and unsupported metrics

- **Eligibility:** Reuses `ensure_eligible_player` (`EXISTS match_squads OR EXISTS wicket_fielders`: `816` baseline players; `148` officials-only and unknown IDs return HTTP `404`). Substitute-only fielders (`7` in baseline data) retain their actual fielding involvements with `matches = 0`.
- **Event attribution (regular innings `innings_number <= 2`, Super Overs excluded):**
  - Ordinary catches (`caught`) and stumpings (`stumped`) come from normalized `wicket_fielders`, preserving raw `is_substitute`.
  - Caught-and-bowled (`caught and bowled`) is credited exactly once to the bowler (`is_substitute = false`), never merged with ordinary catches in `/dismissal-types`.
  - Run-out involvements: `1` listed fielder → **solo** (never inferred as a direct hit); `>= 2` listed fielders → **assisted** (each listed fielder receives one involvement). Unattributed run-outs (`0` listed fielders: `177` regular-innings, `182` all-innings) are never assigned to invented players.
  - `fielding_team` and `opponent` are derived strictly from `matches` and `match_innings.batting_team` via `team_aliases` — never inferred from `match_squads`.
- **Summed involvements vs unique dismissals:** `involvements_total = catches_total + stumpings_total + run_outs_total` counts player involvements, **not** unique team dismissals.
- **Denominators:** `/dismissal-types` computes `percentage_of_involvements = 100.0 * count / NULLIF(involvements_total, 0)`. Returns `null` when zero (`breakdown = []`).
- **Empty data & match history:** Eligible players with zero recorded involvements return HTTP `200` with integer `0` counts, `breakdown = []`, `[]` lists, and `X-Total-Count: 0`. `/fielding/matches` includes only matches with recorded fielding involvements (not a complete history of matches fielded); `attribution` filters event rows to `primary` (`NOT is_substitute`) or `substitute` (`is_substitute`) before per-match aggregation.
- **Unsupported metrics (not inferred):** dropped catches, catch efficiency, fielding positions, runs saved, direct-hit counts, wicketkeeping appearances, wicketkeeping efficiency, and fielding opportunities.

### Independent verification command (read-only)

```bash
VERIFY_DATABASE_URL=postgresql://user@localhost:5432/cricketiq_phase3_acceptance \
  python3 backend/scripts/Verification/reconcile_step3e.py --include-perf
```

## Matchups, phase-wise splits, rolling form, and consistency API (Step 3F)

Eight read-only endpoints under `tags=["Advanced Player Analytics"]` expose batter-bowler matchups, phase-wise batting/bowling splits, chronological rolling form, and consistency distributions with explicit Pydantic v2 `response_model` schemas and parameterized SQL.

### Endpoints

| Endpoint | Response model | Key parameters / pagination | Ordering |
|---|---|---|---|
| `GET /players/{player_id}/batting/matchups` | `list[MatchupEntry]` | `skip` (`0..1000000`), `limit` (`1..200`, def `50`), `min_balls` (`0..1000`, filters `balls_faced`), `season`, `opponent_id`, `sort` (`runs`\|`balls_faced`\|`dismissals`\|`strike_rate`\|`average`), `order` (`asc`\|`desc`); sets `X-Total-Count` | Dynamic `sort` `order` `NULLS LAST, opponent_id ASC` |
| `GET /players/{player_id}/bowling/matchups` | `list[MatchupEntry]` | Same, except `min_balls` filters `legal_balls`, `sort` (`wickets`\|`legal_balls`\|`runs_conceded`\|`economy`\|`bowling_average`\|`bowling_strike_rate`); sets `X-Total-Count` | Dynamic `sort` `order` `NULLS LAST, opponent_id ASC` |
| `GET /players/{player_id}/batting/phases` | `BattingPhasesResponse` | `season` (opt); defaults strictly to verified `full_20` cohort | `powerplay`, `middle`, `death` |
| `GET /players/{player_id}/bowling/phases` | `BowlingPhasesResponse` | `season` (opt); defaults strictly to verified `full_20` cohort | `powerplay`, `middle`, `death` |
| `GET /players/{player_id}/batting/form` | `list[BattingFormEntry]` | `limit` (`1..50`, def `10`), `include_shortened: bool = true` | `match_date DESC NULLS LAST, match_id DESC` |
| `GET /players/{player_id}/bowling/form` | `list[BowlingFormEntry]` | `limit` (`1..50`, def `10`), `include_shortened: bool = true` | `match_date DESC NULLS LAST, match_id DESC` |
| `GET /players/{player_id}/batting/consistency` | `BattingConsistencyResponse` | `recent_innings` (`1..200`, opt; default `career`), `include_shortened: bool = true` | Single object |
| `GET /players/{player_id}/bowling/consistency` | `BowlingConsistencyResponse` | `recent_innings` (`1..200`, opt; default `career`), `include_shortened: bool = true` | Single object |

### Definitions and methodology

- **Matchups & sample-size tiers:** Regular innings only (`innings_number <= 2`), Super Overs excluded. Wickets join strictly through `match_squads` (`(match_id, batter_out, bowler)`) — never joining `wickets` to `deliveries` on repeated `ball_number` labels. Only the 6 bowler-credited dismissal kinds count. Batting and bowling counts/ratios are strictly reciprocal (`runs`/`balls_faced`/`batting_dot_balls` vs `runs_conceded`/`legal_balls`/`bowler_dot_balls`/`strict_dot_balls`). Sample-size tiers (descriptive, based on `balls_faced`, not statistical confidence): `very_small` (`< 12`), `small` (`12–29`), `moderate` (`30–59`), `larger` (`>= 60`). Legacy `GET /players/{player_id}/vs-bowler` remains unchanged.
- **Phase boundaries & cohort policy:** Strictly uses the verified `full_20` cohort (`2,418` innings in baseline data; excludes `54` shortened, `8` abandoned/no-result, and `34` Super Over innings, reporting excluded counts plus `pp_expanded_trailing_zero_innings`). Powerplay uses exact delivery ordinal within each over (`ROW_NUMBER() OVER (PARTITION BY match_id, innings_number, over_number ORDER BY delivery_seq ASC) <= pp_to_ball_seq`), respecting `expanded_trailing_zero` powerplays (`829737` inn 2, `1529271` inn 1). Death overs = `over_number >= 15` (overs 15–19); middle = after powerplay end and `< 15`. Batting phase dismissals match `(batter = batter_out OR non_striker = batter_out)` (capturing non-striker run-outs!) and deduplicate via `DISTINCT ON (wicket_id)` so repeated wide/no-ball labels never double-count. Phase `average = runs / NULLIF(dismissals, 0)` (no innings-level not-outs or milestones inferred).
- **Rolling form:** Computed chronologically `ASC` over actual batting innings or actual bowling appearances (never inserting zero rows for did-not-bat / did-not-bowl matches) before returning the latest `limit` rows in `DESC` order. Rolling windows of `5` and `10` return `null` when fewer than `5` / `10` prior+current observations exist. Rolling strike rate, economy, and averages are computed from summed window numerators and denominators.
- **Consistency distributions:** Quartiles (`q1`, `median`, `q3`, `iqr = q3 - q1`) use PostgreSQL `PERCENTILE_CONT` (linear interpolation / R-7 method). Standard deviations use `STDDEV_POP` (population std dev). Batting `30+`, `50+`, and `100+` are cumulative thresholds. Bowling `median_economy` and `stddev_economy_pop` use full-precision per-innings `6.0 * runs_conceded / legal_balls`, excluding spells with `legal_balls = 0`; only the final API distribution values are rounded to two decimals. Stored and displayed per-innings economy remains rounded separately. `aggregate_economy = 6.0 * SUM(runs_conceded) / NULLIF(SUM(legal_balls), 0)` remains distinct from a mean of per-innings economies.
- **Eligibility & NULL/zero semantics:** Reuses `ensure_eligible_player` (`816` baseline players; `148` officials-only and unknown IDs return `404`). Eligible non-batters/non-bowlers and substitute-only fielders return HTTP `200` with empty lists / `sample_size = 0` / `null` ratios and distributions.

### Independent verification command (read-only)

```bash
VERIFY_DATABASE_URL=postgresql://user@localhost:5432/cricketiq_phase3_acceptance \
  python3 backend/scripts/Verification/reconcile_step3f.py --include-perf
```

## Limits of the source data

- A batter who came in but saw no delivery and was not dismissed leaves no trace, so that innings is not counted.
- `absent_hurt` players did not bat: no innings and no dismissal.
- Innings-level `penalty_runs` are not loaded (none in the current data).
- A match abandoned without play is absent from the data, so appearances can differ from official records.
- Original `"5.10"` formatting cannot be recovered from Cricsheet JSON when already serialized as `"5.1"`; resolution metadata records the inference explicitly.
- Substitute fielding is excluded from official ESPNcricinfo career tables; CricketIQ includes substitute counts in combined totals with explicit `primary` vs `substitute` breakdowns.
- These rules have not been compared line by line with official IPL records.
