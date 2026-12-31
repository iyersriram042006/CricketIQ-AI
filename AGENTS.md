# CricketIQ AI — Coding Agent Instructions

## Project

CricketIQ AI is an IPL cricket analytics and intelligence platform.

Technology stack:
- Backend: Python, FastAPI, SQLAlchemy, Pydantic.
- Database: PostgreSQL locally, Neon in production.
- Frontend: React, Vite, Tailwind CSS, Recharts.
- Data source: Cricsheet IPL JSON files.
- Deployment: Render backend and Netlify frontend.

## Mandatory Reading

Before implementing changes, inspect:
- README.md
- docs/statistics_definitions.md
- docs/analytics_repair_runbook.md
- docs/ipl_json_schema_analysis.md
- Relevant source files, tests and database migrations.

Treat actual repository code and verified database schemas as the source of truth.

## Development Workflow

1. Inspect the current branch, HEAD and working tree.
2. Understand the existing implementation before editing.
3. Implement only the explicitly requested task.
4. Preserve existing functionality and API compatibility.
5. Run relevant tests and the complete regression suite.
6. Report changes, verification evidence and remaining limitations.
7. Stop and wait for review before starting another task.

Do not commit, merge, push, deploy or switch branches without explicit approval.

Never discard existing user changes or modify unrelated files.
Preserve existing .DS_Store modifications and exclude them from commits.

## Database Safety

- Never access or modify production Neon without explicit approval.
- Never expose database credentials, tokens or environment secrets.
- Never automatically load production credentials for verification scripts.
- Use explicit database configuration and validate the target before executing.
- Use read-only transactions for full-data verification.
- Destructive pytest runs must start with the explicitly approved local
  `cricketiq_phase3_test` database. The suite may recreate only the auxiliary
  synthetic databases explicitly listed in `backend/tests/db_safety.py`.
- Validate the exact DROP/CREATE target before opening an admin connection.
  A `_test` suffix alone never authorizes a database.

Database roles:
- cricketiq_phase3_test: disposable synthetic regression database.
- cricketiq_phase3_acceptance: full-data read-only verification.
- cricketiq_phase3_clone: preserved full-data development clone.
- cricketiq_rehearsal_test: preserved historical rehearsal database.
- cricketiq_wicket_identity_rehearsal_3g2b: authorized full-data local wicket identity rehearsal; never a destructive pytest target.

Never run destructive tests against acceptance, clone or rehearsal databases.
Never assume a database is disposable solely because its name ends in _test.

## Cricket Statistics Correctness

Follow docs/statistics_definitions.md.

- Exclude Super Overs from regular player career statistics.
- Distinguish legal balls, deliveries and batting balls faced.
- Preserve approved batting and bowling calculation conventions.
- Never join deliveries using ambiguous repeated ball labels.
- Join wicket events to deliveries by `(match_id, innings_number, delivery_seq)` and retain the one-based `wicket_event_seq` within a delivery. Preserve `wicket_id` and its fielder relationships.
- Preserve canonical player IDs and team/venue aliases.
- Calculate aggregate ratios from summed numerators and denominators.
- Undefined ratios must return null, not fabricated zeros.
- Preserve shortened-innings and powerplay metadata.
- Distinguish fielding involvements from unique dismissals.
- Do not invent unavailable cricket tracking data.
- Do not silently change existing statistical definitions.

## Backend Standards

- Explicit typed Pydantic response models.
- Parameterized SQL and validated inputs.
- Deterministic sorting and bounded pagination.
- Preserve X-Total-Count pagination contracts.
- Avoid N+1 queries and unnecessary application-side data scans.
- Add indexes or aggregate tables only with measured justification.
- Preserve legacy API response contracts.
- No unnecessary dependencies or unrelated refactoring.

## Frontend Standards

- Reuse the established design system and UI components.
- Support light, dark and system themes.
- Maintain responsive layouts and accessibility.
- Preserve loading, error, empty and retry states.
- Cancel stale requests.
- Never fabricate statistics or substitute missing values with zeros.
- Do not redesign unrelated pages.

## Verification

- Use independent raw Cricsheet reconciliation where applicable.
- Do not import production calculation helpers into independent verifiers.
- Explicitly disclose reliance on production-derived metadata.
- Measure query performance before proposing optimization.
- Distinguish local measurements from production performance.
- Never claim tests passed unless they were actually executed.

Backend regression command from repository root:

TEST_DATABASE_URL=postgresql://sriram@localhost:5432/cricketiq_phase3_test python3 -m pytest backend/tests -q

Inspect the active Python environment before running tests.

## Required Final Report

Include:
- Starting branch and HEAD.
- Files created and modified.
- Implementation summary.
- Test commands and actual results.
- Data reconciliation results.
- Performance measurements where relevant.
- Backward compatibility results.
- git diff --check and git status.
- Remaining risks, assumptions and blockers.

Do not hide failed tests or unresolved correctness issues.
