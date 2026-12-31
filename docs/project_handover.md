# CricketIQ AI — Project Handover

Last updated: 2027-01-01
Previous coding agent: Antigravity
Next coding agent: Step 3H Frontend Agent

## Repository Checkpoint

- Branch: phase-3/advanced-player-analytics
- Analytics implementation checkpoint: 2283418
- Analytics foundation checkpoint: 5d35f19
- Production main baseline: 2cfae3d
- Production backend baseline: 4aa4a0b
- Pre-3G.2B accepted backend baseline: 557 passed, 1 existing warning at HEAD `4833351`.
- Step 3G.2B committed checkpoint: `a09ad1a` (`566 passed, 1 existing warning`).
- Step 3G.3 committed checkpoint: `f81c22d` (`perf(analytics): optimize phase and matchup queries with verified benchmarks`; `567 passed, 1 warning` in global env, `567 passed, 2 warnings` in isolated pinned env).
- Step 3G.4 final backend acceptance: **PASS (local acceptance)** — verified in isolated pinned Python `3.14.0` venv against preserved `cricketiq_wicket_identity_rehearsal_3g2b` and new full-data `cricketiq_step3g4_rehearsal_005_011`.
- API endpoints: 78 (47 legacy + 31 advanced).
- Existing .DS_Store modifications must be preserved.
- Phase 3 changes have not been pushed or deployed.

## Project Roadmap

1. Backend foundation — COMPLETE
2. Frontend redesign — COMPLETE
3. Advanced player analytics — IN PROGRESS
4. Advanced match scorecards
5. Team and venue intelligence
6. Advanced match visualizations
7. Playing XI comparison
8. ML win probability
9. CricketGPT
10. Fantasy optimization
11. Authentication and personalization
12. Production optimization

Do not start later phases without explicit approval.

## Phase 3 Progress

- 3A: System audit — Complete.
- 3B.1: Statistics definitions and schema design — Complete.
- 3B.2: Database migrations and raw-data backfill — Complete.
- 3B.3: Statistics aggregation pipeline — Complete.
- 3B.4: Full-data reconciliation and foundation acceptance — Complete.
- 3C: Advanced batting APIs — Complete.
- 3D: Advanced bowling APIs — Complete.
- 3E: Advanced fielding APIs — Complete.
- 3F: Matchups, phases, form and consistency — Accepted locally through Step 3G.4; production rollout pending.
- 3G.1 and 3G.2A: Independent correctness audit and exact wicket identity design — Complete.
- 3G.2B: Exact wicket event identity implementation and local full-data rehearsal — Complete and committed at `a09ad1a`; no production rollout.
- 3G.3: Evidence-driven backend performance optimization — Complete and committed at `f81c22d`.
- 3G.4: Final backend acceptance (pinned venv, post-`001` → `011` rehearsal, provenance benchmarks, pool diagnostics, 8/8 reconcilers, 78/78 endpoints) — Complete locally (awaiting review/approval for Step 3H).
- 3H: Advanced player profile design and implementation — Pending.
- 3I: Frontend regression and accessibility — Pending.
- 3J: Controlled production rollout — Pending.

## Dataset Reference

- Raw IPL JSON files: 1243.
- Matches: 1243.
- Registered players: 964.
- Squad players: 809.
- Substitute-only fielders: 7.
- Analytics-eligible players: 816.
- Officials-only players: 148.
- Canonical teams: 15.
- Deliveries: 295732.
- Regular-innings deliveries: 295557.
- Regular legal balls: 284465.
- Regular batter runs: 381235.
- Regular bowler-conceded runs: 394281.
- Regular bowler-credited wickets: 13460.
- Regular fielding involvements: 11660.

These are reference values for the current dataset, not constants
to hardcode in application logic.

## Database Migration Status

Production Neon has migrations 001–005 applied.

Phase 3 migrations 006–008, raw-data backfill and aggregate
rebuild have been rehearsed locally but not applied to production.

