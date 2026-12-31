# Analytics Repair & Schema Integrity Runbook (`001`–`005`)

Authoritative operational guide for applying migrations `001` through `005`, backfilling raw Cricsheet fields, rebuilding derived statistics, verifying invariants, and deploying CricketIQ-AI safely.

> [!IMPORTANT]
> Nothing in this runbook modifies historical migration files. Always rehearse against a disposable local clone before running against persistent local `cricketiq` or production Neon. Do not run migrations from an unverified branch or skip preflight queries.

---

## 1. Python Runtime & Render Configuration

- **Render runtime verification status:** **UNCONFIRMED from repository.** No `render.yaml`, `.python-version`, `runtime.txt`, `Dockerfile`, `Procfile`, or `pyproject.toml` exists in this repository, so the Python version configured on Render (dashboard setting or `PYTHON_VERSION` env var) cannot be verified from source control.
- **Required check before deployment:** Open the Render service dashboard and record the exact Python version and build command. Confirm all pinned wheels in [requirements.txt](../backend/requirements.txt) (especially binary wheels: `numpy==2.5.1`, `pandas==3.0.5`, `psycopg2-binary==2.9.12`, `pydantic_core==2.46.4`, `SQLAlchemy==2.0.51`) install cleanly on that exact Python version.
- **Local version discrepancy to note:** Earlier versions of this runbook cited Python `3.12` (available locally at `/opt/homebrew/bin/python3.12`). Steps 1–7A verified the suite and a clean venv install of `backend/requirements-dev.txt` (`504 passed`, `pip check` clean) on Python **`3.14.0`**. Confirm Render matches a verified runtime (and consider pinning `.python-version` or `render.yaml` in a future maintenance change).

---

## 2. Exact Forward-Only Migration Order

Run strictly in this order. Every migration wraps its DDL in `BEGIN; SET LOCAL lock_timeout = '10s'; ... COMMIT;` and avoids `DROP ... CASCADE`.

| Order | File | Purpose | Locks Acquired |
|---:|---|---|---|
| 1 | `backend/migrations/001_analytics_repair.sql` | Adds `deliveries.non_boundary`, `deliveries.delivery_seq`, `matches.match_date`; adds `uq_match_squads_match_name`, `uq_match_squads_match_player`, `uq_deliveries_position`; rebuilds `player_stats` matview from `player_match_stats` grouped by `player_id` with `uq_player_stats_player`. | `ACCESS EXCLUSIVE` on altered tables/matview, `SHARE` on index builds |
| 2 | `backend/migrations/002_schema_integrity.sql` | Adds `NOT NULL` + composite `PRIMARY KEY (match_id, player_id)` on `match_squads` (reusing and renaming `uq_match_squads_match_player` to `match_squads_pkey`) and `player_of_match`. Preserves `uq_match_squads_match_name`. | `ACCESS EXCLUSIVE` on `match_squads`, `player_of_match` |
| 3 | `backend/migrations/003_wicket_constraint.sql` | Widens `wickets_kind_of_wicket_check` from 12 values to 13 by adding `'retired not out'`. | `ACCESS EXCLUSIVE` on `wickets` |
| 4 | `backend/migrations/004_statistics_integrity.sql` | Widens `player_match_stats.player_id` from `varchar(20)` to `text` (dropping/recreating `player_stats` safely without `CASCADE`, preserving metadata/grants/indexes/populated state) and adds 5 validated single-column `NO ACTION` FKs. | `SHARE ROW EXCLUSIVE` on `matches, players, teams, venues`; `ACCESS EXCLUSIVE` on `player_career_stats, player_match_stats, team_aliases, venue_aliases` (plus `player_stats` during drop/recreate) |
| 5 | `backend/migrations/005_indexes.sql` | Adds 6 validated btree indexes (`idx_match_squads_player_id`, `idx_player_match_stats_player_match`, `idx_extras_breakdown_match_id`, `idx_powerplays_match_id`, `idx_matches_date_match_id_desc`, `idx_matches_season`). Non-`CONCURRENTLY` to remain transactional. | `SHARE` per indexed table |

> [!CAUTION]
> **DO NOT rerun `001_analytics_repair.sql` after `002_schema_integrity.sql`.**
> Migration `002` promotes and renames `uq_match_squads_match_player` to `match_squads_pkey`. Line 12 of `001_analytics_repair.sql` executes `CREATE UNIQUE INDEX IF NOT EXISTS uq_match_squads_match_player ON match_squads (match_id, player_id);` — because the old name no longer exists, rerunning `001` silently recreates a **redundant duplicate unique index** alongside `match_squads_pkey` and breaks schema-alignment parity.
>
> Migrations `002`, `003`, `004`, and `005` are individually idempotent and safe to rerun after completion.

### Handling Pre-Existing Orphans Before `004`

- If the target DB passes all orphan preflight checks in Section 3, apply `001` → `002` → `003` → `004` → `005`, then backfill and rebuild statistics.
- If `004` aborts because derived tables (`player_match_stats` or `player_career_stats`) contain orphan IDs from an old pre-repair load, **do not delete rows blindly or skip `004`**. Run `001` → `002` → `003`, then `backfill_from_raw.py` (dry run → `--apply`) and `generate_player_match_stats.py` (dry run → `--apply`), re-run Section 3 orphan checks, and then apply `004` → `005`.
- Orphans in `team_aliases.canonical_name` or `venue_aliases.canonical_name` require manual review against `teams`/`venues` before `004` can proceed.

---

## 3. Read-Only Preflight SQL (Run Before Any Migration)

Run against the target database in a read-only session (`psql "$TARGET_DB_URL" -v ON_ERROR_STOP=1 -c "SET default_transaction_read_only = on;" -f preflight.sql` or paste in a read-only transaction):

