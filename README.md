# CricketIQ-AI

**IPL ball-by-ball data, organized into useful cricket intelligence.**

![React](https://img.shields.io/badge/React-19-149ECA?logo=react&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-0.141-009688?logo=fastapi&logoColor=white) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Neon-4169E1?logo=postgresql&logoColor=white) ![Deployment](https://img.shields.io/badge/Deploy-Netlify%20%2B%20Render-555)

[Live demo](https://cricketiq-ai.netlify.app) · [API documentation](https://cricketiq-ai-0uwx.onrender.com/docs) · [Repository](https://github.com/iyersriram042006/CricketIQ-AI)

## Overview

CricketIQ-AI helps fans, analysts, and developers explore IPL matches and player performance. It turns [Cricsheet](https://cricsheet.org/) match JSON into a relational ball-by-ball dataset, reconciled statistics, charts, comparisons, and filterable API responses. The deployed product is a statistics and exploration platform. Prediction, language-model search, and fantasy optimization are **planned**, not current features.

## Platform at a glance

| Released dataset / API measure | Count |
| --- | ---: |
| IPL matches / raw match files | 1,243 |
| Player identities in `players` (including 148 officials-only IDs) | 964 |
| Deliveries | 295,732 |
| Recorded wicket events | 14,705 |
| Match innings | 2,514 |
| Wicket–fielder records | 11,266 |
| Player–match batting participation rows in `player_match_stats` | 19,111 |
| Player–match bowling statistics | 14,700 |
| Advanced player analytics API endpoints | 31 |

These are counts for the released dataset, not live counters. See the [Phase 3 release report](docs/phase3_release_report.md) for production reconciliation and [statistics definitions](docs/statistics_definitions.md) for statistical meaning.

## Features

| Area | Implemented capabilities |
| --- | --- |
| Dashboard and discovery | Aggregate leaders, team and venue summaries, searchable players, teams, and matches. |
| Players and comparisons | Career profiles, recent innings, progression, season/opponent/venue splits, and player comparison. |
| Matches | Match browsing and existing innings scorecards; richer scorecards are planned. |
| Batting | Career and season summaries, positions, dismissals, innings types, opponents, venues, and innings logs. |
| Bowling | Career and season summaries, wicket types, discipline, best performances, innings types, opponents, venues, and innings logs. |
| Fielding | Catches, stumpings, run-out involvements, dismissal types, season/opponent/venue splits, and match records. |
| Advanced analysis | Batter–bowler matchups, batting/bowling phase splits, rolling form, and consistency. |
| Interface | Search, URL-persistent filters, pagination, responsive layouts, and light/dark/system themes. |

## Architecture

```mermaid
flowchart LR
    C[Cricsheet IPL JSON] --> E[Extraction and backfill scripts]
    E --> D[(PostgreSQL locally / Neon in production)]
    M[Ordered SQL migrations] --> D
    P[Statistics pipeline and reconciliation] <--> D
    D <--> O[SQLAlchemy models and queries]
    O <--> A[FastAPI on Render]
    A <--> F[React and Vite on Netlify]
```

The frontend renders and filters API data. FastAPI validates requests and serves typed responses; SQLAlchemy and PostgreSQL handle relational queries. Extraction, migrations, and statistics rebuilds are separate operational steps, not work performed by a page request.

## Technology stack

| Layer | Verified tools |
| --- | --- |
| Frontend | React, Vite, Tailwind CSS, React Router, Axios |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy, Uvicorn |
| Database | PostgreSQL, Neon in production, psycopg2 |
| Data processing | Cricsheet JSON, Python, pandas, NumPy, SQL |
| Visualization | Recharts |
| Testing | pytest, Vitest, Testing Library, Playwright, axe-core Playwright integration |
| Deployment | Netlify, Render, Neon, GitHub |
| Development tools | Git, npm, pip, PostgreSQL CLI tools |

## Data engineering and correctness

Cricsheet IPL files are parsed into matches, players, squads, innings, deliveries, wickets, and fielders. Canonical player IDs and team/venue aliases keep identities stable across seasons. A delivery's position within its innings (`delivery_seq`) and a one-based wicket event sequence disambiguate repeated ball labels and multiple wickets on one delivery. Constraints and indexes enforce key relationships; aggregate tables and the `player_stats` materialized view serve player and dashboard queries.

Calculations distinguish deliveries, legal balls, and balls faced; regular career statistics exclude Super Overs. Ratios derive from summed numerators and denominators, with undefined values left null. Raw-file reconciliation, read-only checks, guarded dry runs, manifest checks, and ordered migrations protect the data pipeline. Details: [definitions](docs/statistics_definitions.md), [schema analysis](docs/ipl_json_schema_analysis.md), and [runbook](docs/analytics_repair_runbook.md).

## API overview

FastAPI exposes [interactive Swagger documentation](https://cricketiq-ai-0uwx.onrender.com/docs) and the [OpenAPI schema](https://cricketiq-ai-0uwx.onrender.com/openapi.json). Representative source-defined routes:

| Group | Example |
| --- | --- |
| Dashboard | `GET /analytics/dashboard` |
| Players and comparison | `GET /players`, `GET /players/{player_id}/career`, `GET /player-comparison` |
| Teams and venues | `GET /teams/{team_name}`, `GET /venue-analytics/top-venues` |
| Matches and scorecards | `GET /matches/{match_id}`, `GET /matches/{match_id}/scorecard` |
| Advanced player analytics | `GET /players/{player_id}/batting/overview`, `/bowling/overview`, `/fielding/overview` |
| Matchups, phases, form | `GET /players/{player_id}/batting/matchups`, `/bowling/phases`, `/batting/form` |

Paginated routes expose `X-Total-Count` where specified by their contracts. The advanced player API comprises 31 batting, bowling, fielding, matchup, phase, form, and consistency routes.

## Repository structure

```text
backend/
  app/           FastAPI routes, schemas, models, services
  migrations/    Ordered SQL migrations 001–011
  scripts/       Extraction, migration/backfill, analytics, verification
  tests/         Backend regression and database safety tests
frontend/
  src/           React pages, components, API client
  tests/         Browser regression tests
data/
  raw/           Cricsheet IPL match JSON
  processed/     Extracted CSV data
docs/            Definitions, runbooks, release and design notes
```

## Local development

Use Python compatible with the pinned requirements (release checks used Python 3.14), Node.js/npm compatible with Vite 8, and local PostgreSQL with `psql`/`createdb`. Run from the repository root. Keep credentials in local environment variables outside source control.

```bash
git clone https://github.com/iyersriram042006/CricketIQ-AI.git
cd CricketIQ-AI
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-dev.txt
cd frontend && npm ci && cd ..
```

For a **fresh empty local database**, create a database you own and load the schema-only fixture. This creates tables but **does not load the IPL dataset or produce working analytics**:

```bash
createdb cricketiq_dev
psql -X -v ON_ERROR_STOP=1 -d cricketiq_dev -f backend/tests/fixtures/baseline_schema.sql
```

For populated analytics, use an existing locally restored baseline and follow the [forward-only migration and data-loading runbook](docs/analytics_repair_runbook.md) after verifying schema state. Apply `001`–`011` in their documented order with raw backfills and statistics rebuilds at the indicated gates; **do not rerun `001` after `002`**. The repository does not offer a one-command full-data bootstrap from an empty schema. Never point setup or regression commands at production or preserved databases.

For an already initialized local database, set the application URL and run both services:

```bash
export DATABASE_URL='postgresql+psycopg2://localhost:5432/cricketiq_dev'
cd backend && uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
# In another terminal, from the repository root:
cd frontend && npm run dev
```

The frontend API client defaults to `http://127.0.0.1:8000`; `VITE_API_URL` overrides it. Open Vite's displayed local URL. A schema-only database will not show real cricket results.

## Testing and quality assurance

The [Phase 3 release report](docs/phase3_release_report.md) records these **scoped** results, not exhaustive production coverage:

| Check | Reported result |
| --- | ---: |
| Backend automated tests | 615/615 |
| Frontend unit tests | 219/219 |
| Local performance checks | 42/42 |
| Production aggregate reconciliation | 12/12 |
| Production row and normalized career fingerprints | 10/10 (7 + 3) |
| Live backend API smoke checks | 124/124 |
| Live frontend browser smoke checks | 56/56 |

Local performance checks do not establish production load capacity. Production smoke checks sampled API and representative frontend paths; they were not an exhaustive browser or accessibility audit.

Backend regression tests recreate **only** the explicitly authorized disposable `cricketiq_phase3_test` and listed synthetic fixture databases. Check [database safety rules](AGENTS.md) before running them; never substitute an acceptance, clone, rehearsal, or production URL.

```bash
LOCAL_PG_USER='<your-local-postgres-role>' # Replace with your local PostgreSQL role.
TEST_DATABASE_URL="postgresql://${LOCAL_PG_USER}@localhost:5432/cricketiq_phase3_test" python -m pytest backend/tests -q
cd frontend
npm test
npm run lint
npm run build
# With the browser-test services configured for local use:
npm run test:e2e
```

## Production deployment

GitHub hosts source, Netlify serves the React build, Render runs FastAPI, and Neon hosts PostgreSQL. Production database changes follow a controlled sequence: verify a backup and recovery path, check schema state, run forward migrations and guarded backfills, reconcile against raw data, then deploy compatible application code. Render free-tier cold starts can delay the first request. See the [release report](docs/phase3_release_report.md) for deployment verification and limitations.

## Roadmap

- [x] Phase 1: Backend and Database Foundation
- [x] Phase 2: Frontend Redesign
- [x] Phase 3: Advanced Player Analytics
- [ ] Phase 4: Advanced Match Scorecards
- [ ] Phase 5: Team and Venue Intelligence
- [ ] Phase 6: Advanced Match Visualizations
- [ ] Phase 7: Playing XI Comparison
- [ ] Phase 8: ML Win Probability
- [ ] Phase 9: CricketGPT
- [ ] Phase 10: Fantasy Team Optimization
- [ ] Phase 11: Authentication and Personalization
- [ ] Phase 12: Production Optimization

Unchecked items are planned work.

## Documentation, data attribution, and license

- [Phase 3 release report](docs/phase3_release_report.md) · [Statistics definitions](docs/statistics_definitions.md) · [Database runbook](docs/analytics_repair_runbook.md) · [Data dictionary](docs/data_dictionary.md)
- IPL ball-by-ball source: [Cricsheet](https://cricsheet.org/). Attribute the dataset separately from this application's code.
- Application code: [MIT License](LICENSE).

## Author

[Sriram Iyer](https://github.com/iyersriram042006)
