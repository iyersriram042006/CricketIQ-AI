# CricketIQ AI — Project Handover

Last updated: 2026-12-31
Previous coding agent: Antigravity
Next coding agent: Codex

## Repository Checkpoint

- Branch: phase-3/advanced-player-analytics
- Analytics implementation checkpoint: 2283418
- Analytics foundation checkpoint: 5d35f19
- Production main baseline: 2cfae3d
- Production backend baseline: 4aa4a0b
- Pre-3G.2B accepted backend baseline: 557 passed, 1 existing warning at HEAD `4833351`.
- Step 3G.2B local verification: 566 passed, 1 existing warning (uncommitted worktree).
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
- 3F: Matchups, phases, form and consistency — Conditionally accepted.
- 3G.1 and 3G.2A: Independent correctness audit and exact wicket identity design — Complete.
- 3G.2B: Exact wicket event identity implementation and local full-data rehearsal — In review; no production rollout.
- 3G.3: Await explicit instructions.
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

## Known Performance Concerns

Previous local warm median endpoint measurements:
- Batting phases: 261.63 ms.
- Bowling phases: 150.69 ms.
- Batting matchups: 100.23 ms.
- Bowling matchups: 56.93 ms.
- Fielding match history: 14.92 ms.

Phase queries currently perform delivery-table sequential scans
and window aggregation. A disk-based sort was observed.

Investigate query plans and measured optimization alternatives.
Do not add indexes or aggregate tables without evidence.

The reconciliation script peak RSS was approximately 147 MiB.
This is not an API-server memory benchmark.

Measure API-server memory and concurrent request behavior separately.

Production Render/Neon latency and free-tier resource limits
remain unverified for Phase 3.

## Frontend Status

Phase 2 frontend redesign is deployed and complete.
Phase 3 advanced player profile UI has not been implemented.

Preserve the established Intelligence Studio design system,
responsive layouts, accessibility and theme support.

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