```sql
-- 1. Environment & PostgreSQL major version
SELECT current_database(), current_schema(), current_setting('search_path') AS search_path, version();

-- 2. Current migration-state markers (tables, columns, matview)
SELECT c.relname, c.relkind, a.attname, format_type(a.atttypid, a.atttypmod) AS data_type, a.attnotnull
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
JOIN pg_attribute a ON a.attrelid = c.oid
WHERE n.nspname = current_schema()
  AND a.attnum > 0 AND NOT a.attisdropped
  AND (
      (c.relname = 'matches' AND a.attname = 'match_date')
      OR (c.relname = 'deliveries' AND a.attname IN ('non_boundary', 'delivery_seq'))
      OR (c.relname = 'match_squads' AND a.attname IN ('match_id', 'player_id', 'player_name'))
      OR (c.relname = 'player_of_match' AND a.attname IN ('match_id', 'player_id', 'player_name'))
      OR (c.relname = 'player_match_stats' AND a.attname = 'player_id')
      OR (c.relname = 'player_stats')
  )
ORDER BY c.relname, a.attnum;

-- 3. Existing constraints (PKs, FKs, CHECKs)
SELECT c.relname, con.conname, con.contype, con.convalidated, pg_get_constraintdef(con.oid) AS def
FROM pg_constraint con
JOIN pg_class c ON c.oid = con.conrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = current_schema()
  AND c.relname IN (
      'match_squads', 'player_of_match', 'wickets',
      'player_match_stats', 'player_career_stats', 'team_aliases', 'venue_aliases'
  )
ORDER BY c.relname, con.contype, con.conname;

-- 4. Existing indexes on target tables and player_stats
SELECT tablename, indexname, indexdef
FROM pg_indexes
WHERE schemaname = current_schema()
  AND tablename IN (
      'matches', 'deliveries', 'match_squads', 'player_of_match',
      'player_match_stats', 'extras_breakdown', 'powerplays', 'player_stats'
  )
ORDER BY tablename, indexname;

-- 5. NULLs and duplicates (must all be 0 before 002)
SELECT 'match_squads_null_ids' AS check_name, COUNT(*) AS bad
FROM match_squads WHERE match_id IS NULL OR player_id IS NULL
UNION ALL
SELECT 'match_squads_dup_match_player_id', COUNT(*)
FROM (SELECT match_id, player_id FROM match_squads GROUP BY 1, 2 HAVING COUNT(*) > 1) x
UNION ALL
SELECT 'match_squads_dup_match_player_name', COUNT(*)
FROM (SELECT match_id, player_name FROM match_squads GROUP BY 1, 2 HAVING COUNT(*) > 1) x
UNION ALL
SELECT 'player_of_match_null_ids', COUNT(*)
FROM player_of_match WHERE match_id IS NULL OR player_id IS NULL
UNION ALL
SELECT 'player_of_match_dup_match_player_id', COUNT(*)
FROM (SELECT match_id, player_id FROM player_of_match GROUP BY 1, 2 HAVING COUNT(*) > 1) x;

-- 6. Backfill completeness (non-zero expected before backfill; must be 0 before stats rebuild)
SELECT 'matches_null_match_date' AS check_name, COUNT(*) AS count
FROM matches WHERE match_date IS NULL; -- run after 001
SELECT 'deliveries_null_delivery_seq' AS check_name, COUNT(*) AS count
FROM deliveries WHERE delivery_seq IS NULL; -- run after 001

-- 7. Orphan checks across all 5 foreign keys added by 004 (must all be 0 before 004)
SELECT 'pms_orphan_match_id' AS check_name, COUNT(*) AS bad
FROM player_match_stats c
WHERE c.match_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM matches p WHERE p.match_id = c.match_id)
UNION ALL
SELECT 'pms_orphan_player_id', COUNT(*)
FROM player_match_stats c
WHERE c.player_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM players p WHERE p.player_id = c.player_id)
UNION ALL
SELECT 'pcs_orphan_player_id', COUNT(*)
FROM player_career_stats c
WHERE c.player_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM players p WHERE p.player_id = c.player_id)
UNION ALL
SELECT 'team_aliases_orphan_canon', COUNT(*)
FROM team_aliases c
WHERE c.canonical_name IS NOT NULL AND NOT EXISTS (SELECT 1 FROM teams p WHERE p.team_name = c.canonical_name)
UNION ALL
SELECT 'venue_aliases_orphan_canon', COUNT(*)
FROM venue_aliases c
WHERE c.canonical_name IS NOT NULL AND NOT EXISTS (SELECT 1 FROM venues p WHERE p.venue_name = c.canonical_name);

-- 8. Dependencies & blockers on player_match_stats.player_id and player_stats (must return 0 rows)
SELECT 'depend_on_pms_player_id' AS kind, r.ev_class::regclass::text AS object_name
FROM pg_depend d
JOIN pg_rewrite r ON r.oid = d.objid
JOIN pg_attribute a ON a.attrelid = d.refobjid AND a.attnum = d.refobjsubid
WHERE d.classid = 'pg_rewrite'::regclass
  AND d.refobjid = to_regclass('player_match_stats')
  AND a.attname = 'player_id'
  AND r.ev_class NOT IN (to_regclass('player_match_stats'), to_regclass('player_stats'))
UNION ALL
SELECT 'depend_on_player_stats', r.ev_class::regclass::text
FROM pg_depend d
JOIN pg_rewrite r ON r.oid = d.objid
WHERE d.classid = 'pg_rewrite'::regclass
  AND d.refobjid = to_regclass('player_stats')
  AND r.ev_class <> to_regclass('player_stats')
UNION ALL
SELECT 'fk_referencing_pms_player_id', con.conname
FROM pg_constraint con
JOIN pg_attribute a ON a.attrelid = con.confrelid AND a.attnum = ANY(con.confkey)
WHERE con.confrelid = to_regclass('player_match_stats')
  AND con.contype = 'f'
  AND a.attname = 'player_id'
UNION ALL
SELECT 'trigger_on_player_stats', t.tgname
FROM pg_trigger t
WHERE t.tgrelid = to_regclass('player_stats') AND NOT t.tgisinternal;

-- 9. Check reloptions / custom tablespace / column ACLs on player_stats (must return 0 rows)
SELECT c.relname, c.reloptions, c.reltablespace
FROM pg_class c
WHERE c.oid = to_regclass('player_stats') AND (c.reloptions IS NOT NULL OR c.reltablespace <> 0);

SELECT a.attname, a.attacl
FROM pg_attribute a
WHERE a.attrelid = to_regclass('player_stats') AND a.attnum > 0 AND NOT a.attisdropped AND a.attacl IS NOT NULL;
```

