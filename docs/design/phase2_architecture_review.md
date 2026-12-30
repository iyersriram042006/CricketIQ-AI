# CricketIQ AI — Phase 2 Frontend Architecture Review Report

**Purpose:** Self-contained technical architecture and design-alignment review prepared for independent review by an external reviewer (**Claude web chat**) without repository access.
**Branch:** `phase-2/frontend-redesign` (branched at commit `4aa4a0b`, `origin/main` clean before adding `docs/design/`)
**Scope:** Read-only inspection of the entire existing frontend (`frontend/`), all **18** approved Google Stitch design folders (**10 unique page designs** + responsive/theme variants) under `docs/design/stitch/`, the master design system file (`docs/design/stitch/cricketiq_intelligence_studio_design_system.md`), and the backend API contracts (`backend/app/main.py`, `backend/app/api/**/*.py`, `backend/app/schemas/*.py`).
**Date:** 2026-12-31
**Constraint Verification:** No application code, backend code, database schema, or dependency files were modified. Nothing was committed, pushed, or deployed.

> **Production Baseline Context (Phase 1 — Completed & Verified)**
> - Backend live: `https://cricketiq-ai-0uwx.onrender.com` (FastAPI + SQLAlchemy + PostgreSQL/Neon, Python `3.14.0`, commit `4aa4a0b`, migrations `001`–`005` applied).
> - Frontend live: `https://cricketiq-ai.netlify.app` (React 19 + Vite 8 + Tailwind CSS 4, source unchanged since commit `a91f022`).
> - Real DB counts confirmed live: **1,243** matches, **809** players (eligible via `match_squads`), **15** canonical teams, **42** canonical venues, **295,732** deliveries, **14,655** wickets.
> - Backend test suite: `504 passed`, all `47` routes declare explicit Pydantic `response_model`.
> - Current frontend lint (`npm --prefix frontend run lint` via `oxlint`): `0 warnings and 0 errors` (34 files, 92 rules).
> - Current frontend automated tests: **None** (no test runner installed or configured).

---

## Table of Contents