Read docs/analytics_repair_runbook.md before database operations.

Database roles:
- cricketiq_phase3_test: disposable synthetic regression database.
- cricketiq_phase3_acceptance: full-data read-only acceptance database.
- cricketiq_phase3_clone: preserved full-data clone.
- cricketiq_wicket_identity_rehearsal_3g2b: authorized full-data local migration rehearsal, never a destructive pytest target.
- cricketiq_step3g4_rehearsal_005_011: authorized full-data local rehearsal migrated post-`001` → `002`–`005` → `006`–`011`, preserved read-only, never a destructive pytest target.
- cricketiq_rehearsal_test: preserved pre-Phase-3 rehearsal database.

Never access production or run destructive tests against preserved
databases without explicit authorization.

## Completed Advanced APIs

### Batting — 8 endpoints
Under /players/{player_id}/batting/:
- overview
- seasons
- positions
- dismissals
- innings-type
- opponents
- venues
- innings

### Bowling — 9 endpoints
Under /players/{player_id}/bowling/:
- overview
- seasons
- opponents
- venues
- innings-type
- wicket-types
- discipline
- best-performances
- innings

### Fielding — 6 endpoints
Under /players/{player_id}/fielding/:
- overview
- seasons
- opponents
- venues
- dismissal-types
- matches

### Advanced intelligence — 8 endpoints
Under /players/{player_id}/:
- batting/matchups
- bowling/matchups
- batting/phases
- bowling/phases
- batting/form
- bowling/form
- batting/consistency
- bowling/consistency

Inspect actual schemas and routers for exact API contracts.

## Verification Scripts

Under backend/scripts/Verification/:
- reconcile_step3c.py
- reconcile_step3d.py
- reconcile_step3e.py
- reconcile_step3f.py

Previous agent reported zero reconciliation mismatches.
These results must be independently reviewed and reproduced.

Use explicit VERIFY_DATABASE_URL and read-only transactions.
Inspect script arguments before execution.

## Reference Player Benchmarks

Virat Kohli:
- Runs: 9336.
- Balls faced: 6926.
- Highest score: 113 not out.
- Average: 40.42.
- Strike rate: 134.80.

Yuzvendra Chahal:
- Bowling appearances: 184.
- Legal balls: 4037.
- Runs conceded: 5417.
- Wickets: 233.
- Average: 23.25.
- Economy: 8.05.
- Strike rate: 17.33.
- Best bowling: 5/40.

MS Dhoni:
- Matches: 277.
- Catches: 158.
- Stumpings: 47.
- Run-out involvements: 53.
- Combined fielding involvements: 258.

## Step 3G.2B Local Rehearsal

The approved local rehearsal was restored from a read-only acceptance backup, then migrated with `009` → exact raw backfill → `010` → `011`. The historical 14,705 wicket IDs and 11,266 fielder relationships were retained, and exact event identities were independently reconciled against all 1,243 raw files. All 527 formerly ambiguous wicket-to-delivery candidate joins now use persisted exact delivery positions in phase analytics. The six aggregate projections and the OpenAPI contract were unchanged before the optional committed rehearsal rebuild. See the runbook for backup, commands, recovery, and remaining rollout limits.

No incremental production importer or production migration has been performed. Phase 3 frontend work remains pending.

## Step 3G — Remaining Work

Perform a comprehensive backend acceptance review.

Priority correctness checks:
- Recheck exact wicket identity and non-striker attribution during eventual production rollout.
- Reciprocal batter-bowler matchup metrics.
- Phase eligibility and powerplay boundary classification.
- Shortened innings and miscounted overs.
- Rolling-window and consistency calculations.
- Null versus zero semantics.
- Canonical player, team and venue identities.
- Filter validation and pagination.
- All 78 API response contracts.
- Legacy API backward compatibility.

The Step 3F verifier depends on previously verified match_innings
metadata for phase eligibility and powerplay positions.
Independently audit these classifications.