---

## 4. Schema-State Verification Gates (Before & After Each Migration)

| Migration | Must Be True **Before** | Confirm **After** |
|---|---|---|
| `001` | Baseline schema present (`matches`, `deliveries`, `match_squads`, `player_stats` without `player_id`). **Confirm `002` has NOT run (`match_squads_pkey` absent).** | `matches.match_date`, `deliveries.non_boundary`, `deliveries.delivery_seq`, `uq_match_squads_match_name`, `uq_match_squads_match_player`, `uq_deliveries_position`, `player_stats.player_id`, and `uq_player_stats_player` exist. |
| `002` | `001` applied (`uq_match_squads_match_name` exists); Preflight #5 returns `0` for all 5 checks. | `match_squads_pkey (match_id, player_id)` and `player_of_match_pkey (match_id, player_id)` exist; `match_id` and `player_id` are `NOT NULL` on both tables; `uq_match_squads_match_name` preserved; `uq_match_squads_match_player` no longer exists separately. |
| `003` | `wickets_kind_of_wicket_check` exists, `convalidated = true`, exact 12 baseline values (or already 13 values on rerun). | `wickets_kind_of_wicket_check` is `convalidated = true` with all 13 values including `'retired not out'`. |
| `004` | `001` applied (`player_stats` has 7 post-`001` columns + `uq_player_stats_player`); Preflight #7 returns `0` orphans; Preflight #8 and #9 return `0` rows. Record Section 6 `player_stats` snapshot first. | `player_match_stats.player_id` is `text`; all 5 single-column FKs exist with `convalidated = true` and default `NO ACTION`; `player_stats` viewdef has no `s.player_id::text` cast; Section 6 snapshot matches exactly. |
| `005` | `001` applied (`matches.match_date` exists) and `004` applied; no conflicting index names. | All 6 indexes exist with `indisvalid = true`, `indisunique = false`, exact columns, and `match_date DESC, match_id DESC` on `idx_matches_date_match_id_desc`. |

---

## 5. Backup, Disposable Clone Restoration & Full-Data Rehearsal

### A. Take a Fresh Backup Before Touching Any Persistent DB

```bash
# Always create and verify a fresh backup immediately prior to migrations.
pg_dump "$TARGET_DB_URL" -Fc --no-owner --no-acl -f "cricketiq_pre_001_005_$(date +%Y%m%d_%H%M%S).dump"
shasum -a 256 cricketiq_pre_001_005_*.dump
pg_restore --list cricketiq_pre_001_005_*.dump | head -n 40
```

On Neon, also create a named **database branch / restore point** before running migrations.

### B. Rehearse on a Disposable Local PostgreSQL Server (Matching Neon Major Version)

> [!TIP]
> Rehearse against the **same PostgreSQL major version as Neon** before production execution, especially to verify `004_statistics_integrity.sql`'s normalized `pg_get_viewdef()` match against `player_stats` (PG 15/16/17/18 can differ in formatting/parentheses).

```bash
# Python environment (confirm Python version matches target runtime)
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements-dev.txt

# Separate local PostgreSQL server on port 55432
initdb -D /tmp/ciq-pg -U postgres --auth=trust
pg_ctl -D /tmp/ciq-pg -o "-p 55432 -k /tmp -c listen_addresses=127.0.0.1" -l /tmp/ciq-pg.log start

# 1. Automated regression tests. The command target must be the designated
# cricketiq_phase3_test database on a local server. The suite also recreates
# only its explicitly allowlisted auxiliary synthetic fixture databases.
(cd backend && TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/cricketiq_phase3_test pytest -q tests)

# 2. Restore backup into a disposable full-data database
createdb -h 127.0.0.1 -p 55432 -U postgres cricketiq_full_test
createuser -h 127.0.0.1 -p 55432 -U postgres sriram

# Option A: custom-format backup (.dump)
pg_restore -h 127.0.0.1 -p 55432 -U postgres -d cricketiq_full_test --no-owner --exit-on-error cricketiq_pre_001_005_*.dump

# Option B: plain SQL backup (e.g., 4 August backup)
# grep -vE '^\\(un)?restrict|transaction_timeout' cricketiq_backup_2026_08_04.sql |
#   psql -h 127.0.0.1 -p 55432 -U postgres -d cricketiq_full_test -q -v ON_ERROR_STOP=1

export STATS_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/cricketiq_full_test

# 3. Preflight + strict forward-only migration sequence
psql "$STATS_DATABASE_URL" -v ON_ERROR_STOP=1 -f backend/migrations/001_analytics_repair.sql
psql "$STATS_DATABASE_URL" -v ON_ERROR_STOP=1 -f backend/migrations/002_schema_integrity.sql
psql "$STATS_DATABASE_URL" -v ON_ERROR_STOP=1 -f backend/migrations/003_wicket_constraint.sql
# Capture Section 6 player_stats snapshot here before running 004.
psql "$STATS_DATABASE_URL" -v ON_ERROR_STOP=1 -f backend/migrations/004_statistics_integrity.sql
# Compare Section 6 player_stats snapshot here after running 004.
psql "$STATS_DATABASE_URL" -v ON_ERROR_STOP=1 -f backend/migrations/005_indexes.sql

# 4. Backfill and rebuild derived statistics (dry run first!)
python backend/scripts/Migration/backfill_from_raw.py
python backend/scripts/Migration/backfill_from_raw.py --apply
python backend/scripts/Analytics/generate_player_match_stats.py
python backend/scripts/Analytics/generate_player_match_stats.py --apply
psql "$STATS_DATABASE_URL" -v ON_ERROR_STOP=1 -c "ANALYZE;"
unset STATS_DATABASE_URL

# 5. Read-only verification against raw JSON (must end with RESULT: PASS)
VERIFY_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/cricketiq_full_test \
  python backend/scripts/Verification/verify_against_raw.py

# 6. Stop disposable server when finished
pg_ctl -D /tmp/ciq-pg stop
```

---

## 6. `player_stats` Materialized View Preservation Verification (Before & After `004`)

Run this identical read-only SQL **immediately before `004`** and **immediately after `004`**. Every field except `oid` and the removed `s.player_id::text` cast in `viewdef` must match verbatim.