1. [Existing Frontend Inventory: Structure, Dependencies, Routes & Components](#1-existing-frontend-inventory-structure-dependencies-routes--components)
2. [Current API Contracts & Data-Fetching Patterns](#2-current-api-contracts--data-fetching-patterns)
3. [Mapping of All 10 Stitch Page Designs to Existing React Pages](#3-mapping-of-all-10-stitch-page-designs-to-existing-react-pages)
4. [Supported vs. Unsupported Mockup Features, Metrics & Discrepancies](#4-supported-vs-unsupported-mockup-features-metrics--discrepancies)
5. [Design Tokens, Typography, Colors & Responsive Layout Requirements](#5-design-tokens-typography-colors--responsive-layout-requirements)
6. [Proposed Shared Components, Theme Architecture & PlayerProfile Decomposition](#6-proposed-shared-components-theme-architecture--playerprofile-decomposition)
7. [Existing Functionality & Phase 1 Contracts That Must Be Preserved](#7-existing-functionality--phase-1-contracts-that-must-be-preserved)
8. [Relevant Source Code Excerpts (Verbatim Evidence)](#8-relevant-source-code-excerpts-verbatim-evidence)
9. [Recommended Incremental Implementation Sequence](#9-recommended-incremental-implementation-sequence)
10. [Testing Requirements, Technical Risks & Unresolved Decisions](#10-testing-requirements-technical-risks--unresolved-decisions)

---

## 1. Existing Frontend Inventory: Structure, Dependencies, Routes & Components

### 1.1 Folder Structure & Line Counts

Total under `frontend/` source + config (excluding `node_modules/`, `dist/`, binary images): **~4,550 lines** across 39 text files (line counts from `wc -l`, which omits a trailing line without `\n`).

```text
frontend/
├── .oxlintrc.json                               # 8 lines (react + oxc plugins, minimal rules)
├── index.html                                   # 13 lines (title literally "frontend", default favicon)
├── package.json                                 # 29 lines (no test scripts/deps)
├── vite.config.js                               # 9 lines (react() + tailwindcss() only)
├── public/
│   ├── _redirects                               # "/* /index.html 200" (Netlify SPA routing)
│   ├── favicon.svg                              # 9.3 KB (default Vite icon)
│   └── icons.svg                                # 4.9 KB (UNUSED starter asset)
├── dist/assets/ (last built output, commit a91f022)
│   ├── index-DgkSg4vX.js                        # 700 KiB raw / 206,829 B (~202 KiB) gzip (single chunk!)
│   ├── index-DIGRNuin.css                       # 18 KiB raw / 4,365 B gzip
│   └── *.png                                    # 15 bundled team logos (~2.0 MB total)
└── src/
    ├── App.css                                  # 184 lines (UNUSED Vite starter CSS — 0 imports)
    ├── App.jsx                                  # 36 lines (BrowserRouter + 10 routes, no *, no ErrorBoundary, no lazy)
    ├── index.css                                # 1 line ("@import \"tailwindcss\";" only)
    ├── main.jsx                                 # 10 lines (StrictMode + App)
    ├── assets/
    │   ├── hero.png                             # 13 KB (UNUSED starter asset)
    │   ├── react.svg                            # 4.0 KB (UNUSED starter asset)
    │   ├── vite.svg                             # 8.5 KB (UNUSED starter asset)
    │   └── team-logos/                          # 15 PNGs totaling ~2.0 MB (see §1.5)
    ├── services/
    │   └── api.js                               # 27 lines (Axios instance + parseTotalCount)
    ├── utils/
    │   ├── errors.js                            # 69 lines (cancel/error helpers, formatStat, formatNumber, validators, row key)
    │   └── teamLogos.js                         # 38 lines (static import map — "Pune Warriors India" key bug!)
    ├── components/                              # Flat directory — 18 files
    │   ├── ErrorBanner.jsx                      # 18 lines (no role="alert")
    │   ├── Layout.jsx                           # 23 lines (flex shell, p-8 on all viewports)
    │   ├── Navbar.jsx                           # 10 lines (hardcoded "IPL Analytics Dashboard")
    │   ├── OrangeCapTable.jsx                   # 117 lines (GET /analytics/orange-cap, no overflow-x-auto)
    │   ├── Pagination.jsx                       # 79 lines (25/50/100, no <nav>, compact mobile buttons)
    │   ├── PlayerSearch.jsx                     # 124 lines (re-open & stale-ID bugs, no ARIA combobox)
    │   ├── PlayerTable.jsx                      # 53 lines (<tr onClick>, no <Link>, has overflow-x-auto)
    │   ├── PurpleCapTable.jsx                   # 117 lines (GET /analytics/purple-cap, no overflow-x-auto)
    │   ├── SearchBar.jsx                        # 13 lines (no label/aria-label/id/name)
    │   ├── Sidebar.jsx                          # 84 lines (permanent w-64, no <NavLink> active state, <h1> logo)
    │   ├── StatsCard.jsx                        # 16 lines (uses formatStat without commas)
    │   ├── TeamSearch.jsx                       # 113 lines (re-open & stale-ID bugs, no ARIA combobox)
    │   ├── TeamTable.jsx                        # 70 lines (<tr onClick>, no <Link>, has logo fallback)
    │   ├── TopBattersChart.jsx                  # 140 lines (mt-10, <Bar> missing fill → pitch-black!)
    │   ├── TopBattersTable.jsx                  # 145 lines (uses formatNumber, no overflow-x-auto)
    │   ├── TopBowlersTable.jsx                  # 128 lines (mt-10 causes 40px offset, no overflow-x-auto)
    │   ├── TopTeamsTable.jsx                    # 152 lines (has logo fallback, no overflow-x-auto)
    │   └── TopVenuesTable.jsx                   # 0 bytes (EMPTY STUB — 0 imports)
    └── pages/                                   # Flat directory — 10 files
        ├── Analytics.jsx                        # 47 lines
        ├── Dashboard.jsx                        # 97 lines
        ├── MatchScorecard.jsx                   # 247 lines (no overflow-x-auto, header/cell alignment bug)
        ├── Matches.jsx                          # 213 lines (outline-none, inline error banner, <div onClick>)
        ├── PlayerComparison.jsx                 # 192 lines (redundant mount useEffect, no overflow-x-auto)
        ├── PlayerProfile.jsx                    # 932 lines (monolith, nested Batting Breakdown grid bug!)
        ├── Players.jsx                          # 197 lines (inline error banner, generic error string)
        ├── TeamComparison.jsx                   # 214 lines (raw <img> no fallback, gap-12 unstacked on mobile)
        ├── TeamProfile.jsx                      # 471 lines (raw <img> no fallback, no overflow-x-auto, hides no_results)
        └── Teams.jsx                            # 112 lines (client-side filter over 15 teams)
```

*Note:* A stray 0-byte file `backend/PlayerProfile.jsx` also exists outside `frontend/` (leave untouched in frontend PRs to keep backend diffs empty).

### 1.2 Dependencies & Scripts (`frontend/package.json`)

- **Runtime:** `react@^19.2.8`, `react-dom@^19.2.8`, `react-router-dom@^7.18.2`, `axios@^1.19.0`, `recharts@^3.10.1`, `lucide-react@^1.28.0`, `tailwindcss@^4.3.3`, `@tailwindcss/vite@^4.3.3`.
- **Dev:** `vite@^8.2.0` (uses **Rolldown** bundler internally, not legacy Rollup), `@vitejs/plugin-react@^6.0.4`, `oxlint@^1.75.0`, `@types/react@^19.2.17`, `@types/react-dom@^19.2.3`.
- **Scripts:** `dev`, `build`, `lint`, `preview`. **No `test` script, no Vitest, no Playwright, no axe-core, no Prettier/ESLint, no TypeScript.**

### 1.3 Existing Routes (`frontend/src/App.jsx`)

| Route Path | Page Component | Nav Label in `Sidebar.jsx` | Notes |
| --- | --- | --- | --- |
| `/` | `Dashboard` | Dashboard | Executive overview + 6 KPIs + 3 Top-10 tables |
| `/players` | `Players` | Players | Server-side paginated directory (`skip`, `limit`, `q`, `sort`) |
| `/players/:playerId` | `PlayerProfile` | *(via row click)* | 6 parallel API calls; **raw `playerId` not URL-encoded** |
| `/compare` | `PlayerComparison` | Compare Players | Note path is `/compare`, NOT `/player-comparison` |
| `/teams` | `Teams` | Teams | Client-side filtered list of 15 canonical teams |
| `/teams/:teamName` | `TeamProfile` | *(via row click)* | 4 parallel API calls; `encodeURIComponent(teamName)` used |
| `/team-comparison` | `TeamComparison` | Team Comparison | Head-to-head comparison via `/teams/compare` |
| `/matches` | `Matches` | Matches | Server-side paginated list (`skip`, `limit`, `q`) |
| `/matches/:matchId` | `MatchScorecard` | *(via card click)* | Single API call; **raw `matchId` not URL-encoded** |
| `/analytics` | `Analytics` | Analytics | Duplicates Dashboard tables + Orange/Purple Cap + `TopBattersChart` |
| `*` *(missing)* | *None* | — | Renders **blank `<main>`** inside shell |

### 1.4 Live-Verified Current UI Defects Summary (from Phase 2 Step 2.1 Audit)

1. **Mobile `390×844` broken:** Permanent `w-64` (`256px`) sidebar + `p-8` (`64px`) leaves `70px` for `<main>`. Because `index.css` sets no `html, body` dark background, overflow pushes white headings onto a stark `#ffffff` background stripe.
2. **`PlayerProfile.jsx:344-458` nested grid bug:** "Batting Breakdown" `<div className="mt-10">` sits **inside** the "Career Milestones" 3-column CSS grid, squeezing 6 cards into 1/3 width at `1440px` and clipping `"16.75%"` at `768px`.
3. **`TopBattersChart.jsx:132` pitch-black bars:** `<Bar dataKey="runs" />` has no `fill` color, no `CartesianGrid`, no dark `Tooltip`, and low-contrast axis ticks.
4. **10 tables across 8 files lack `overflow-x-auto`:** `TopBattersTable`, `TopBowlersTable`, `OrangeCapTable`, `PurpleCapTable`, `TopTeamsTable`, `PlayerComparison`, `MatchScorecard` (2), `TeamProfile` (2). Even `PlayerProfile`'s 4 bottom tables (which *do* have `overflow-x-auto`) crush columns at `768px`/`1024px` because cells lack horizontal padding and numeric `whitespace-nowrap`.
5. **`TopBowlersTable` & `TopBattersChart` hardcode `mt-10`:** Pushes `Top 10 Bowlers` `40px` lower than `Top 10 Batters` inside 2-column grids on `Dashboard` and `Analytics`.
6. **`PlayerSearch` / `TeamSearch` two bugs:** (a) Selecting an option calls `setQuery(name)`, re-triggering `useEffect([query])` 300ms later and **re-opening the dropdown** over the results card (verified live on `/team-comparison`); (b) Editing/clearing text after selecting **never calls `onSelect("")`**, leaving a stale `player_id`/`team_name` in parent state.
7. **Team logo defects:** `"Pune Warriors India"` key in `teamLogos.js:33` misses DB canonical `"Pune Warriors"`; `TeamProfile` and `TeamComparison` lack fallback badges; `mi.png` has a baked-in fake gray/white transparency checkerboard; 7 logos are opaque non-transparent RGB boxes; total PNG payload is ~`2.0 MB`.
8. **Accessibility & semantics:** `<tr onClick>` / `<div onClick>` without `<Link>`, no active `<NavLink>` state, `<h1>` used for brand in sidebar, static `Navbar`, `<title>frontend</title>`, `Matches.jsx:130` `outline-none` without replacement focus ring, missing `id`/`name`/`aria-label` on inputs/`<select>`, `ErrorBanner` lacks `role="alert"`, missing `<th scope="col">`, compact pagination buttons on mobile.
9. **Mixed palette/formatting:** Pages use `bg-slate-800/900/950`, analytics components use `bg-gray-900` (and omit `text-white` on populated root divs); `TopBattersTable` uses commas (`9,336`) while `StatsCard`, `OrangeCapTable`, `PlayerProfile`, `TeamProfile`, `PlayerComparison` do not (`9336`, `295732`); `Players`/`Matches` use `"—"` while `Teams`/`formatStat` use `"–"`.

### 1.5 Team Logo Asset Audit (`frontend/src/assets/team-logos/`)

| File | Size | Dimensions & Color Mode | Visual Issue on Dark/Light Surfaces |
| --- | --- | --- | --- |
| `rcb.png` | `489K` | `1000×1320` RGB (no alpha) | Huge file, portrait aspect, opaque white box |
| `dc_old.png` | `260K` | `1000×1000` RGB (no alpha) | Huge file, opaque white box |
| `kkr.png` | `250K` | `377×530` RGB (no alpha) | Huge file, narrow portrait, opaque white box |
| `mi.png` | `138K` | `400×400` RGB (no alpha) | **Baked-in fake Photoshop transparency checkerboard** |
| `gt.png` | `134K` | `554×554` RGB (no alpha) | Opaque white box |
| `pbks.png` | `128K` | `1024×768` colormap | Transparent, oversized, landscape |
| `ktk.png` | `125K` | `515×388` RGB (no alpha) | Landscape, opaque white box |
| `rps.png` | `122K` | `500×500` RGBA | Transparent, very wide artwork |
| `lsg.png` | `85K` | `381×390` RGB (no alpha) | Opaque white box |
| `rr.png` | `80K` | `1280×2003` colormap | Transparent, tall/thin, dark magenta low contrast on dark |
| `pwi.png` | `82K` | `413×241` RGBA | **Never rendered** (key mismatch in `teamLogos.js:33`) |
| `gl.png` | `64K` | `217×283` RGBA | Transparent |
| `csk.png` | `22K` | `447×447` colormap | Opaque white box visually |
| `srh.png` | `22K` | `320×320` colormap | Transparent, wide artwork |
| `dc.png` | `15K` | `320×320` colormap | Transparent |

---

## 2. Current API Contracts & Data-Fetching Patterns

### 2.1 Backend Configuration (`backend/app/main.py`)

- **CORS:** `allow_origins=["http://localhost:5173", "http://localhost:5174", "https://cricketiq-ai.netlify.app"]`, `allow_credentials=True`, `allow_methods=["*"]`, `allow_headers=["*"]`, `expose_headers=["X-Total-Count"]`.
  - **Note:** Preview URLs (e.g. Netlify deploy previews `https://deploy-preview-*.netlify.app`) are **not** in `allow_origins` — local/branch verification must target an allowed origin or use mocked responses.
- **Error middleware:** `ErrorHandlingMiddleware` wraps routes *inside* `CORSMiddleware` so sanitized `500 {"detail": "Internal server error"}` and `503` connectivity errors still carry CORS headers.
- **Total backend endpoints:** `47` routes across 15 routers, all with explicit Pydantic v2 `response_model`.

### 2.2 Complete Map of Endpoints Currently Consumed by the Frontend

| Method & Path | Params & Validation Bounds | Response Schema (Exact Fields & Nullability) | Headers / Errors | Frontend Consumer(s) |
| --- | --- | --- | --- | --- |
| `GET /analytics/dashboard` | None | `DashboardResponse`: `matches: int`, `players: int`, `teams: int`, `venues: int`, `deliveries: int`, `wickets: int` | `500`/`503` | `Dashboard.jsx` |
| `GET /analytics/top-batters` | `limit: int = 10` (`1..50`) | `list[TopBatterResponse]`: `player_id: str`, `batter: str`, `runs: int\|None`, `balls_faced: int\|None`, `fours: int\|None`, `sixes: int\|None`, `strike_rate: float\|None` | Ordered `runs DESC, player_id` | `TopBattersTable.jsx`, `TopBattersChart.jsx` (`limit` 5/10/20) |
| `GET /analytics/top-bowlers` | None (fixed `LIMIT 10`) | `list[TopBowlerResponse]`: `player_id: str`, `bowler: str`, `wickets: int`, `matches: int` | Ordered `wickets DESC, player_name ASC, player_id ASC` | `TopBowlersTable.jsx` |
| `GET /analytics/top-teams` | None (fixed `LIMIT 10`) | `list[TopTeamResponse]`: `team: str`, `wins: int` | Ordered `wins DESC, canonical_name ASC` | `TopTeamsTable.jsx` |
| `GET /analytics/orange-cap` | None (fixed `LIMIT 10`, **ALL-TIME**) | `list[OrangeCapResponse]`: `player_id: str`, `batter: str`, `runs: int\|None` | Ordered `runs DESC, player_id ASC` | `OrangeCapTable.jsx` |
| `GET /analytics/purple-cap` | None (fixed `LIMIT 10`, **ALL-TIME**) | `list[PurpleCapResponse]`: `player_id: str`, `bowler: str`, `wickets: int` | Same query as `top-bowlers` | `PurpleCapTable.jsx` |
| `GET /players` | `skip: 0..1e6`, `limit: 50` (`1..500`), `q?: 1..100 \S`, `sort: "asc"\|"desc"` | `list[PlayerResponse]`: `player_id: str`, `player_name: str` | **`X-Total-Count`** header; literal `%`/`_`/`\` substring search; `match_squads` eligible only | `Players.jsx` |
| `GET /players/search` | `q: 1..100 \S` (required) | `list[PlayerResponse]` (max `10` rows) | `422` on blank; `match_squads` eligible only; SQL `ILIKE` | `PlayerSearch.jsx` |
| `GET /players/{player_id}/career` | `player_id: 1..64 \S` | `PlayerCareerResponse`: `player_id: str`, `player_name: str\|None`, `matches`, `innings`, `not_outs`, `runs`, `balls_faced`, `highest_score`, `hundreds`, `fifties`, `thirties`, `ducks`, `fours`, `sixes`, `dot_balls`, `singles`, `doubles`, `triples` (`int\|None`), `average`, `strike_rate`, `boundary_percentage`, `balls_per_boundary` (`float\|None`) | `404` (`"No statistics for this player"`), `422` | `PlayerProfile.jsx` |
| `GET /players/{player_id}/recent-innings` | `player_id: 1..64 \S` | `list[RecentInningResponse]` (max `10`): `season: str\|None`, `opponent: str\|None`, `runs: int\|None`, `balls_faced: int\|None`, `strike_rate: float\|None`, `out: bool\|None` | `404` (`"Player not found"`), `200 []` if valid w/o data | `PlayerProfile.jsx` |
| `GET /players/{player_id}/career-progression` | `player_id: 1..64 \S` | `list[CareerProgressionEntry]`: `match_id: int`, `season: str\|None`, `runs: int\|None` | Ordered `match_date, match_id`; `404` | `PlayerProfile.jsx` |
| `GET /players/{player_id}/opponents` | `player_id: 1..64 \S` | `list[PlayerOpponentStatResponse]`: `opponent: str\|None`, `innings: int`, `runs: int\|None`, `average: float\|None`, `strike_rate: float\|None` | Ordered `runs DESC, opponent ASC`; `404` | `PlayerProfile.jsx` |
| `GET /players/{player_id}/season-stats` | `player_id: 1..64 \S` | `list[PlayerSeasonStatResponse]`: `season: str\|None`, `innings: int`, `runs: int\|None`, `highest_score: int\|None`, `average: float\|None`, `strike_rate: float\|None`, `hundreds: int`, `fifties: int` | Ordered `season DESC`; `404` | `PlayerProfile.jsx` |
| `GET /players/{player_id}/venues` | `player_id: 1..64 \S` | `list[PlayerVenueStatResponse]`: `venue: str\|None`, `innings: int`, `runs: int\|None`, `highest_score: int\|None`, `average: float\|None`, `strike_rate: float\|None` | Ordered `runs DESC, venue ASC`; `404` | `PlayerProfile.jsx` |
| `GET /player-comparison` | `player1`, `player2`: `1..64 \S` | `list[PlayerStatsProfileResponse]`: `player_id: str`, `player_name: str`, `runs`, `balls_faced`, `fours`, `sixes` (`int\|None`), `strike_rate: float\|None` | Preserves requested `[player1, player2]` order; `404` if either missing; same-player allowed | `PlayerComparison.jsx` |
| `GET /teams` | None | `list[TeamResponse]`: `team_id: int`, `team_name: str` | Canonical names only (`MIN(team_id)`); `ORDER BY canonical_name` | `Teams.jsx` |
| `GET /teams/search` | `q: 1..100 \S` (required) | `list[TeamSearchResponse]`: `team_name: str` (max `10`) | Canonical names only | `TeamSearch.jsx` |
| `GET /teams/compare` | `team1`, `team2`: `1..100 \S` | `TeamComparisonResponse`: `matches: int`, `team1_wins: int`, `team2_wins: int` | Returns `200` zeros for unknown teams | `TeamComparison.jsx` |
| `GET /teams/{team_name}` | `team_name: 1..100 \S` | `TeamProfileResponse`: `team_name: str`, `matches: int`, `wins: int`, `win_percentage: float\|None`, `no_results: int`, `highest_score: int\|None`, `lowest_score: int\|None` | `404` (`"Team not found"`) | `TeamProfile.jsx` |
| `GET /teams/{team_name}/stats` | `team_name: 1..100 \S` | `list[TeamBatterStatResponse]` (max `5`): `player_id: str`, `batter: str`, `runs: int` | `404`; `200 []` if no data | `TeamProfile.jsx` |
| `GET /teams/{team_name}/bowlers` | `team_name: 1..100 \S` | `list[TeamBowlerStatResponse]` (max `5`): `player_id: str`, `bowler: str`, `wickets: int` | `404`; `200 []` if no data | `TeamProfile.jsx` |
| `GET /teams/{team_name}/recent-form` | `team_name: 1..100 \S` | `list[TeamRecentFormEntry]` (max `5`): `season: str\|None`, `opponent: str`, `result: "W"\|"NR"\|"L"` | Ordered `match_date DESC, match_id DESC`; `404` | `TeamProfile.jsx` |
| `GET /matches` | `skip: 0..1e6`, `limit: 50` (`1..200`), `q?: 1..100 \S`, `season?: ^\d{4}(/\d{2})?$`, `team?: 1..100 \S`, `venue?: 1..200 \S` | `list[MatchResponse]`: `match_id: int`, `team_1: str`, `team_2: str`, `venue: str\|None`, `city: str\|None`, `season: str\|None`, `toss_winner: str\|None`, `toss_decision: str\|None`, `match_winner: str\|None` | **`X-Total-Count`**; `ORDER BY match_id ASC` (**oldest 2007/08 first!**); **no `match_date` or `sort` param** | `Matches.jsx` *(only sends `skip`, `limit`, `q`)* |
| `GET /matches/{match_id}/scorecard` | `match_id: 1..2147483647` | `ScorecardResponse`: `match` (`match_id`, `team_1`, `team_2`, `venue`, `city`, `season`, `toss_winner`, `toss_decision`, `match_winner`, **`match_date`**), `innings[]` (`batting_team`, `innings_number`, `runs`, `overs: str`, `wickets`, `super_over: bool`), `batting[]` (`innings_number`, `player_id: str\|None`, `batter`, `runs`, `balls`), `wickets[]` (`innings_number`, `batter_out_id: str\|None`, `batter_out`, `bowler_id: str\|None`, `bowler`, `kind_of_wicket`) | `404` (`"Match not found"`), `422` | `MatchScorecard.jsx` |

*(Count: **24** of 47 backend endpoints are currently consumed by the frontend.)*

### 2.3 Notable Existing Backend Endpoints NOT Yet Consumed by Frontend

These exist and are tested in Phase 1, **but are not wired into the UI today** (relevant for Stitch mapping in §4):
- `GET /venue-analytics/top-venues` → `list[{venue: str | None, matches: int}]` (top 10 by match count only)
- `GET /players/{player_id}/vs-bowler?bowler=...` → `{bowler_id, bowler, balls, runs, fours, sixes, dismissals, average, strike_rate}` (returns `409` on ambiguous bowler name!)
- `GET /teams/{team_name}/records` → `{highest_successful_chase: int | None}`
- `GET /match-squads/{match_id}` → `list[{match_id, team_name, player_id, player_name}]`
- `GET /player-of-match/{match_id}` → `list[{match_id, player_id, player_name}]` (supports joint awards)
- `GET /powerplays/{match_id}` → `list[{powerplay_id, match_id, innings_number, from_over, to_over, powerplay_type}]` (over ranges only — **not** powerplay runs/wickets/RR!)
- `GET /extras-breakdown/{match_id}` → `list[{extra_id, match_id, innings_number, over_number, ball_number, extra_type, runs}]` (ball-level rows — frontend would have to aggregate `w`/`lb`/`b`/`nb`/`p` per innings)
- `GET /players/{player_id}/profile`, `GET /player/{player_id}`, `GET /players/{player_id}`, `GET /players/search/{name}`, `GET /matches/{match_id}`, `GET /venues`, `GET /venues/{venue_id}`, `GET /deliveries`, `GET /wickets`, plus global list endpoints (`/match-squads`, `/extras-breakdown`, `/player-of-match`, `/powerplays`, `/`).

### 2.4 Current Frontend Data-Fetching Patterns & Inconsistencies

- **Per-component `useEffect` + `AbortController` + `let active = true`:** Duplicated across 5 analytics components, `PlayerProfile` (6×), `TeamProfile` (4×), `Dashboard`, `Teams`, `MatchScorecard`, `Players`, `Matches`, `PlayerSearch`, `TeamSearch`.
- **Imperative `controllerRef` + `lastRequestRef`:** Used in `PlayerComparison` and `TeamComparison` so `Retry` replays the **exact last submitted params**, not edited form inputs.
- **No caching, no shared hook, no Axios timeout** (note: Render free-tier cold start takes ~30–60s, so a short timeout would cause false failures!).
- **Inconsistent error handling:** `Dashboard`, `Teams`, `PlayerProfile`, `TeamProfile`, `MatchScorecard`, comparisons, and analytics components use `getApiErrorMessage` + `isCanceledError` + `<ErrorBanner>`. By contrast, `Players.jsx` and `Matches.jsx` bypass both utilities and hardcode inline error JSX + generic `"Failed to load ..."` messages.
- **Inconsistent payload validation:** `Players`, `Matches`, `Teams`, `PlayerSearch`, `TeamSearch` validate key fields; analytics tables, `PlayerProfile`, and `TeamProfile` only check `isObjectArray(res.data)` / `isPlainObject(res.data)` (which accepts `[{}]`).
- **Missing `X-Total-Count` safety:** `Players` and `Matches` strictly fail into error state if `parseTotalCount(headers)` returns `null` (never fabricate totals!).

---

## 3. Mapping of All 10 Stitch Page Designs to Existing React Pages

All Stitch artifacts live in `docs/design/stitch/`. There are **18 screen directories** covering **10 unique page designs** plus `cricketiq_intelligence_studio_design_system.md` (8 KB).

| # | Existing Route & React Page | Stitch Folder(s) | Variants Available | File Size Notes |
| --- | --- | --- | --- | --- |
| 1 | `/` → `Dashboard.jsx` | `cricketiq_intelligence_studio_{light,dark}_{1440px,1024px,768px,390px}` | **8** (Light & Dark × 4 widths) | `1.5M–2.0M` each (**contains ~1.1 MB base64 AI-generated images!**) |
| 2 | `/analytics` → `Analytics.jsx` | `ipl_analytics_desktop_light_1440px` | **1** (Light `1440px` only) | `452K` |
| 3 | `/players` → `Players.jsx` | `explore_players_desktop_light_1440px`, `explore_players_desktop_dark_1440px`, `explore_players_mobile_390px` | **3** (Light/Dark `1440px`, Light `390px`) | `216K–232K` |
| 4 | `/players/:playerId` → `PlayerProfile.jsx` | `player_profile_virat_kohli_desktop_light_1440px` | **1** (Light `1440px` only) | `312K` |
| 5 | `/teams` → `Teams.jsx` | `explore_ipl_teams_desktop_light_1440px` | **1** (Light `1440px` only) | `292K` |
| 6 | `/teams/:teamName` → `TeamProfile.jsx` | `team_profile_royal_challengers_bengaluru_desktop_light_1440px` | **1** (Light `1440px` only) | `312K` |
| 7 | `/matches` → `Matches.jsx` | `explore_ipl_matches_desktop_light_1440px` | **1** (Light `1440px` only) | `496K` |
| 8 | `/matches/:matchId` → `MatchScorecard.jsx` | `match_scorecard_rcb_vs_mi_desktop_light_1440px` | **1** (Light `1440px` only) | `356K` |
| 9 | `/compare` → `PlayerComparison.jsx` | `player_comparison_desktop_light_1440px` | **1** (Light `1440px` only) | `308K` |
| 10 | `/team-comparison` → `TeamComparison.jsx` | `team_comparison_desktop_light_1440px` | **1** (Light `1440px` only) | `420K` |

### Critical Structural Findings Inside Stitch Artifacts
1. **Static single-viewport HTML exports:** `grep` for responsive Tailwind prefixes (`sm:`, `md:`, `lg:`, `xl:`, `2xl:`) in `cricketiq_intelligence_studio_light_1440px/code.html` returned **0 matches**. Every Stitch HTML is a fixed-width snapshot — responsive behavior must be re-authored cleanly in React/Tailwind v4.
2. **Dark-mode coverage gap:** `ipl_analytics_desktop_light_1440px/code.html` has **0 `dark:` utility classes** (same gap applies to the light-only subpage exports). Only `Dashboard` (all 4 widths) and `Players` (`1440px`) provide dark-mode references.
3. **Missing sticker-sheet directory:** `cricketiq_intelligence_studio_design_system.md` references `@components/button.html`, `@components/card.html`, and `@components/tabs.html`, **but `docs/design/stitch/components/` does not exist** in the repository.
4. **Embedded AI-generated base64 images (do NOT copy):** `cricketiq_intelligence_studio_{light,dark}_*/code.html` embed huge base64 JPEGs signed with Google C2PA SynthID metadata. Visually inspecting `light_1440px/screen.png`, the "Virat Kohli" portrait wears a **red/gold jersey reading "IXCSH"** (not RCB), and Yuzvendra Chahal wears an **India BYJU'S** jersey. By contrast, the `768px` and `390px` variants replace photos with crisp **monogram badges (`VK #18`, `YC #03`)** — use monogram badges (without unverified jersey numbers!).
5. **Tailwind v3 CDN + Material Symbols dependency:** Stitch HTML loads `cdn.tailwindcss.com?plugins=forms,container-queries` and `Material Symbols Outlined` via Google Fonts. Our React app uses **Tailwind CSS 4.3.3** (`@tailwindcss/vite`) and already bundles **`lucide-react@^1.28.0`**. Map icons to `lucide-react` — do not add Material Symbols.
6. **Hardcoded design-state preview bar:** `explore_players_*` renders `STATE: Directory | Loading | Empty | Error` buttons directly in the toolbar — this is a Stitch visual-spec artifact, **not** a production control.
7. **Missing system screens in Stitch:** No Stitch mockup exists for **404 Not Found**, **ErrorBoundary fallback**, **Loading skeletons**, **Empty states**, **Error retry banners**, or **open Combobox dropdowns** on comparison pages.

---

## 4. Supported vs. Unsupported Mockup Features, Metrics & Discrepancies

**Key Legend:**
- **Supported (Live):** Returned today by the endpoint already consumed on that page.
- **Unused API:** Returned today by a Phase 1 backend endpoint *not* yet fetched on that page (either extra calls/N+1 or new feature wiring — needs explicit Phase 2 scope approval).
- **Unsupported:** **Not** returned by any existing backend endpoint; requires backend/SQL/migration work (out of scope for Phase 2).
- **Fabricated/Wrong:** Illustrative numbers/labels in Stitch that contradict actual DB data.

### 4.1 Dashboard (`/`)

| Stitch Element | Status | Exact Reality / Evidence |
| --- | --- | --- |
| 6 KPI cards (`1,243`, `809`, `15`, `42`, `295,732`, `14,655`) | **Supported (Live)** | Exact match to `GET /analytics/dashboard` |
| Hero banner ("Cricket. Beyond the Scorecard.") + CTAs (`Leaderboards` → `/analytics`, `Franchise Index` → `/teams`) | **Supported (Live)** | Pure UI copy & links; **replace embedded base64 stadium photo with CSS/SVG pitch geometry** |
| Featured #1 Batter & #1 Bowler cards — Name, Runs (`top-batters[0]`), Wickets (`top-bowlers[0]`), Bowler Matches | **Supported (Live)** | Wait: `top-batters` gives `runs`, `balls_faced`, `fours`, `sixes`, `strike_rate` (NO `matches`, NO `average`, NO `100/50`) |
| Featured Batter `MAT`, `AVG`, `100/50`, franchise pip (`RCB`), portrait photo | **Unsupported / Unused** | `top-batters` lacks `matches`, `average`, `hundreds`, `fifties`, and `team`. *(Could fetch `/players/{id}/career` for #1 only, but still lacks current franchise and portraits!)* |
| Featured Bowler `ECON`, `AVG`, `BEST`, franchise pip (`RR`), portrait photo | **Unsupported** | **No bowling career stats endpoint** exists (`economy`, `bowling avg`, `best figures`, `franchise`). |
| Top 10 Batters leaderboard bars (relative to #1) + `Runs`, `SR` | **Supported (Live)** | Plus `Balls`, `4s`, `6s` (Stitch dropped `Balls`/`4s`/`6s` and added unsupported `MAT`, `AVG`, `100/50`, team pip!) |
| Top 10 Bowlers leaderboard bars + `Wickets`, `Matches` | **Supported (Live)** | Stitch adds unsupported `ECON`, `AVG`, `BEST`, team pip |
| Top Teams Leaderboard — Team name, `Wins`, relative bar | **Supported (Live)** | `GET /analytics/top-teams` returns **top 10 `{team, wins}`** (Stitch shows 6 ranked by `Win %` with `5 Titles`, `W-L`, `Win %` — **titles, W-L, and win % are NOT in `/analytics/top-teams`!**) |
| **Fabricated figures in Stitch:** Kohli `8,004`, Chahal `205`, CSK `138W-99L` | **Fabricated/Wrong** | Live DB verified: **Kohli `9,336`**, **Chahal `233`**, **MI `157` wins #1**, **CSK `148` wins #2**. |
| Theme toggle (`light`/`dark`) | **Supported (Frontend-only)** | Client-side preference in `localStorage` |

### 4.2 Analytics (`/analytics`)

| Stitch Element | Status | Exact Reality / Evidence |
| --- | --- | --- |
| `Matches` (`1,243`) & `Deliveries` (`295,732`) header KPIs | **Unused API** (via `/analytics/dashboard`) | Already available if fetched |
| `AVG 1ST INN` (`168.4`), `LEAGUE RPO` (`8.32`) | **Unsupported** | No endpoint |
| `Season-Wise Scoring Trends (2008–2026)` line chart + `200+ frequency` + `+22.9%` | **Unsupported** | No endpoint |
| `Batting Impact: Runs vs. Strike Rate` scatter plot (min 2,500 runs, boundary %, dot %) | **Unsupported** | `/analytics/top-batters` max `limit=50` and lacks `boundary_percentage`/`dot_balls` |
| `Bowling Efficiency: Wickets & Economy` + `Pace vs Spin Wickets` + `Dot Ball %` | **Unsupported** | No economy / bowling-style (pace/spin) / dot-ball endpoint (bowling style isn't even in DB schema!) |
| `Phase Performance Comparison` (Powerplay / Middle / Death RR, boundary %, dot %, wkts/inn) | **Unsupported** | No endpoint |
| `Toss & Match Outcome Analysis` | **Unsupported** | No endpoint |
| `Venue-Wise Scoring & Performance` (`Avg 1st/2nd Inn`, `Chasing Win %`, `Highest Total`, `Pace/Spin Wkts`) | **Mostly Unsupported** | `/venue-analytics/top-venues` returns **only `{venue, matches}`** (top 10) |
| **Existing UI charts/tables missing in Stitch Analytics:** `Top 10 Batters`, `Top 10 Bowlers`, `Orange Cap`, `Purple Cap`, `Top Teams`, `Top Run Scorers` bar chart | **Must Preserve!** | Stitch completely redesigned `/analytics` as a *Phase 3 analytics suite*. Phase 2 must retain all 6 existing analytics widgets! |

### 4.3 Players (`/players`)

| Stitch Element | Status | Exact Reality / Evidence |
| --- | --- | --- |
| Total Players (`809`), search input, `A–Z`/`Z–A` sort, `25/50/100` per page, pagination | **Supported (Live)** | Exact match to `GET /players` + `X-Total-Count` |
| Card grid (`AV` monogram + `player_name` + arrow) | **Supported (Live)** | Note: Stitch omits visible `player_id` (still used in `/players/:playerId` route; decide whether to show subtle monospace ID or tooltip) |
| `STATE: Directory / Loading / Empty / Error` toolbar buttons | **Design Artifact Only** | Do NOT ship these buttons in production! Implement the 4 real states instead |

### 4.4 Player Profile (`/players/:playerId`)

| Stitch Element | Status | Exact Reality / Evidence |
| --- | --- | --- |
| Back link, breadcrumb, player monogram (`VK` — drop jersey `#18`!), Name | **Supported (Live)** | Guard nullable `career.player_name` with `formatStat` |
| Current franchise pill (`Royal Challengers Bengaluru`) | **Unsupported** | `PlayerCareerResponse` has no team/franchise |
| `Discipline View: Batting / Bowling / Fielding` tabs | **Unsupported** | Only batting career stats exist |
| KPIs: `Runs`, `Matches`, `Innings`, `Average`, `Strike Rate`, `Highest Score`, `100s / 50s` | **Supported (Live)** | `innings` is already in `/career`! Note `highest_score` has **no `*` not-out flag** in backend |
| `Season-Wise Batting Performance` bar chart + table (`Innings`, `Runs`, `HS`, `Avg`, `SR`, `100s`, `50s`) | **Supported (Live)** | **Partially supported:** Stitch table adds `MAT` (not in `/season-stats`) and `4S / 6S` (not in `/season-stats`) and `*` on `HS` |
| `Recent Innings` (runs, balls, SR, opponent, `out` → `*`) | **Supported (Live)** | Stitch shows `Last 5` with `4s`/`6s` and clickable match link (`↗`). Actual `/recent-innings` returns **up to 10** and **omits `match_id`, `fours`, `sixes`**! |
| `Batter vs Bowler Matchup` (search + pills + `balls`, `runs`, `avg`, `sr`, `4s/6s`, `dismissals`) | **Unused API** (`GET /players/{id}/vs-bowler`) | **Partially supported:** `DOT %` and `Rotation %` (`Delivery Outcome Split` bar) are **NOT** in `VsBowlerResponse`! Also requires handling HTTP `409` ambiguous bowler name. *(New UI feature — defer to Phase 3 or approve explicitly!)* |
| **Existing UI sections OMITTED by Stitch:** `Career Milestones` (`thirties`, `ducks`, `fours`, `sixes`), `Batting Breakdown` (`dot_balls`, `singles`, `doubles`, `triples`, `boundary_percentage`, `balls_per_boundary`), `Career Runs Progression` line chart, `Opponent Statistics`, `Venue Statistics` | **Must Preserve!** | Re-skin them cleanly inside the Intelligence Studio design system |
| **Fabricated figures:** Kohli `8,004` runs, `973` peak (matches 2016 real), `38.67` avg | **Fabricated/Wrong** | Live DB: Kohli `9,336` runs, `40.42` avg |

### 4.5 Teams (`/teams`)

| Stitch Element | Status | Exact Reality / Evidence |
| --- | --- | --- |
| Total Franchises (`15`), cards linking to `/teams/:teamName`, monogram badges | **Supported (Live)** | `GET /teams` returns `{team_id, team_name}` only |
| `Active Franchises (10)` vs `Historical Franchises (5)` grouping | **Unsupported / Bug in Stitch** | No `is_active` flag in API. Worse, Stitch lists **`Delhi Daredevils`** (already merged into `Delhi Capitals` in backend `team_aliases`!), names **`Pune Warriors India`** (DB: `Pune Warriors`), and **omits `Kochi Tuskers Kerala`**! |
| Card metrics (`Matches`, `Wins`, `Losses`, `Win %`, progress bar) | **Not in `GET /teams`** | Requires either **15 parallel `/teams/{name}` calls (N+1 anti-pattern)** or a backend enhancement. Keep Phase 2 clean with directory cards (or confirm explicitly if 15 cached parallel calls are acceptable — *not recommended* without backend list enrichment). |
| Header `MATCHES 1,243` | **Unused API** (`/analytics/dashboard`) | Optional |

### 4.6 Team Profile (`/teams/:teamName`)

| Stitch Element | Status | Exact Reality / Evidence |
| --- | --- | --- |
| Back link, breadcrumb, logo badge, team name, `Matches`, `Wins`, `Losses` (`m - w - nr`), **`No Results`**, `Win %`, `Highest Score`, `Lowest Score` | **Supported (Live)** | **`no_results` is already returned!** Note `highest_score`/`lowest_score` are single ints (NO `/5` wickets, NO opponent/year, NO `200+ totals count`). Also `lowest_score` includes rain-abandoned NR innings (`2` for RCB, not `49`)! |
| `Active Franchise` pill, `Overview / Season Splits / Venue Splits` tabs | **Unsupported** | No season-wise or venue-wise team endpoint |
| `Batting First vs Chasing` win splits | **Unsupported** | No endpoint |
| `Season-Wise Performance` win % bar chart + table | **Unsupported** | No endpoint |
| `Head-to-Head Franchise Records` (9 opponent cards) | **Unsupported** | No bulk endpoint (would require 9–14 N+1 calls to `/teams/compare`) |
| **Existing UI sections OMITTED by Stitch:** `Recent Form` (`W`/`L`/`NR` + `season` + `opponent`), `Top Run Scorers` (top 5, `player_id`), `Top Wicket Takers` (top 5, `player_id`) | **Must Preserve!** | Re-skin using Intelligence Studio tokens & link player names |
| **Optional Unused API:** `GET /teams/{name}/records` (`highest_successful_chase`) | **Unused API** | Available if approved (defer if strictly zero new features) |

### 4.7 Matches (`/matches`)

| Stitch Element | Status | Exact Reality / Evidence |
| --- | --- | --- |
| Total Matches (`1,243`), search input, `25/50/100` per page, pagination, `team_1 vs team_2`, `season`, `venue`, `match_winner` | **Supported (Live)** | Exact match to `GET /matches` + `X-Total-Count` |
| **`match_date`** (`24 May 2026`), **`Super Over` / `Tie` / `No Result` badges**, **margin (`"won by 18 runs"`, `"won by 5 wickets"`)**, **`"Match abandoned due to rain"`** | **Unsupported** | **`MatchResponse` omits `match_date`, `super_over`, `win_margin`, `win_type`, and `result_description`!** (Only `match_winner` string exists — can derive a `"No Result"` badge *only* when `match_winner === "No Result"` or `null`, not `"Tie"` or `"Super Over"`!) |
| Newest-first ordering (`2026` → `2008`) | **Unsupported** | Backend hardcodes `ORDER BY match_id ASC` (`2007/08` first), **no `sort` param** |
| Header `VENUES 42` | **Unused API** (`/analytics/dashboard`) | Optional |

### 4.8 Match Scorecard (`/matches/:matchId`)

| Stitch Element | Status | Exact Reality / Evidence |
| --- | --- | --- |
| Back link, breadcrumb, Match Header (`team_1`, `team_2`, `venue`, `season`, `match_winner`) | **Supported (Live)** | **Plus already-returned unused fields in `ScorecardMatch`:** `city`, `match_date`, `toss_winner`, `toss_decision`! |
| Innings tabs (`1st Innings`, `2nd Innings`, `Super Over`), `runs/wickets (overs)`, `super_over` badge | **Supported (Live)** | All in `scorecard.innings[]`! |
| Batting table: `Batter` (`player_id` nullable → link if present), `Runs`, `Balls`, computed `SR` (`balls > 0 ? ...`) | **Supported (Live)** | **`DISMISSAL`, `4S`, `6S`, `DID NOT BAT`, `(c)`, `(wk)`, `Run Rate` are NOT in `ScorecardBattingEntry`!** (Dismissal is separate in `wickets[]`, not linked as formatted fielder/bowler string; run-out credits `bowler` column in raw records.) |
| `Fall of Wickets` (`wickets[]`: `batter_out`, `bowler`, `kind_of_wicket`) | **Partially Supported** | Missing fall-of-wicket **`score-wicket` (`81-1`)** and **`over` (`9.1 ov`)**! |
| `Player of the Match`, `Powerplay` overs, `Extras` total (`b`/`lb`/`w`/`nb`/`p`), `Playing XI` | **Unused API** *(partial)* | Available via **4 extra requests**: `/player-of-match/{id}` (no `"55* off 24"` text), `/powerplays/{id}` (**over ranges only**, NO powerplay score/RR/4s/6s/dot%!), `/extras-breakdown/{id}` (ball-level rows requiring client sum), `/match-squads/{id}` (NO `(c)`/`(wk)` tags!). `Match Officials` (umpires) has **no endpoint**. |
| `Mumbai Indians — Bowling` figure table (`O`, `M`, `R`, `W`, `ECON`) | **Unsupported** | **No match bowling figures endpoint!** |
| **Summary:** Stitch scorecard is **much richer** than `/matches/{id}/scorecard`. In Phase 2, keep single-request scorecard (optionally surfacing existing `city`/`match_date`/`toss_*` chips) and defer Bowling / Extras / Powerplays / PoM / Playing XI to Phase 3. | — | — |

### 4.9 Player Comparison (`/compare`)

| Stitch Element | Status | Exact Reality / Evidence |
| --- | --- | --- |
| Compact 2-player combobox selector + Swap (`⇄`) button (client-side swap!) | **Supported (Live)** | Preserves `/player-comparison` order |
| Mirrored comparison bars & table: `Runs`, `Balls`, `4s`, `6s`, `Strike Rate` | **Supported (Live)** | Exact fields of `GET /player-comparison` |
| `Discipline: Batting / Bowling / Fielding` tabs | **Unsupported** | Batting only |
| `Matches`, `Innings`, `Average`, `Highest Score`, `100s`, `50s`, `Boundary Share`, `Balls/Boundary`, `Dot Ball %`, `Season-Wise Runs Trajectory` | **Unused API** *(extra calls)* | Available *only* if calling `/players/{id}/career` + `/players/{id}/season-stats` for both players (**+4 extra requests** beyond `/player-comparison`). Decide explicitly whether Phase 2 stays strictly on `/player-comparison` (zero API expansion) or upgrades in Phase 3! |
| `2008–2026` span & `Matches`/`Innings` subtitle under selected player | **Unsupported** on `/players/search` | `/players/search` returns `{player_id, player_name}` only |
| **Fabricated figures:** Kohli `8,412` (contradicts Dashboard Stitch's own `8,004` and real DB `9,336`!) | **Fabricated/Wrong** | Never hardcode |

### 4.10 Team Comparison (`/team-comparison`)

| Stitch Element | Status | Exact Reality / Evidence |
| --- | --- | --- |
| 2-team combobox selector + Swap (`⇄`) button | **Supported (Live)** | Client-side swap |
| `Direct Head-to-Head`: `Matches` (`Total Encounters`), `Team 1 Wins`, `Team 2 Wins`, win distribution bar | **Supported (Live)** | Exact fields of `GET /teams/compare` (`Ties/Super Over` & `No Results` between two teams = `matches - t1_wins - t2_wins` *combined*, **cannot** split Ties vs NR separately!) |
| `Overall Franchise Career Comparison` (`Matches`, `Wins`, `Losses`, `Win %`, `No Results`, `Highest`, `Lowest`) | **Unused API** *(extra calls)* | Available via 2 parallel `GET /teams/{name}` calls (`highest_score`/`lowest_score` have no `/5` wickets) |
| `Season-Wise Win Percentage` chart, `Batting First vs Chasing`, `Recent Head-to-Head Match Results` (margins + dates) | **Unsupported** | No backend endpoints |

---

## 5. Design Tokens, Typography, Colors & Responsive Layout Requirements

### 5.1 Master Design Tokens (from `cricketiq_intelligence_studio_design_system.md`)

| Token Group | Light Mode | Dark Mode |
| --- | --- | --- |
| **Canvas / Background** | `#F9F9FF` | `#081425` |
| **Surface Lowest (cards / nav pill)** | `#FFFFFF` | `#040E1F` |
| **Surface Low** | `#F0F3FF` | `#111C2D` |
| **Surface Container** | `#E7EEFF` | `#152031` |
| **Surface High / Highest** | `#DEE8FF` / `#D8E3FB` | `#1F2A3C` / `#2A3548` |
| **Text Primary (`on-surface`)** | `#111C2D` | `#D8E3FB` |
| **Text Secondary (`on-surface-variant`)** | `#434656` | `#C3C5D8` |
| **Borders (`outline` / `outline-variant`)** | `#737687` / `#C3C5D8` | `#8D90A2` / `#434656` |
| **Primary Accent** | `#004BD3` (`container #1D63FF`) | `#B5C4FF` (`container #1D63FF`) |
| **Secondary / Telemetry Cyan** | `#006591` (`container #39B8FD`) | `#89CEFF` (`container #00A2E6`) |
| **Tertiary (Orange Cap / alert warm)** | `#9F3300` (`container #C94300`) | `#FFB59B` (`container #C94300`) |
| **Error** | `#BA1A1A` (`container #FFDAD6`) | `#FFB4AB` (`container #93000A`) |
| **IPL Team Identity Pips** *(mode-agnostic)* | CSK `#F9CD05`, MI `#004BA0`, RCB `#EC1C24`, KKR `#3A225D`, RR `#EA1A85`, SRH `#F26522`, GT `#1B2133`, DC `#0078BC`, PBKS `#ED1B24`, LSG `#0057E2` *(add subtle muted tokens for historical GL/RPS/PWI/KTK/Deccan)* | Same |

> **Missing semantic tokens in `design_system.md`:** Add explicit **`success`** (`Win` / `Not Out` — e.g. `#15803D` light / `#4ADE80` dark), **`neutral`** (`NR` / `Tie` — `#64748B` / `#94A3B8`), and **`purple-cap`** (`#7E22CE` light / `#C084FC` dark) tokens so status badges stay readable in both themes.

### 5.2 Typography, Radii, Spacing & Motion
- **Font Families:** `Manrope` (`700`, `800` — display & headlines), `Inter` (`400`, `500`, `600`, `700` — UI/body/labels), `Source Code Pro` (`500`, `600`, `700` — tabular stats & IDs; **mandatory `tabular-nums`**).
- **Font Scale:** `display-xl` `56px` / `32px` mobile, `display-lg` `40px` / `28px` mobile, `headline-lg` `32px`, `headline-md` `22px`, `headline-sm` `18px`, `title-md` `15px`, `body-lg` `16px`, `body-md` `14px`, `label-lg` `13px`, `label-sm` `12px`, `mono-lg` `26px`, `mono-md` `14px`, `mono-sm` `12px`.
- **Font Loading Decision:** Stitch uses Google Fonts `<link>`. Either self-host or load `Manrope`+`Inter`+`Source Code Pro` asynchronously with `display=swap` and `preconnect` + system fallbacks (note: self-hosting adds dev/bundle bytes, Google Fonts adds external dependency — flag in §10).
- **Radii:** `sm: 6px`, `DEFAULT: 8px`, `md: 10px`, `lg: 12px`, `xl: 16px`, `full: 9999px` (nav pill & badges).
- **Spacing:** `4 / 8 / 16 / 24 / 32px` gutters; `40px` section/page margin on desktop (`16px` mobile, `24px` tablet); max container **`1360px`**.
- **Motion:** `120ms ease-out` state transitions; `220ms cubic-bezier(0.2, 0, 0, 1)` surface enter; honor `prefers-reduced-motion`.

### 5.3 Tailwind CSS v4 Token Strategy (Critical Migration Note)
Stitch's `code.html` uses Tailwind v3 CDN with duplicated `light-*` / `dark-*` classes. In **Tailwind CSS 4.3.3**, define **single semantic CSS variables** with `:root` / `.dark` overrides and `@custom-variant dark`:

```css
/* Proposed frontend/src/index.css structure (illustrative — NOT written yet) */
@import "tailwindcss";
@custom-variant dark (&:where(.dark, .dark *));

:root {
  color-scheme: light;
  --ciq-canvas: #F9F9FF;
  --ciq-surface: #FFFFFF;
  --ciq-surface-low: #F0F3FF;
  --ciq-surface-container: #E7EEFF;
  --ciq-on-surface: #111C2D;
  --ciq-on-surface-variant: #434656;
  --ciq-outline-variant: #C3C5D8;
  --ciq-primary: #004BD3;
  /* ...all tokens... */
}
.dark {
  color-scheme: dark;
  --ciq-canvas: #081425;
  --ciq-surface: #040E1F;
  /* ...all dark overrides... */
}
@theme inline {
  --color-canvas: var(--ciq-canvas);
  --color-surface: var(--ciq-surface);
  --color-on-surface: var(--ciq-on-surface);
  --color-outline-variant: var(--ciq-outline-variant);
  --color-primary: var(--ciq-primary);
  /* ...maps directly to bg-surface, text-on-surface, border-outline-variant... */
}
```
This eliminates `bg-light-X dark:bg-dark-X` duplication on every element and automatically supports all 8 light-only Stitch subpages in dark mode!

### 5.4 Responsive Layout Requirements (`1440 / 1024 / 768 / 390`)
- **Shell Switch:** Stitch replaces the permanent left sidebar with a **floating horizontal top navigation pill bar** at `>= 1024px`, collapsing to a **top bar + inline dropdown/drawer** at `<= 768px` (hamburger `44×44px`).
- **`1024px` Tight-Fit Risk:** Inspecting `cricketiq_intelligence_studio_light_1024px/screen.png`, 7 links (`Dashboard`, `Players`, `Teams`, `Matches`, `Analytics`, `Player Comparison`, `Team Comparison`) + brand + `2008–2026` badge + theme toggle barely fit on one row. Shorten nav labels (`Compare Players` → `Players vs` or `H2H Players`? Better: keep clear labels `Players`, `Teams`, `Matches`, `Analytics`, **`Compare`**, **`Team H2H`** — or tighten padding `px-2.5` + hide the static `2008–2026` pill below `xl:`).
- **Mobile (`390px`) & Tablet (`768px`):** `min-h-dvh`, `px-4` mobile / `px-6` tablet / `px-10` desktop, `env(safe-area-inset-*)`, `min-w-0` on every flex/grid child, `overflow-x-auto` on tables (only short/numeric columns `whitespace-nowrap`), `min-h-11 min-w-11` (`44×44px`) touch targets, `0` horizontal document overflow.

---

## 6. Proposed Shared Components, Theme Architecture & PlayerProfile Decomposition

### 6.1 Folder Architecture (Incremental, No Over-Engineering)

```text
frontend/src/
├── app/         (App.jsx, routes.jsx — single source of truth for nav/titles/breadcrumbs)
├── components/
│   ├── layout/  (AppShell, TopNav, NavDrawer, Footer, PageHeader, Breadcrumbs, RouteErrorBoundary)
│   ├── ui/      (Card, StatCard, Badge, Button, TeamBadge, Skeleton, ErrorBanner,
│   │             EmptyState, ResponsiveTable, Pagination, SearchInput, Combobox, NotFoundView)
│   └── charts/  (ChartCard, ChartTooltip, chartTheme.js — reads live CSS vars for dark/light!)
├── features/
│   ├── dashboard/   (DashboardPage, HeroBanner, KpiStrip, FeaturedLeaders)
│   ├── analytics/   (AnalyticsPage, TopBattersTable, TopBowlersTable, OrangeCapTable,
│   │                 PurpleCapTable, TopTeamsTable, TopBattersChart)
│   ├── players/     (PlayersPage, PlayerCardGrid, PlayerSearch, profile/*)
│   ├── teams/       (TeamsPage, TeamCardGrid, TeamSearch, TeamProfilePage)
│   ├── matches/     (MatchesPage, MatchCard, MatchScorecardPage, InningsSection)
│   └── compare/     (PlayerComparisonPage, TeamComparisonPage, MirroredStatBar)
├── hooks/       (useApiResource.js, useDebouncedValue.js, useTheme.js)
├── services/    (api.js, validators.js)
├── utils/       (errors.js, format.js, keys.js, teamIdentity.js)
└── styles/      (index.css)
```

*(Future Phase 3+ modules drop straight into `features/venues/`, `features/matchups/`, `features/playing-xi/`, `features/win-probability/`, `features/cricket-gpt/`, `features/fantasy-builder/`.)*

### 6.2 Theme Architecture
- Store theme in `localStorage` under **`ciq-theme`** (with `try/catch` for private-mode Safari), falling back to `window.matchMedia("(prefers-color-scheme: dark)")` if unset.
- **FOUC prevention:** Add a tiny synchronous inline `<script>` in `index.html` `<head>` that applies `class="dark"` / `class="light"` before first paint.
- **Recharts theme sync:** Because Recharts renders inline SVG attributes (`fill`, `stroke`), pass CSS variables (`var(--ciq-primary)`, `var(--ciq-outline-variant)`, `var(--ciq-on-surface-variant)`) directly — updates instantly on theme toggle without remounting charts!
- **Accessibility:** Theme toggle button uses `aria-label` + `aria-pressed`; smooth `120ms` color transitions respect `prefers-reduced-motion`.

### 6.3 Shared Data Hook: `useApiResource`
- Signature: `useApiResource(url, { params, enabled, resourceLabel, validate, parseResponse })`
- Preserves: `AbortController` cancellation, monotonic `requestIdRef` + `active` stale guard, `isCanceledError`, `getApiErrorMessage`, explicit `retry()`, and strict `X-Total-Count` validation via `parseResponse`.
- Centralizes pure schema guards in `services/validators.js` (checking required keys, rejecting `[{}]`, preserving legitimate `null` fields and `0` values).
- Zero new runtime state/query libraries required in Phase 2 (no Redux/Zustand/TanStack Query).

### 6.4 `PlayerProfile.jsx` Decomposition (933 Lines → Modular)
Split into `features/players/profile/` while keeping **all 6 API requests firing in parallel** from `PlayerProfilePage.jsx` (avoiding waterfall regressions!):
- `PlayerProfilePage.jsx` (~100 lines): encodes `playerId`, orchestrates `career` gate + 5 parallel `useApiResource` hooks.
- `PlayerHero.jsx`: back link, breadcrumb, monogram, null-safe `player_name`, `player_id`, core KPI cards (including existing `innings`).
- `CareerMilestones.jsx`: sibling full-width card (6 milestone cards with Lucide icons).
- `BattingBreakdown.jsx`: sibling full-width card (**fixes C2 nested grid bug!**).
- `SeasonStatsSection.jsx`: table + Recharts bar chart (all backed by `/season-stats`!).
- `CareerProgressionSection.jsx`: existing cumulative line chart (dark/light themed, clean ticks).
- `RecentInningsSection.jsx`: preserves exact `out === true / false / null` rendering (`*` only when `false`).
- `OpponentsSection.jsx` & `VenueStatsSection.jsx`: `ResponsiveTable` with constrained text-column widths and right-aligned `tabular-nums`.
- `transformProgression.js`: pure unit-testable helper.

---

## 7. Existing Functionality & Phase 1 Contracts That Must Be Preserved

Every item below is a **non-negotiable Phase 2 regression contract**:
1. **Exact route URLs:** `/`, `/players`, `/players/:playerId`, `/matches`, `/matches/:matchId`, `/teams`, `/teams/:teamName`, `/compare`, `/team-comparison`, `/analytics` (plus new catch-all `*` 404).
2. **Exact API contracts & zero backend edits:** Do not modify `backend/`, DB schema, migrations, or cricket formulas.
3. **`Players` & `Matches` server-side pagination:** `skip`, `limit` (`25`/`50`/`100`, default `50`), `q` (omitted when empty/whitespace-only, `maxLength={100}`), `sort` (`asc`/`desc` on Players); 300ms debounce; reset to page 1 on search/sort/page-size change; strict `X-Total-Count` validation (missing/invalid header → visible error, never fabricate total!).
4. **Comparison retry semantics (Step 5F.6):** `PlayerComparison` and `TeamComparison` store `lastRequestRef` so `Retry` replays the **exact last attempted params**, clears stale results on failure, and matches labels to the completed request (never edited inputs).
5. **Independent section failures:** `Dashboard` KPIs vs leaderboards, `PlayerProfile` primary `career` vs 5 secondary sections, and `TeamProfile` primary `team` vs 3 secondary sections fail and retry independently without wiping successful sections.
6. **Error semantics:** `404` → resource not found; `422` → invalid request; `503` → temporarily unavailable; `500+` → unable to load data; network error → connection error; canceled requests → never flash errors.
7. **Null vs. Zero integrity:** Numeric `0` always renders as `0` (never `"–"`). `null`, `undefined`, `""`, `NaN`, `Infinity`, `-Infinity` always render as `"–"` (never `0`). `inning.out === true` → `Out`, `false` → `Not Out` + `*`, `null` → `–` (no `*`).
8. **Malformation rejection:** Reject `[null]`, `["bad"]`, `[123]`, `[[]]`, non-objects, and objects missing essential IDs/keys via visible error state.
9. **Stable React keys:** Namespaced `getPlayerRowKey` (`id:<playerId>` vs `fallback:<name>:<index>`) and innings-scoped scorecard keys.
10. **Canonical team identity:** Preserve canonical names & aliases (`Royal Challengers Bengaluru`, `Delhi Capitals`, `Punjab Kings`, `Pune Warriors`, `Rising Pune Supergiant`, `Kochi Tuskers Kerala`, etc.) and URL-encoding for team names, player IDs, and match IDs.
11. **Super Over support:** Match `1082625` and other Super Over scorecards render all innings cleanly with `super_over` differentiation.
12. **Literal search behavior:** On `/players` and `/matches`, allow `%`, `_`, `\` queries to pass through unaltered to backend literal matching.

---

## 8. Relevant Source Code Excerpts (Verbatim Evidence)

### 8.1 `frontend/package.json` (lines 1–29)
```json
{
  "name": "frontend",
  "private": true,
  "version": "0.0.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "lint": "oxlint",
    "preview": "vite preview"
  },
  "dependencies": {
    "@tailwindcss/vite": "^4.3.3",
    "axios": "^1.19.0",
    "lucide-react": "^1.28.0",
    "react": "^19.2.8",
    "react-dom": "^19.2.8",
    "react-router-dom": "^7.18.2",
    "recharts": "^3.10.1",
    "tailwindcss": "^4.3.3"
  },
  "devDependencies": {
    "@types/react": "^19.2.17",
    "@types/react-dom": "^19.2.3",
    "@vitejs/plugin-react": "^6.0.4",
    "oxlint": "^1.75.0",
    "vite": "^8.2.0"
  }
}
```

### 8.2 `frontend/vite.config.js` (lines 1–10), `frontend/index.html` (lines 1–13), `frontend/src/index.css` (line 1)
```js
// frontend/vite.config.js
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
  ],
});
```
```html
<!-- frontend/index.html -->
<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <link rel="icon" type="image/svg+xml" href="/favicon.svg" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>frontend</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.jsx"></script>
  </body>
</html>
```
```css
/* frontend/src/index.css */
@import "tailwindcss";
```

### 8.3 `frontend/src/App.jsx` (lines 16–35) — Missing `*`, `ErrorBoundary`, `React.lazy`
```jsx
function App() {
  return (
    <BrowserRouter>
      <Layout>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/players" element={<Players />} />
          <Route path="/players/:playerId" element={<PlayerProfile />} />
          <Route path="/matches" element={<Matches />} />
          <Route path="/analytics" element={<Analytics />} />
          <Route path="/matches/:matchId" element={<MatchScorecard />} />
          <Route path="/compare" element={<PlayerComparison />} />
          <Route path="/teams" element={<Teams />} />
          <Route path="/teams/:teamName" element={<TeamProfile />} />
          <Route path="/team-comparison" element={<TeamComparison />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  );
}
```

### 8.4 `frontend/src/components/Layout.jsx` (lines 4–22) & `Sidebar.jsx` (lines 11–29) — Unusable Mobile Shell
```jsx
// Layout.jsx
function Layout({ children }) {
  return (
    <div className="flex min-h-screen bg-slate-950">

      <Sidebar />

      <div className="flex flex-1 flex-col">

        <Navbar />

        <main className="flex-1 p-8">
          {children}
        </main>

      </div>

    </div>
  );
}
```
```jsx
// Sidebar.jsx
function Sidebar() {
  return (
    <aside className="w-64 min-h-screen border-r border-slate-800 bg-slate-900">

      <div className="p-6">
        <h1 className="text-2xl font-bold text-white">
          🏏 CricketIQ AI
        </h1>
      </div>

      <nav className="space-y-2 px-4">

        <Link
          to="/"
          className="flex items-center gap-3 rounded-lg px-4 py-3 text-slate-300 hover:bg-slate-800 hover:text-white"
        >
```

### 8.5 `frontend/src/services/api.js` (lines 1–28) & `frontend/src/utils/errors.js` (lines 3–69)
```js
// api.js
import axios from "axios";

const api = axios.create({
  baseURL:
    import.meta.env.VITE_API_URL ||
    "http://127.0.0.1:8000",
});

export function parseTotalCount(headers) {
  const raw =
    typeof headers?.get === "function"
      ? headers.get("x-total-count")
      : headers?.["x-total-count"];

  if (raw === undefined || raw === null || raw === "") {
    return null;
  }

  const normalized = String(raw).trim();
  if (!/^\d+$/.test(normalized)) {
    return null;
  }

  const parsed = Number(normalized);
  return Number.isSafeInteger(parsed) ? parsed : null;
}

export default api;
```
```js
// errors.js (lines 35-69)
export function formatStat(value, suffix = "") {
  if (
    value === null ||
    value === undefined ||
    value === "" ||
    (typeof value === "number" && !Number.isFinite(value))
  ) {
    return "–";
  }

  return suffix ? `${value}${suffix}` : value;
}

export function formatNumber(value) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "–";
  }

  return value.toLocaleString();
}

export function isPlainObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

export function isObjectArray(value) {
  return Array.isArray(value) && value.every(isPlainObject);
}

export function getPlayerRowKey(playerId, fallbackName, index) {
  if (playerId !== null && playerId !== undefined && playerId !== "") {
    return `id:${String(playerId)}`;
  }

  return `fallback:${fallbackName ?? "unknown"}:${index}`;
}
```

### 8.6 `frontend/src/pages/PlayerProfile.jsx` — Nested Grid Bug (lines 344–346, 403–408, 456–460) & Cumulative Loop (lines 121–133)
```jsx
// PlayerProfile.jsx lines 121-133
let cumulativeRuns = 0;
const chartData = [];

res.data.forEach((match, index) => {
  if (typeof match?.runs === "number" && Number.isFinite(match.runs)) {
    cumulativeRuns += match.runs;
    chartData.push({
      match: index + 1,
      season: match.season,
      runs: cumulativeRuns,
    });
  }
});
```
```jsx
// PlayerProfile.jsx lines 344-354, 403-411, 454-460 (abbreviated middle milestone cards only)
<div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
  <div className="rounded-lg bg-slate-700 p-4">...Hundreds...</div>
  {/* ...Fifties, Scores 30–49, Ducks, Fours, Sixes... */}
  <div className="mt-10">
    <h3 className="mb-5 text-2xl font-bold">
      Batting Breakdown
    </h3>
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
      {/* Dot Balls, Singles, Doubles, Triples, Boundary %, Balls / Boundary */}
    </div>
  </div>
</div>
```

### 8.7 `frontend/src/components/TopBattersChart.jsx` (lines 118–135) & `TopBowlersTable.jsx` (lines 72–77)
```jsx
// TopBattersChart.jsx — <Bar> has no fill color → pitch-black on bg-gray-900
<ResponsiveContainer width="100%" height={400}>
  <BarChart data={chartData}>
    <XAxis
      dataKey="chartKey"
      tickFormatter={(key) => {
        const match = chartData.find((item) => item.chartKey === key);
        return formatStat(match?.batter);
      }}
    />
    <YAxis />
    <Tooltip
      labelFormatter={(_, payload) => formatStat(payload?.[0]?.payload?.batter)}
    />
    <Bar dataKey="runs" />
  </BarChart>
</ResponsiveContainer>
```
```jsx
// TopBowlersTable.jsx — hardcoded mt-10 shifts card 40px lower in 2-col grids
return (
  <div className="mt-10 rounded-xl bg-gray-900 p-6">

    <h2 className="mb-6 text-3xl font-bold">
      Top 10 Bowlers
    </h2>
```

### 8.8 `frontend/src/components/PlayerSearch.jsx` (lines 78–116) — Re-open & Stale-ID Bugs
```jsx
<input
  type="text"
  placeholder="Search player..."
  className="w-full rounded-lg bg-slate-800 p-3 text-white outline-none focus:ring-2 focus:ring-blue-500"
  value={query}
  onChange={(e) => setQuery(e.target.value)}
/>
...
{results.map((player, index) => (
  <button
    key={getPlayerRowKey(player.player_id, player.player_name, index)}
    type="button"
    className="block w-full px-4 py-3 text-left hover:bg-slate-700"
    onClick={() => {
      setQuery(player.player_name);   // retriggers useEffect([query]) → dropdown re-opens!
      setResults([]);
      setError(null);
      onSelect(player.player_id);     // onChange above never calls onSelect("")!
    }}
  >
    {formatStat(player.player_name)}
  </button>
))}
```
*(Identical pattern in `frontend/src/components/TeamSearch.jsx` lines 70–106.)*

### 8.9 `frontend/src/utils/teamLogos.js` (lines 31–37) & `TeamProfile.jsx` (lines 195–199)
```js
// teamLogos.js
  "Deccan Chargers": dcOld,
  "Gujarat Lions": gl,
  "Pune Warriors India": pwi, // BUG: canonical DB name is "Pune Warriors"
  "Rising Pune Supergiant": rps,
  "Rising Pune Supergiants": rps,
  "Kochi Tuskers Kerala": ktk,
```
```jsx
// TeamProfile.jsx (identical raw <img> without fallback in TeamComparison.jsx lines 133-155)
<img
  src={TEAM_LOGOS[team.team_name]}
  alt={team.team_name}
  className="h-16 w-16 object-contain"
/>
```

### 8.10 `frontend/src/pages/Matches.jsx` (lines 125–133, 167–172) & `MatchScorecard.jsx` (lines 153–175)
```jsx
// Matches.jsx — outline-none with no replacement focus ring; <div onClick>
<input
  type="text"
  placeholder="Search by team, venue or season..."
  value={search}
  maxLength={MAX_SEARCH_LENGTH}
  onChange={(e) => setSearch(e.target.value)}
  className="mb-8 w-full rounded-xl bg-slate-800 p-4 text-white outline-none"
/>
...
<div
  key={match.match_id}
  onClick={() => navigate(`/matches/${match.match_id}`)}
  className="cursor-pointer rounded-xl bg-slate-800 p-6 transition hover:bg-slate-700"
>
```
```jsx
// MatchScorecard.jsx — centered default <th> over left-aligned <td>, no overflow-x-auto
<table className="mb-8 w-full">
  <thead>
    <tr className="border-b border-slate-700">
      <th className="py-3 text-left">Batter</th>
      <th>Runs</th>
      <th>Balls</th>
    </tr>
  </thead>
  <tbody>
    {inningBatting.map((player, index) => (
      <tr key={`${inning.innings_number}-${getPlayerRowKey(player.player_id, player.batter, index)}`} className="border-b border-slate-700">
        <td className="py-3">{formatStat(player.batter)}</td>
        <td>{formatStat(player.runs)}</td>
        <td>{formatStat(player.balls)}</td>
      </tr>
    ))}
  </tbody>
</table>
```

### 8.11 `docs/design/stitch/cricketiq_intelligence_studio_light_1440px/code.html` (lines 151–167)
```html
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@700;800&amp;display=swap" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&amp;display=swap" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Source+Code+Pro:wght@500;600;700&amp;display=swap" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:wght,FILL@100..700,0..1&amp;display=block" rel="stylesheet">
...
function toggleStudioTheme() {
  var root = document.documentElement;
  var isDark = root.classList.toggle('dark');
  root.classList.toggle('light', !isDark);
  try { localStorage.setItem('ciq-flagship-theme', isDark ? 'dark' : 'light'); } catch (e) {}
  ...
}
```

### 8.12 Key Backend Pydantic Contracts (`backend/app/schemas/`)
- **`analytics.py`:** `DashboardResponse`, `TopBatterResponse` (`player_id`, `batter`, `runs`, `balls_faced`, `fours`, `sixes`, `strike_rate`), `TopBowlerResponse` (`player_id`, `bowler`, `wickets`, `matches`), `TopTeamResponse` (`team`, `wins`), `OrangeCapResponse`, `PurpleCapResponse`, `TopVenueResponse` (`venue: str|None`, `matches`).
- **`team.py`:** `TeamResponse` (`team_id`, `team_name`), `TeamProfileResponse` (`team_name`, `matches`, `wins`, `win_percentage`, **`no_results`**, `highest_score`, `lowest_score`), `TeamComparisonResponse` (`matches`, `team1_wins`, `team2_wins`), `TeamRecentFormEntry` (`season`, `opponent`, `result: Literal["W","NR","L"]`).
- **`player_profile.py`:** `PlayerCareerResponse` (includes `innings`, `player_name: str|None`, milestones, breakdown, ratios), `RecentInningResponse` (`out: bool|None`), `PlayerSeasonStatResponse`, `PlayerOpponentStatResponse`, `PlayerVenueStatResponse`, `CareerProgressionEntry`, `VsBowlerResponse`.
- **`scorecard.py`:** `ScorecardMatch` (includes unused `city`, `toss_winner`, `toss_decision`, `match_date`), `ScorecardInnings` (`super_over: bool`), `ScorecardBattingEntry` (`player_id: str|None`), `ScorecardWicket` (`batter_out_id: str|None`, `bowler_id: str|None`).

---

## 9. Recommended Incremental Implementation Sequence

**Recommendation:** **Incremental refactor inside the existing React 19 + Vite 8 + Tailwind 4 codebase** (do *not* rebuild from scratch). It preserves all Phase 1 error/pagination/null-safety hardening and ships reviewable PRs safely.

1. **PR 1 — Design Foundation, Theme Engine & App Shell** *(no page migrations yet, or minimal wiring)*
   - Author Tailwind v4 semantic `@theme inline` + `:root` / `.dark` tokens + `@custom-variant dark` + FOUC `<head>` script + `useTheme`.
   - Update `index.html` (`<title>`, CricketIQ favicon, font strategy), remove unused starter CSS/SVG files (`App.css`, `hero.png`, `react.svg`, `vite.svg`, `icons.svg`, empty `TopVenuesTable.jsx`).
   - Build `AppShell` (floating top nav rail + `1024px`-safe labels + collapsible `768px`/`390px` drawer with focus trap/`Escape`/`inert`/scroll-lock + skip-to-content + footer), `app/routes.jsx`, `RouteErrorBoundary`, `NotFoundView`, and `useApiResource` + `services/validators.js` + `utils/format.js`.
2. **PR 2 — Shared UI Primitives & Accessibility Core**
   - Build `Card`, `StatCard`, `Badge`, `TeamBadge` (fixing `"Pune Warriors"` key + safe monogram fallback; no broken/checkerboard images!), `ResponsiveTable`, `ChartCard`/`chartTheme.js`, accessible `Combobox` (fixing **both** dropdown re-open and stale-ID bugs!), `Pagination` (`44px` mobile targets, `<nav>`), `ErrorBanner` (`role="alert"`), `Skeleton` (`aria-busy`), `EmptyState`.
3. **PR 3 — Directory & Comparison Pages (`Players`, `Teams`, `Matches`, `PlayerComparison`, `TeamComparison`)**
   - Migrate to Intelligence Studio layouts strictly using existing API contracts (`Explore Players` card grid, `Teams` directory cards — *no N+1 stats*, `Matches` responsive card grid with `No Result` badge only where confirmed, `PlayerComparison` mirrored bars on `/player-comparison`, `TeamComparison` VS hero + H2H cards + swap button).
   - Reuse `ErrorBanner` + `getApiErrorMessage` in `Players`/`Matches`, fix `Matches` focus ring, replace `<tr onClick>`/`<div onClick>` with `<Link>`.
4. **PR 4 — Overview & Analytics (`Dashboard`, `Analytics`)**
   - Re-skin `Dashboard` (CSS/SVG pitch-geometry hero — *zero AI base64 photos!*, 6 KPI cards, Featured #1 monogram cards using supported fields only, Top 10 Batters/Bowlers bar-rows, Top Teams win-count bars — removing `mt-10` offset!).
   - Re-skin `Analytics` (keeping all 6 existing widgets, clearly labeling `All-Time Orange Cap` / `All-Time Purple Cap`, fixing `TopBattersChart` fills/grid/ticks/dark-light tooltips!).
5. **PR 5 — Detail Views (`PlayerProfile` Split, `TeamProfile`, `MatchScorecard`)**
   - Decompose `PlayerProfile.jsx` (933 lines) per §6.4 — fixing nested Batting Breakdown grid, encoding `playerId`, preserving parallel requests and `out: true/false/null`, re-skinning all existing sections + adding `/season-stats` bar chart.
   - Re-skin `TeamProfile` (add `no_results` KPI card, wrapping accessible `Recent Form` pills with opponent/season text, linked top batters/bowlers).
   - Re-skin `MatchScorecard` (encoding `matchId`, innings tabs + `Super Over` pill, properly aligned Batting & Wickets tables, optionally surfacing existing `city`/`match_date`/`toss_*` chips).
6. **PR 6 — Performance, Lazy Loading & Automated Test Suite** *(ideally bootstrap `Vitest` in PR 1–2)*
   - Add `React.lazy` + `Suspense` route code-splitting + chunk-load failure recovery; verify Vite 8 (Rolldown) output splits `recharts` off `/`.
   - Optimize/replace team logo assets (`<100 KB` total) if official transparent assets are supplied.
   - Lock CI gates: `oxlint`, `Vitest` + RTL + `jest-axe`, `Playwright` 4-viewport overflow & axe matrix (`1440/1024/768/390`), `vite build`.

---

## 10. Testing Requirements, Technical Risks & Unresolved Decisions

### 10.1 Testing Requirements
- **Unit & component (`Vitest` + `@testing-library/react` + `jest-axe`):** `format.js` (`0`, `null`, `NaN`, `Infinity`, commas, decimals), `parseTotalCount`, `getPlayerRowKey`, `validators.js` (reject `[{}]`, `[null]`, allow null stats), `useApiResource` (abort, stale guard, 404/422/503/network, retry), `Combobox` (closes on select, clears stale ID on edit, keyboard nav, Escape), `Pagination`, `PlayerProfile` (`out`: `true`/`false`/`null`, independent retry, Batting Breakdown sibling layout).
- **E2E & visual (`Playwright` + `@axe-core/playwright`):** All 10 routes + `/does-not-exist` across **`1440×900`**, **`1024×768`**, **`768×1024`**, **`390×844`**: assert `scrollWidth <= innerWidth`, mobile drawer focus trap & route-change close, light/dark toggle persistence & chart SVG color update, `TopBattersChart` visible bars, Super Over match `1082625`, comparison retry after editing inputs, and zero critical/serious axe violations.

### 10.2 Key Technical Risks
1. **Unverified DOM metrics:** Exact `scrollWidth`, computed touch targets, and WCAG contrast ratios could not be measured via JS during Step 2.1 (`evaluate_script` blocked); verify programmatically once Playwright/axe runs.
2. **Design-vs-API scope creep:** Implementing Stitch's unsupported Analytics/Team/Scorecard/Comparison widgets requires either N+1 client calls or Phase 3 backend work.
3. **Top-rail crowding at `1024px`:** 7 links + logo + season pill + theme toggle may wrap or overflow — test strictly at `1024×768`.
4. **Dual-theme drift:** Only 2 of 10 Stitch designs include dark mode; CSS variables + `@theme inline` are mandatory to avoid mismatched dark contrast on the other 8 pages.
5. **Logo licensing & visual quality:** `mi.png` has a baked-in fake checkerboard; 7 PNGs have opaque white boxes; AI-generated player portraits in Stitch HTML show wrong jerseys and carry SynthID/C2PA metadata.
6. **Vite 8 (Rolldown) & Netlify stale chunks:** Verify manual chunking config for Vite 8 and handle dynamic import 404s gracefully after redeploys.
7. **Render free-tier cold start:** Avoid aggressive Axios timeouts (`5s`) that break cold starts; consider a gentle delayed loading message after `~5s` instead.
8. **CORS on Netlify deploy previews:** `backend/app/main.py` allows only `localhost:5173`, `localhost:5174`, and `https://cricketiq-ai.netlify.app` — preview URLs will fail live API calls unless mocked or explicitly allowlisted.

### 10.3 Unresolved Decisions Requiring Product/Reviewer Sign-Off
1. **Navigation pattern:** Adopt Stitch's **floating horizontal top rail** (`>= 1024px`) + mobile/tablet drawer, *or* retain a **collapsible left sidebar** (note: sidebar scales better for future Phase 3 items like Venues, Matchups, Playing XI, Win Probability, CricketGPT, Fantasy Builder!).
2. **Default theme polarity:** Light mode default (matching Stitch flagship) vs. Dark mode default (matching current production) vs. `prefers-color-scheme`.
3. **Font delivery:** Google Fonts `<link>` (external request, simpler) vs. self-hosted `@fontsource` (zero external runtime dependency, adds minor assets).
4. **Scope boundary for already-available unused APIs in Phase 2:** Keep Phase 2 *strictly* on currently consumed endpoints (maybe surfacing already-returned `no_results`, `innings`, `city`/`match_date`/`toss_*`), *or* selectively enable `/players/{id}/vs-bowler`, `/teams/{name}/records`, `/player-of-match/{id}`, `/extras-breakdown/{id}`, `/powerplays/{id}`, `/match-squads/{id}`, or `/venue-analytics/top-venues`?
5. **Teams directory (`/teams`):** Simple canonical directory cards (1 API call, clean) vs. rich Stitch KPI cards (15 parallel calls or defer to Phase 3 backend list endpoint)?
6. **Dashboard vs. Analytics duplication:** Preserve current Top 10 tables on both pages during Phase 2, or wait for Phase 3 backend endpoints (`season trends`, `phase splits`, `bowling figures`, `venue scoring`) to differentiate Analytics cleanly?
7. **Team logo assets & player avatars:** Supply clean, licensed transparent square SVGs/WebPs for all 15 franchises (incl. `Pune Warriors` and `Kochi Tuskers Kerala`), or standardize on Stitch's crisp monogram/team-color crest badges? *(Confirm: AI player portraits excluded.)*
8. **Number grouping locale:** Standardize `toLocaleString("en-US")` (`295,732`, `9,336` — matching current Stitch & `TopBattersTable`) vs. `en-IN` (`2,95,732`).
9. **Player ID visibility on `/players`:** Keep subtle monospace `player_id` on cards (helpful for disambiguating duplicate names) or hide from card face (matching Stitch)?
10. **Phase 3 backend backlog confirmation:** Prioritize `match_date` + `sort=desc` + margin/result fields on `GET /matches`, match bowling figures + fall-of-wicket score/over on scorecard, season-wise caps, and franchise/career stats on `GET /teams` & `GET /analytics/*`.

---

*End of report. Saved to `docs/design/phase2_architecture_review.md`. Zero application files modified.*