## Step 3G.3 Performance Optimization Results (Local Read-Only Rehearsal)

Measured against `cricketiq_wicket_identity_rehearsal_3g2b` (PostgreSQL 18.4, Python 3.14.0, Apple M3 / 8 GiB, single Uvicorn worker) using `backend/scripts/Verification/benchmark_step3g3.py`. Detailed JSON evidence is stored outside the repo under `~/Backups/CricketIQ/` (`chmod 600`):

- **Optimizations implemented** (`backend/app/services/advanced_analytics.py`, zero schema/index/cache/dependency changes):
  - Pass distinct `match_squads.player_name` values via `= ANY(:player_names)` so PostgreSQL performs one index scan on `idx_deliveries_batter` / `idx_deliveries_bowler` instead of scanning all 295,732 deliveries (`Seq Scan`) or repeating `BitmapAnd` per match.
  - Phase queries (`batting/phases`, `bowling/phases`) eliminate the full-innings `WindowAgg` and `2.98 MB` external merge disk sort by computing the raw intra-over delivery ordinal (across all batters) only on the boundary over (`over_number = pp_to_over_num`), preserving `full_20`, both `expanded_trailing_zero` powerplays, and exact `delivery_seq` wicket joins.
  - Matchup queries skip `JOIN matches` when `season IS NULL` and return total + page via `COUNT(*) OVER()` in one round trip (with a fallback count query only when `skip > 0` returns an empty page).
- **Before → After warm p95 (sequential, 20 iterations, 3 warmups):**
  - `batting/phases` (V Kohli): `182.05 ms` → **`12.67 ms`** (`-93.0%`; DB execution `141.95 ms` w/ disk spill → `18.87 ms`, 0 spills).
  - `bowling/phases` (YS Chahal): `176.43 ms` → **`35.30 ms`** (`-80.0%`).
  - `batting/phases` (RA Jadeja): `168.79 ms` → **`17.09 ms`** (`-89.9%`).
  - `bowling/phases` (RA Jadeja): `185.55 ms` → **`13.40 ms`** (`-92.8%`).
  - `batting/matchups` (V Kohli, `limit=50`): `96.73 ms` → **`64.15 ms`** (`-33.7%`).
  - `batting/matchups` (V Kohli, `limit=200`): `104.97 ms` → **`65.55 ms`** (`-37.6%`).
  - `bowling/matchups` (YS Chahal, `limit=50`): `53.80 ms` → **`36.45 ms`** (`-32.2%`).
  - `fielding/matches` (MS Dhoni, `limit=200`): `16.96 ms` (unchanged, well below `50 ms` target).
- **Concurrency & API-server RSS (1 worker, SQLAlchemy default pool 5+10):**
  - `expensive` `c=16`: `40.13 rps` (p95 `614.83 ms`) → **`143.09 rps` (p95 `181.69 ms`)**, `0` errors.
  - `mixed` `c=16`: `91.61 rps` (p95 `509.91 ms`) → **`302.87 rps` (p95 `152.36 ms`)**, `0` errors.
  - Peak API-server RSS: **`105.64 MiB`** sequential / **`104.28 MiB`** concurrent (target `≤ 350 MiB`; macOS RSS is not directly equivalent to Linux container RSS on Render 512 MB).
- **Connection-pool recommendation (unimplemented and unvalidated):** Current `backend/app/db/database.py` uses `pool_pre_ping=True`, `pool_recycle=300`, and SQLAlchemy defaults (`pool_size=5, max_overflow=10`). A future `pool_size=5, max_overflow=5, pool_timeout=15` setting needs its own load test and Neon connection-budget review; this checkpoint did not change pool settings.
- **Step 3G.4 prerequisites:** Clean pinned-dependency environment verification on the target Python runtime, final pre-production review of Neon disk/memory/RTT headroom, and explicit approval before any production migration or rollout.

### Step 3G.3 final local acceptance (post-optimization audit)