```sql
-- Metadata, owner, populated state, grants, relation/column comments, indexes & index comments
SELECT c.oid,
       pg_get_userbyid(c.relowner) AS owner,
       c.relispopulated AS is_populated,
       obj_description(c.oid, 'pg_class') AS rel_comment,
       (SELECT array_agg(concat_ws(':', a.grantee, a.privilege_type, a.is_grantable) ORDER BY 1)
          FROM aclexplode(c.relacl) a) AS grants,
       (SELECT array_agg(att.attname || ':' || col_description(c.oid, att.attnum) ORDER BY att.attnum)
          FROM pg_attribute att
         WHERE att.attrelid = c.oid AND att.attnum > 0 AND NOT att.attisdropped
           AND col_description(c.oid, att.attnum) IS NOT NULL) AS col_comments,
       (SELECT array_agg(concat_ws('|', idx.relname, i.indisvalid, i.indisunique, pg_get_indexdef(idx.oid), obj_description(idx.oid, 'pg_class'))
                         ORDER BY idx.relname)
          FROM pg_index i JOIN pg_class idx ON idx.oid = i.indexrelid
         WHERE i.indrelid = c.oid) AS indexes
FROM pg_class c
WHERE c.oid = to_regclass('player_stats');

-- Column names and types
SELECT attnum, attname, format_type(atttypid, atttypmod) AS data_type
FROM pg_attribute
WHERE attrelid = to_regclass('player_stats') AND attnum > 0 AND NOT attisdropped
ORDER BY attnum;

-- Exact view definition (post-004 must no longer contain s.player_id::text)
SELECT pg_get_viewdef(to_regclass('player_stats'), true);

-- Exact contents checksum (run only when relispopulated = true)
SELECT COUNT(*) AS row_count,
       SUM(runs) AS total_runs,
       SUM(balls_faced) AS total_balls,
       SUM(fours) AS total_fours,
       SUM(sixes) AS total_sixes,
       SUM(strike_rate) AS sum_sr
FROM player_stats;
```

---

## 7. Post-Migration Reconciliation & Smoke Tests

### Expected Counts (4 August Backup)

| Table or value | Before | After |
|---|---:|---:|
| `player_match_stats` rows | `18,768` | `19,111` |
| `player_match_stats` runs | `382,391` | `381,235` |
| `player_career_stats` rows | `736` | `809` |
| `player_stats` rows | `738` | `741` |
| `matches` marked `'No Result'` | `25` | `9` |

*(Raw Cricsheet reference verification via `verify_against_raw.py` must print `RESULT: PASS`.)*

### Read-Only API Smoke Tests

Replace `API_URL` with the local or deployed backend URL (e.g., `http://127.0.0.1:8000`). Confirm HTTP status codes, JSON shapes, and `X-Total-Count` CORS exposure:

```bash
export API_URL="http://127.0.0.1:8000"

curl -fsS "$API_URL/" | head -c 200; echo
curl -fsS "$API_URL/analytics/dashboard"; echo
curl -fsS "$API_URL/analytics/top-batters?limit=5"; echo
curl -fsS "$API_URL/analytics/top-bowlers"; echo
curl -fsS "$API_URL/analytics/orange-cap"; echo
curl -fsS "$API_URL/analytics/purple-cap"; echo
curl -fsS "$API_URL/teams"; echo
curl -fsS "$API_URL/teams/Royal%20Challengers%20Bengaluru"; echo

# Pagination headers & CORS exposure
curl -sSI -H "Origin: https://cricketiq-ai.netlify.app" "$API_URL/players?limit=50" | grep -iE "^HTTP/|access-control|x-total-count"
curl -sSI -H "Origin: https://cricketiq-ai.netlify.app" "$API_URL/matches?limit=50&season=2025" | grep -iE "^HTTP/|access-control|x-total-count"

# Match detail, child routes, scorecard (uses match_date & delivery_seq), player profile
curl -fsS "$API_URL/matches/335987/scorecard" | head -c 400; echo
curl -fsS "$API_URL/match-squads/335987" | head -c 200; echo
curl -fsS "$API_URL/extras-breakdown/335987" | head -c 200; echo
curl -fsS "$API_URL/player-of-match/335987"; echo
curl -fsS "$API_URL/powerplays/335987"; echo
curl -fsS "$API_URL/players/ba607b88/career"; echo

# Negative validation & 404 checks (expect 404 and 422, never 500)
curl -sS -o /dev/null -w "missing_match=%{http_code}\n" "$API_URL/matches/999999"
curl -sS -o /dev/null -w "invalid_match=%{http_code}\n" "$API_URL/matches/0"
```

After running `ANALYZE;`, optionally verify planner usage of the 6 Step 6D indexes with read-only `EXPLAIN` (avoid claiming performance wins from synthetic 2-match fixtures).

---

## 8. Failure Recovery & Rollback Procedures

- **Failure *during* any migration (`001`–`005`):** Each file runs in a single `BEGIN; ... COMMIT;` transaction. Any preflight failure, invalid-data exception, unexpected schema definition, or `lock_timeout` automatically rolls back the entire file with zero partial schema or data changes.
  - **`lock_timeout` exceeded:** Inspect active blockers via `SELECT pid, state, wait_event_type, query FROM pg_stat_activity WHERE datname = current_database();`. Wait for or terminate idle-in-transaction blockers safely, then retry the same migration file during a low-traffic window.
  - **Preflight data failure (NULLs, duplicates, orphans):** **Do not delete rows or bypass checks.** Inspect the offending rows read-only, reconcile against authoritative raw Cricsheet JSON (or run `backfill_from_raw.py` / `generate_player_match_stats.py` if derived tables are stale), re-run Section 3 preflight until all counts are `0`, then retry.
  - **Unexpected constraint/index/view definition:** Inspect `pg_constraint`, `pg_indexes`, or `pg_get_viewdef('player_stats', true)`. Never force-drop objects without verifying dependents.
