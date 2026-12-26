# Testing the repair on a disposable local PostgreSQL database

Run from the repository root. Needs PostgreSQL 16 or newer and Python 3.12.
Nothing here touches Neon or Render.

```bash
# Python environment
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements-dev.txt

# A separate local database server on port 55432
initdb -D /tmp/ciq-pg -U postgres --auth=trust
pg_ctl -D /tmp/ciq-pg -o "-p 55432 -k /tmp -c listen_addresses=127.0.0.1" -l /tmp/ciq-pg.log start

# 1. Regression tests (drops and recreates cricketiq_test)
(cd backend && TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/cricketiq_test pytest -q tests)    # needs httpx and pytest from requirements-dev.txt

# 2. Full-data rehearsal on the 4 August backup
createdb -h 127.0.0.1 -p 55432 -U postgres cricketiq_full_test
createuser -h 127.0.0.1 -p 55432 -U postgres sriram
grep -vE '^\\(un)?restrict|transaction_timeout' cricketiq_backup_2026_08_04.sql |
  psql -h 127.0.0.1 -p 55432 -U postgres -d cricketiq_full_test -q -v ON_ERROR_STOP=1

export STATS_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/cricketiq_full_test
psql "$STATS_DATABASE_URL" -v ON_ERROR_STOP=1 -f backend/migrations/001_analytics_repair.sql
python backend/scripts/Migration/backfill_from_raw.py            # dry run
python backend/scripts/Migration/backfill_from_raw.py --apply
python backend/scripts/Analytics/generate_player_match_stats.py          # dry run
python backend/scripts/Analytics/generate_player_match_stats.py --apply
unset STATS_DATABASE_URL

# 3. Read-only verification against data/raw (must end with RESULT: PASS)
VERIFY_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/cricketiq_full_test \
  python backend/scripts/Verification/verify_against_raw.py

# Stop the server when finished
pg_ctl -D /tmp/ciq-pg stop
```

## Expected counts (4 August backup)

| Table or value | Before | After |
|---|---|---|
| player_match_stats rows | 18,768 | 19,111 |
| player_match_stats runs | 382,391 | 381,235 |
| player_career_stats rows | 736 | 809 |
| player_stats rows | 738 | 741 |
| matches marked No Result | 25 | 9 |

## Deployment order (not part of this phase)

Migration, backfill, statistics rebuild, backend, frontend. The new backend needs the new columns.