The starting checkpoint was `a09ad1a` on `phase-3/advanced-player-analytics`; the existing Step 3G.3 changes were preserved. The name-array predicates in phases and matchups are prefilters. Match-scoped `match_squads` joins still require the requested canonical `player_id`, and opponent IDs also resolve within the match. The phase boundary ordinal counts **all** deliveries in its over through exact `delivery_seq`, independent of the selected player's balls. Existing wicket tests cover repeated wide/no-ball labels and a non-striker dismissal; the new synthetic test covers shared names in different matches, historical names, the raw boundary ordinal, and matchup pagination. Independent raw reconciliation found zero career or season phase mismatches: 816 eligible players, 816 career comparisons per role, 3,356 season comparisons per role (3,354 applicable player-seasons plus two representative empty-season cases), across 19 seasons. Season labels use persisted `matches.season`; phase classification, deliveries, and wicket statistics come from raw Cricsheet files.

The complete canonicalized OpenAPI schema at `a09ad1a` and the optimized worktree has the same SHA-256, `f611adb8ba131ada2d45458bddfc22fe148084e4646f4dae9a8ab93dbc450338`. Both inventories contain 78 public routes and 78 explicit response models. The backend suite passed **567 tests, 1 existing warning**. The affected identity/phase, matchup, and form/consistency independent verifiers were rerun and passed; other previously reported verifiers were not rerun because application SQL was unchanged.

The earlier before/after JSON files have matching parameters, warmup counts, response digests and `X-Total-Count` values for all 61 cases, with equal 11-table projections. Their file contents do not record the source Git tree, so the claimed pre-edit capture order remains historically unproven. A new optimized-only run independently measured maximum warm p95 values of 18.56 ms for aggregates, 66.24 ms for matchups, and 36.00 ms for phases, all under local targets. Its 61 statuses, response digests and count headers match the earlier optimized file. A new isolated read-only 60-second mixed test recorded 28,256/28,256 successful requests at concurrency 8 (470.56 rps, p95 68.31 ms) and 24,138/24,138 at concurrency 16 (401.40 rps, p95 180.32 ms), with no HTTP errors or timeouts. API-server RSS peaked at 106.62 MiB. Connections tagged to the isolated server peaked at 14 and 19 respectively; the c16 database snapshot exceeds the one-engine default pool's 15 simultaneous checkout ceiling and may include transient closing sessions. It is not a measurement of concurrent checked-out pool connections. New before/after ordered checksums matched across 17 source and aggregate projections, including players, match squads, teams, venues and aliases, in both runs. Evidence is owner-only under `~/Backups/CricketIQ/step3g3_current_20261231_01.json` and `step3g3_stability_20261231_02.json`.

Local macOS RSS, loopback database latency, and default pool behavior do not validate Render/Neon production capacity. Step 3G.4 requires clean pinned-dependency verification, a production schema and resource review, an approved backup/rollout plan, and explicit authorization before production access or migration.

## Frontend Status

Phase 2 frontend redesign is deployed and complete.
Phase 3 advanced player profile UI has not been implemented.

Preserve the established Intelligence Studio design system,
responsive layouts, accessibility and theme support.

Step 3H frontend integration is authorized only after explicit user approval and must use the preserved local rehearsal database (`cricketiq_wicket_identity_rehearsal_3g2b` or `cricketiq_step3g4_rehearsal_005_011`) through read-only application connections.

UI design will be handled separately in Step 3H.

## Immediate Restrictions

- No production database access.
- No deployment.
- No frontend implementation during Step 3G.
- No new product features.
- No dependency upgrades without justification and approval.
- No unrelated refactoring.
- No commits, merges or pushes without explicit approval.
- No secret exposure.
- Preserve all existing work.

## Next Action

Read AGENTS.md and the relevant repository documentation.
Inspect the committed implementation and reproduce the baseline.
Wait for the explicit Step 3G task prompt before modifying code.