- **Accidental rerun of `001_analytics_repair.sql` after `002`:** Verify `match_squads_pkey` exists on `(match_id, player_id)` via Section 3 query #3, then remove the redundant duplicate index: `DROP INDEX uq_match_squads_match_player;` (leaves `match_squads_pkey` and `uq_match_squads_match_name` intact).
- **Failure *during* `backfill_from_raw.py` or `generate_player_match_stats.py`:** Both scripts run in one transaction and roll back completely on any mismatch or reconciliation failure (and default to dry run without `--apply`).
- **Rollback *after* committed migrations:** These forward-only migrations have no automated `.down.sql` scripts.
  1. **Full rollback:** Restore from the verified pre-migration `pg_dump` backup (or Neon branch / PITR restore point) and redeploy the matching backend revision.
  2. **Targeted non-destructive rollback of `005` indexes only** (if an index causes unexpected write/plan issues): drop the specific `idx_*` index from `005` without touching data or constraints.
  3. **Application/DB coupling:** Do **not** roll the database back past `001` while running backend revisions at or after `4c206d9` (ORM `Match.match_date` and `Delivery.{non_boundary,delivery_seq}`, plus `scorecard.py`/`team.py`/`player_profile.py`, require `001` columns).

---

## 9. Staged Deployment Sequence

> [!WARNING]
> **Repository history note:** In this repository, optional pagination (`limit=None` returning full arrays + `X-Total-Count`) and mandatory default pagination (`limit=50`) were both committed together inside `6fb9004` (current `HEAD` is `4c206d9`). There is **no separate commit/branch** on `main` exposing `limit=None` defaults. Before running Stage 2 independently, either cut a short-lived compatibility release toggling `/players` and `/matches` defaults back to `limit=None`, or schedule a brief coordinated backend+frontend cutover window for Stages 2–4 if the old frontend is immediately replaced.

1. **Stage 1 — Database migrations & data repair:**
   - Take fresh `pg_dump` + Neon branch/restore point.
   - Verify Render runtime (Section 1) and run Section 3 read-only preflight.
   - During a low-traffic window: run `001` → `002` → `003` → (Section 6 snapshot) → `004` → (compare snapshot) → `005` → `backfill_from_raw.py` (dry run → `--apply`) → `generate_player_match_stats.py` (dry run → `--apply`) → `ANALYZE;` → `verify_against_raw.py` (`RESULT: PASS`).
2. **Stage 2 — Backward-compatible backend (optional pagination limits):**
   - Deploy backend with `001`–`005` schema support, standardized error/CORS handling (`expose_headers=["X-Total-Count"]`), and **optional** `limit=None` on `GET /players` and `GET /matches` so the existing frontend continues receiving full datasets unchanged.
   - Run Section 7 API smoke tests (including CORS `Access-Control-Expose-Headers: X-Total-Count`).
3. **Stage 3 — Updated frontend (server-side pagination):**
   - Deploy Netlify frontend sending `skip`, `limit`, `q`, `sort` and reading `X-Total-Count`.
   - Verify live Players and Matches pages in browser: initial 50 rows, accurate total count, Previous/Next, page sizes 25/50/100, search/sort reset, empty state, and error/retry states.
4. **Stage 4 — Backend default pagination limits enabled (`limit=50`):**
   - Deploy `HEAD` backend enforcing default `limit=50` (max `500` on `/players`, max `200` on `/matches`).
   - Re-run Section 7 smoke tests (confirming unpaginated `/players` and `/matches` return `<= 50` rows with full `X-Total-Count`) and verify Players/Matches pages stay healthy.


---

## 10. Phase 3 Database Foundation Rollout Runbook (Migrations `006`–`008`)

> **Status:** Prepared locally in Step 3B.4. Do **not** execute against production Neon without explicit approval, a fresh backup, verified local restore, and disk headroom confirmation.

### 10.1 Locally Verified Facts vs Production Assumptions

| Item | Locally Verified Fact (`cricketiq_phase3_acceptance` / `clone`) | Production Assumption (verify before rollout) |
|---|---|---|
| Starting schema | Post-`005` (`001`–`005` applied, `1,243` matches, `295,732` deliveries, `14,705` wickets) | Confirm exact `001`–`005` state on Neon before starting |
| Storage footprint | Post-`005` fresh restore: `~76 MB` (`deliveries` `54 MB`); after `006` → backfill → `007` → `stats_pipeline` → `008`: `~187 MB` (incl. `deliveries` MVCC bloat from updating `295,732` rows; normal `VACUUM` reuses pages without shrinking file size) | **Assume Neon free-tier disk quota (typically 512 MB) must be checked in advance**; confirm free headroom `>= 250 MB` and check whether Neon branching/compaction is available |
| Execution time | `006`: `~10 ms`; `backfill_phase3 --apply`: `~8–9 s`; `007`: `~0.6 s`; `stats_pipeline --apply`: `~2.5–3.1 s`; `008`: `~15 ms` | Remote Neon latency over TLS will add RTT overhead (expect longer wall time, especially `execute_values` bulk upload for `295,732` rows — keep `lock_timeout = '10s'` bounded) |
| Memory footprint | `stats_pipeline.py`: `~41.4 MB` max RSS (`18.1 MB` peak footprint) on macOS Python 3.14 | Run CLI scripts from an operator workstation with direct Neon connection, **not** inside Render free-tier web workers |
| Legacy backend compatibility | Commit `4aa4a0b` backend tested read-only against migrated Phase 3 acceptance DB | Verify Render backend health and Netlify frontend live smoke tests after rollout |

### 10.2 Prerequisites

1. Fresh production backup (`pg_dump -Fc`) stored outside the repo, **plus** verified `pg_restore` into a disposable local database (`ON_ERROR_STOP=1`).
2. Confirm exact `data/raw/` directory contains all `1,243` Cricsheet JSON files matching production `matches` (losslessly parsed via `parse_float=str`; do **not** run legacy extractors against production-derived CSVs).
3. Confirm production Neon storage headroom and maintenance window (short blocking DDL locks occur; this is **not** zero-downtime).
4. Set `STATS_DATABASE_URL` in the shell only (never commit credentials; scripts intentionally do not read `.env`).

### 10.3 Exact Forward-Only Execution Order

