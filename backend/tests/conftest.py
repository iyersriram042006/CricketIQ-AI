"""Builds a disposable database: baseline schema -> extractors -> migration -> backfill -> stats.

TEST_DATABASE_URL must point to a local server and a database whose name ends in _test.
That database is dropped and recreated.
"""
import csv
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

import psycopg2
import pytest

BACKEND = Path(__file__).resolve().parents[1]
for folder in ("", "scripts", "scripts/Analytics", "scripts/Migration", "tests"):
    sys.path.insert(0, str(BACKEND / folder))

from match_data import build  # noqa: E402

URL = os.environ.get("TEST_DATABASE_URL", "")
_parts = urlsplit(URL)
if _parts.hostname not in ("localhost", "127.0.0.1") or not _parts.path.endswith("_test"):
    raise pytest.UsageError("TEST_DATABASE_URL must be a local database ending in _test")
os.environ["DATABASE_URL"] = URL          # set before the app is imported
os.environ.pop("STATS_DATABASE_URL", None)

TABLES = {  # csv file -> (table, columns in CSV order)
    "matches": ("matches", "match_id,team_1,team_2,venue,city,season,toss_winner,toss_decision,match_winner,match_date"),
    "players": ("players", "player_id,player_name"),
    "match_squads": ("match_squads", "match_id,team_name,player_id,player_name"),
    "deliveries": ("deliveries", "match_id,innings_number,batting_team,over_number,ball_number,batter,non_striker,bowler,batter_runs,extras_runs,total_runs,wides,non_boundary,delivery_seq"),
    "wickets": ("wickets", "match_id,innings_number,batting_team,over_number,ball_number,batter_out,bowler,fielder,kind_of_wicket"),
    "extras_breakdown": ("extras_breakdown", "match_id,innings_number,over_number,ball_number,extra_type,extra_runs"),
}


def extract(root):
    """Run the real extraction scripts over root/data/raw."""
    shutil.copytree(BACKEND / "scripts", root / "backend" / "scripts")
    scripts = root / "backend" / "scripts" / "Extraction"
    for name in TABLES:
        subprocess.run([sys.executable, str(scripts / f"extract_{name}.py")],
                       cwd=root / "backend", check=True, capture_output=True)
    return root


def recreate(name):
    """Drop and recreate a disposable *_test database; return its URL."""
    assert name.endswith("_test")
    base = _parts.path[1:]
    admin = psycopg2.connect(URL.replace(f"/{base}", "/postgres"))
    admin.autocommit = True
    with admin.cursor() as cur:
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        cur.execute(f'CREATE DATABASE "{name}"')
    admin.close()
    return URL.replace(f"/{base}", f"/{name}")


MIGRATION = BACKEND / "migrations/001_analytics_repair.sql"
MIGRATION_002 = BACKEND / "migrations/002_schema_integrity.sql"
MIGRATION_003 = BACKEND / "migrations/003_wicket_constraint.sql"
MIGRATION_004 = BACKEND / "migrations/004_statistics_integrity.sql"
MIGRATION_005 = BACKEND / "migrations/005_indexes.sql"


def create_baseline(cur):
    cur.execute((BACKEND / "tests/fixtures/baseline_schema.sql").read_text())
    cur.execute("SET search_path TO public")


def build_database(url, project):
    """Baseline schema -> migration -> CSV load -> backfill -> statistics."""
    from backfill_from_raw import backfill
    from stats_pipeline import rebuild

    conn = psycopg2.connect(url)
    conn.autocommit = True
    with conn.cursor() as cur:
        create_baseline(cur)
        cur.execute(MIGRATION.read_text())
        cur.execute(MIGRATION_002.read_text())
        cur.execute(MIGRATION_003.read_text())
        cur.execute(MIGRATION_004.read_text())
        cur.execute(MIGRATION_005.read_text())
        for csv_name, (table, columns) in TABLES.items():
            with open(project / "data/processed" / f"{csv_name}.csv", newline="") as handle:
                reader = csv.reader(handle)
                next(reader)
                for row in reader:
                    marks = ",".join(["%s"] * len(row))
                    cur.execute(f"INSERT INTO {table} ({columns}) VALUES ({marks})", row)
        cur.execute("SELECT team_1 FROM matches UNION SELECT team_2 FROM matches ORDER BY 1")
        for team_id, (team,) in enumerate(cur.fetchall(), start=1):
            cur.execute("INSERT INTO teams VALUES (%s, %s)", (team_id, team))
            cur.execute("INSERT INTO team_aliases VALUES (%s, %s)", (team, team))
        cur.execute("INSERT INTO venues (venue_id, venue_name) VALUES (1, 'New Ground')")
        cur.execute("INSERT INTO venue_aliases VALUES ('Old Ground', 'New Ground')")

    conn.autocommit = False
    with conn.cursor() as cur:
        backfill(cur, str(project / "data" / "raw"))
        rebuild(cur)
    conn.commit()
    conn.close()
    return url


@pytest.fixture(scope="session")
def project(tmp_path_factory):
    """Synthetic raw JSON with hand-calculated answers, plus extracted CSVs."""
    root = tmp_path_factory.mktemp("project")
    (root / "data" / "raw").mkdir(parents=True)
    for match_id, data in build().items():
        (root / "data" / "raw" / f"{match_id}.json").write_text(json.dumps(data))
    return extract(root)


@pytest.fixture(scope="session")
def database(project):
    return build_database(recreate(_parts.path[1:]), project)


@pytest.fixture
def cur(database):
    """A cursor whose changes are always rolled back."""
    conn = psycopg2.connect(database)
    with conn.cursor() as cursor:
        yield cursor
    conn.rollback()
    conn.close()


@pytest.fixture(scope="session")
def client(database):
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app)