```text
1. Verify baseline schema (migrations 001-005 applied) & record row counts + batting MD5s
2. Apply backend/migrations/006_phase3_schema_expand.sql          [nullable columns, NO DEFAULT]
3. Run   backend/scripts/Migration/backfill_phase3_from_raw.py    [dry-run default -> verify rollback]
4. Run   backend/scripts/Migration/backfill_phase3_from_raw.py --apply
5. Apply backend/migrations/007_phase3_validate_and_aggregates.sql [NOT NULL, NO DEFAULT, CHECKs, empty agg tables]
6. Run   backend/scripts/Analytics/stats_pipeline.py              [dry-run default -> verify rollback]
7. Run   backend/scripts/Analytics/stats_pipeline.py --apply
8. Apply backend/migrations/008_phase3_indexes.sql                [5 non-redundant Phase 3 indexes]
9. Run   ANALYZE;
10. Run  backend/scripts/Verification/verify_against_raw.py       [VERIFY_DATABASE_URL=... read-only check]
```

> **Never rerun `001` after `002`.** Note: `006`, `007`, `008`, `backfill_phase3_from_raw.py`, and `stats_pipeline.py` are all idempotent on clean reruns.

### 10.4 Locking & Maintenance Window Risks

- `006`: brief `ACCESS EXCLUSIVE` locks on `deliveries`, `matches`, `wickets`, `player_match_stats`, `player_career_stats` (bounded by `SET LOCAL lock_timeout = '10s'`).
- `backfill_phase3_from_raw.py`: `SHARE ROW EXCLUSIVE` across `matches`, `deliveries`, `wickets`, `match_innings`, `wicket_fielders`, `match_squads`, `players` (blocks concurrent writes; reads proceed).
- `007`: `SHARE ROW EXCLUSIVE` on parent `players`, then `ACCESS EXCLUSIVE` up front on `matches`, `deliveries`, `wickets`, `match_innings`, `wicket_fielders` (zero mid-transaction lock upgrade; scans `deliveries` to verify `NOT NULL` and CHECK constraints).
- `stats_pipeline.py`: `pg_advisory_xact_lock(hashtext('cricketiq.stats'))`, `SHARE` locks on source tables, reader-safe `DELETE + INSERT` on all 5 aggregate tables, and **`REFRESH MATERIALIZED VIEW player_stats`** (holds `ACCESS EXCLUSIVE` on `player_stats` until `COMMIT`, briefly blocking `/analytics/top-batters` and `/analytics/orange-cap` readers rather than exposing torn snapshots. Note: PostgreSQL *does* allow `REFRESH MATERIALIZED VIEW CONCURRENTLY` inside a transaction block on an already-populated MV with a non-partial unique index, taking `EXCLUSIVE` lock instead; plain refresh is retained because the 741-row MV rebuilds in milliseconds and `CONCURRENTLY` is not currently needed).
- `008`: `SHARE` locks on `wicket_fielders`, `player_bowling_match_stats`, `player_bowling_career_stats`, `player_fielding_career_stats`, `match_innings`.
- Any lock wait exceeding `10s` aborts atomically; retry during a quiet window.

### 10.5 Per-Stage Failure Recovery & Rollback Strategy

| Failed Stage | Impact | Recovery |
|---|---|---|
| `006` fails | Transactional DDL rolls back completely | Fix prerequisite/lock contention and rerun `006` |
| `backfill_phase3` fails (dry-run or `--apply`) | Transaction rolls back; new extras stay `NULL`, `match_innings`/`wicket_fielders` unchanged | Inspect mismatch/missing raw file; **do not** run `007` until backfill commits cleanly |
| `007` fails | Transactional abort; schema stays at post-backfill `006` state | Resolve reported NULL/cardinality/position issue; rerun `007` |
| `stats_pipeline` fails | Transactional rollback; previous batting tables & `player_stats` preserved intact | Investigate `ReconciliationError`; rerun dry-run then `--apply` |
| `008` fails | Transactional rollback; data & aggregates unaffected | Resolve lock/index conflict; rerun `008` |
| Post-rollout severe regression | Restore from the verified pre-migration `pg_dump -Fc` backup (or Neon point-in-time branch restore if available) | Existing `4aa4a0b` backend remains compatible with post-`008` schema, so DB rollback is only required for data/corruption defects |

### 10.6 Post-Migration Reconciliation & Backend Deployment Prerequisites

- `verify_against_raw.py` must print `RESULT: PASS` (`0` mismatches across `1,243` matches, `295,732` deliveries, `2,514` innings, `14,705` wickets, `11,266` fielders, `19,111` PMS, `809` PCS, `14,700` PBMS, `576` PBCS, `685` PFCS, `741` `player_stats` MV, `YS Chahal` & `V Kohli` benchmarks, and existing API checks).
- Run live API smoke tests against deployed `4aa4a0b` (dashboard counts, `/players`, `/matches`, profiles, comparisons, leaderboards, regular & Super Over scorecards).
- **Future backend deployment prerequisites:** New Phase 3 API code must only deploy **after** steps `1`–`10` pass on production Neon; any future write/ETL workflow must explicitly supply `noballs, byes, legbyes, penalty` and `scheduled_overs, outcome_type` (no `DEFAULT 0`).

## 11. Step 3G.2B — Exact Wicket Identity (Local Rehearsal)

This section extends the historical sequence without changing migrations `001`–`008`. The current production schema must first be inspected and reconciled against the post-`005` assumptions in Section 10. Production Neon access and rollout were **not** part of Step 3G.2B.

### Identity and loading stages

- Each delivery is identified by `(match_id, innings_number, delivery_seq)` where the one-based sequence comes from raw array order. `actual_delivery`/`ball_number` is a repeatable label after wides or no-balls.
- Each wicket event is identified by `(match_id, innings_number, delivery_seq, wicket_event_seq)` where the last value is its one-based index in that delivery's `wickets[]` array. The existing `wicket_id` remains the primary key and all `wicket_fielders` rows retain their `wicket_id`.
- Historical extraction and `backfill_phase3_from_raw.py` run after `006` and before `009`; they use the old seven-field wicket key only for that historical stage. The Phase 3 backfill explicitly rejects post-`009` schemas.
- `extract_wickets.py` emits both exact sequence columns in `wickets.csv` and `wicket_fielders.csv`. `load_wickets_identity_csv.load_identity_csv(cur, wickets_csv, fielders_csv)` is an identity-aware **initial** wicket load for matches with deliveries, players, and match squads already present on a post-`011` schema. It rejects stale headers and invalid references within a savepoint. There is no complete incremental production importer in this checkpoint.
- `stats_pipeline.py` checks whether wicket identity is absent (historical pre-`009`) or fully enforced (post-`011`). It refuses partial stages. The historical dismissed-only label fallback is used only before `009`; after `011`, it uses exact `wickets.delivery_seq`.

### Local rehearsal and recovery

The authorized rehearsal database is `cricketiq_wicket_identity_rehearsal_3g2b`. It must never be added to `backend/tests/db_safety.py` or used by destructive pytest fixtures. Acceptance, clone, and historical rehearsal databases remain preserved. Validate the local server/port/user, target absence, backup checksum, and restore counts before any migration. The local backup created on 2026-12-31 is `backups/cricketiq_phase3_acceptance_pre_wicket_identity_20261231_131643.dump`, SHA-256 `de2c42e2e8a6276a1b33cfb9b80f5e5b749f2c35863496d6f66a4de9768710ee`. It is a `pg_dump -Fc --no-owner --no-acl` of the read-only acceptance source; restore used `pg_restore --exit-on-error --single-transaction --no-owner --no-acl` into the newly created database. Keep this backup and never restore over a preserved database.

After independently verifying the exact target URL and taking pre-stage snapshots:

```text
psql -X -v ON_ERROR_STOP=1 "$WICKET_IDENTITY_DATABASE_URL" -f backend/migrations/009_wicket_identity_expand.sql
WICKET_IDENTITY_DATABASE_URL=... python3 backend/scripts/Migration/backfill_wicket_identity_from_raw.py
WICKET_IDENTITY_DATABASE_URL=... python3 backend/scripts/Migration/backfill_wicket_identity_from_raw.py --apply --expected-manifest-sha256 <dry-run-hash>
psql -X -v ON_ERROR_STOP=1 "$WICKET_IDENTITY_DATABASE_URL" -f backend/migrations/010_wicket_identity_constraints.sql
psql -X -v ON_ERROR_STOP=1 "$WICKET_IDENTITY_DATABASE_URL" -f backend/migrations/011_wicket_identity_validate.sql
```

Set `WICKET_IDENTITY_DATABASE_URL` explicitly to an approved **local** target; the script does not load `.env`. Do not put credentials into logs or source control. `011` contains three explicit `BEGIN`/`COMMIT` validation stages; use `psql -v ON_ERROR_STOP=1` or a runner that stops on the first error and preserves those transaction boundaries. The repository's test setup executes these SQL files through an autocommit psycopg2 cursor and exercises historical and enforced stages separately.

Migration `009` adds nullable columns with no defaults. `010` requires a complete raw backfill and adds the unique event key, positive/non-null checks, and `NO ACTION` composite FK without validating the two checks/FK immediately. `011` validates them before setting final `NOT NULL` flags on delivery and wicket positions. The existing `uq_deliveries_position` index supports the FK; there is no extra delivery index. `009` and `010` use explicit bounded transactions; `011` has three separately committed stages. Reruns are intended to be idempotent. A failed stage rolls back its transaction; after inspecting the reported data/catalog conflict, rerun that stage without dropping historical data or constraints. If a severe local rehearsal issue requires restoration, verify a *new absent local database name*, restore the checked backup there, and compare row counts/checksums. Never overwrite acceptance, clone, or historical rehearsal.

The backfill locks `matches`, `deliveries`, `wickets`, `wicket_fielders`, `match_squads`, `players` in that fixed order with `SHARE ROW EXCLUSIVE`, and a 10-second lock timeout. It checks all raw files and every existing delivery, wicket, registry ID, and fielder relationship before updating only missing identities in one transaction. `010` takes `ACCESS EXCLUSIVE` on deliveries then wickets; `011` validates before final short `ACCESS EXCLUSIVE` `SET NOT NULL` operations. Local stage wall times and relation growth must be measured on the actual target; do not extrapolate them to production Neon. A raw source revision after the approved manifest dry-run aborts `--apply`; a new raw revision requires a fresh review and dry-run.

Before eventual production rollout, obtain explicit approval, verify the production baseline/schema and raw file revision, measure storage headroom and lock contention, take a fresh production backup, coordinate all writers to supply exact identities, apply the migrations in order, run all independent verifiers, and deploy identity-aware backend readers only after `011` succeeds. The old backend's future write behavior under the final constraints is unverified; rollback must be planned as a coordinated database/application restore, never an automatic destructive down migration.

## 12. Step 3G.3 — Local Read-Only Performance Benchmark Reproduction

Use `backend/scripts/Verification/benchmark_step3g3.py` only against the explicitly validated local read-only `cricketiq_wicket_identity_rehearsal_3g2b` database. Store JSON evidence outside the repository under `~/Backups/CricketIQ/`; the script creates a unique output file with owner-only permissions and terminates its isolated single-worker Uvicorn server on exit:

```bash
VERIFY_DATABASE_URL=postgresql://sriram@localhost:5432/cricketiq_wicket_identity_rehearsal_3g2b \
  python3 backend/scripts/Verification/benchmark_step3g3.py \
  --output ~/Backups/CricketIQ/step3g3_check_YYYYMMDD_HHMMSS.json --warmup 3 --iterations 20
```

- The launcher verifies the actual local database identity. The benchmark-only ASGI entry point checks read-only mode, user, database, loopback address and port on every SQLAlchemy checkout. The server binds to loopback; readiness checks require the launched PID to own the listening port. Request timeouts, workload bounds and an RSS stop condition apply. Output paths must not already exist.
- Row counts and ordered projection checksums are asserted identical before and after the run. The new 17-table set includes `players`, `match_squads`, team and venue aliases, source deliveries/wickets, and derived aggregates; `last_updated` is excluded only from the three career aggregate projections. The earlier 11-table evidence cannot be retroactively expanded.
- For the bounded mixed-workload stability check, use `--stability-only --stability-seconds 60` with a unique output path. This runs concurrency 8 and 16 for approximately 60 seconds each. The JSON records API-server RSS separately from benchmark client/PostgreSQL, connection samples, request outcomes and latency distributions. A connection count from `pg_stat_activity` includes other local clients; it is not an isolated pool size measurement.
- The complete raw phase verifier `reconcile_step3g_identity_phase.py` uses the raw match registry, deliveries, wickets and independent phase classification for every eligible player's career and applicable player-season batting and bowling response. It uses persisted `matches.season` only for the season label. Run it with an explicit rehearsal `VERIFY_DATABASE_URL`; it does not write to the database.
- Do **not** commit benchmark JSON artifacts or local database dumps into the repository.
- Local macOS RSS and loopback PostgreSQL latencies do **not** reflect Render 512 MB Linux container memory accounting or Neon network RTT/cold starts.

## 13. Step 3G.4 — Final Backend Acceptance & Step 3J Rollout Readiness

Completed locally on `phase-3/advanced-player-analytics` at HEAD `f81c22d` using an isolated pinned Python `3.14.0` virtual environment installed strictly from `backend/requirements-dev.txt` (`pip check`: no broken requirements).

### Key Verified Findings

- **Pinned-environment test suite (`cricketiq_phase3_test`):** `567 passed, 2 warnings in 15.02s`. Two warnings observed:
  1. Existing `StarletteDeprecationWarning`: using `httpx` with `starlette.testclient` (`httpx2` suggested).
  2. Pinned-environment `PytestRemovedIn10Warning`: `anyio==4.14.2` imports `_pytest.python.CallSpec2` under `pytest==9.2.0`.
- **Canonical OpenAPI & 78-endpoint runtime checks:** OpenAPI SHA-256 `f611adb8ba131ada2d45458bddfc22fe148084e4646f4dae9a8ab93dbc450338` matches `f81c22d`; `78/78` public endpoints have explicit response models and returned HTTP `200`; `9/9` negative/CORS edge cases passed on both `cricketiq_wicket_identity_rehearsal_3g2b` and `cricketiq_step3g4_rehearsal_005_011`.
- **PostgreSQL connection-pool investigation:** SQLAlchemy `QueuePool` strictly enforced its default ceiling of `15` client connections (`pool_size=5, max_overflow=10`) with zero leaks (`0` sessions after shutdown). Monitoring counts above `15` (`19` in Step 3G.3, up to `22` at `c=16`) were caused by querying `pg_stat_activity` without filtering `backend_type = 'client backend'`; PostgreSQL parallel workers inherit `application_name` and `state = 'active'`. Direct evidence confirmed `client backend` (`leader_pid = NULL`) alongside `parallel worker` (`leader_pid = <parent_pid>`).
- **Reproducible benchmark provenance (`a09ad1a` vs `f81c22d`):** Exported via `git archive` and run in the identical pinned venv with identical `f81c22d` harness (`benchmark_step3g3.py` SHA-256 `4befd1a6f4f0f7cc3a319c7038e1d770ed59cb4f2cbc0c1b1cd1c2598dfdcf5d`). `17/17` ordered table checksums and `61/61` response digests matched identically; `bat.phases[high]` p95 improved `184.53 ms → 14.66 ms` (`12.59×`), `bowl.phases[high]` `155.00 ms → 35.71 ms` (`4.34×`), `bat.matchups.max200[high]` `101.60 ms → 66.63 ms` (`1.52×`), `bowl.matchups.max200[high]` `57.81 ms → 41.10 ms` (`1.41×`).
- **Full-data migration rehearsal (`cricketiq_step3g4_rehearsal_005_011`):** Restored cleanly from `neon-production-20261230-170253-compatible.sql` (SHA-256 `bc2b7ed51bf7fc0a8b517109bee66a1b9c61ec9a16a1a43af5a65b9071ff99bb`, confirmed **post-`001` / pre-`002`–`005`**). Applied `002`–`005` (skipped `001`), verified post-`005` baseline (`79,353,535 B`), then executed `006` → `backfill_phase3_from_raw` (dry-run rollback + `--apply`) → `007` → `stats_pipeline` (dry-run rollback + `--apply`) → `008` + `ANALYZE` → `009` → `backfill_wicket_identity_from_raw` (dry-run rollback + `--apply`, manifest SHA-256 `9973a51d53efcd6bd02a3169f5394a6cf7e3915d955cd2ecfaf79bd240919cc0`) → `010` → `011` → idempotent reruns (`002`–`011`, all `+0 B` DB delta). Final DB size: `207,705,791 B` (~`198.08 MiB`). Note: `backfill_phase3_from_raw` dry-run generates `~64 MB` MVCC bloat / `~185.6 MB` WAL before rolling back.
- **Unrecorded local metrics carried forward to Step 3J:** Exact per-migration lock-hold durations and fresh pinned-environment benchmark maximum RSS were not included in the final consolidated Step 3G.4 report and must be measured/verified separately where relevant during Step 3J.
- **Cross-database parity & independent reconciliation:** `17/17` ordered table checksums in `cricketiq_step3g4_rehearsal_005_011` matched `cricketiq_wicket_identity_rehearsal_3g2b` (`EXACT_MATCH`). All `8/8` independent raw reconciliation scripts exited `0` (`RESULT: PASS`, `0` mismatches) on both databases.

### Step 3J Production Rollout Prerequisites (Not Executed)

1. Explicit user approval before any production Neon/Render access.
2. Fresh production `pg_dump -Fc` backup + Neon restore point, verified locally.
3. Confirm live production Neon migration state (`001`–`005`), actual Neon storage limits, WAL retention, temporary storage, and migration headroom (the `300 MB` free headroom figure is a **preliminary planning estimate only**, not a verified sufficient capacity threshold), plus Render Python runtime (`3.14.0`).
4. Run `006` → `backfill_phase3_from_raw` → `007` → `stats_pipeline` → `008` + `ANALYZE` → `009` → `backfill_wicket_identity_from_raw` (dry-run → `--apply --expected-manifest-sha256`) → `010` → `011` in a quiet maintenance window; verify with all `8` read-only reconcilers before deploying Phase 3 backend code.
5. Production database restoration is a **coordinated recovery operation requiring separate explicit approval**, not an automatic consequence of reverting backend code. Keep rollback planning as a coordinated Neon restore-point/backup restore paired with the previous Render deployment (`4aa4a0b`); do not use destructive down migrations.
