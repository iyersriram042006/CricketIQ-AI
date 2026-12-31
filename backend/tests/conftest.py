"""Builds a disposable database: baseline schema -> extractors -> migrations 001-008 -> backfill -> stats.

TEST_DATABASE_URL must name the designated local disposable database.
Only explicitly listed synthetic fixture databases are dropped and recreated.
"""
import csv
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
import psycopg2
from psycopg2 import sql
import pytest

BACKEND = Path(__file__).resolve().parents[1]
for folder in ("", "scripts", "scripts/Analytics", "scripts/Migration", "tests"):
    sys.path.insert(0, str(BACKEND / folder))

from match_data import build  # noqa: E402
from db_safety import (  # noqa: E402
    DESIGNATED_TEST_DATABASE,
    DISPOSABLE_FIXTURE_DATABASES,
    url_for_database,
    validate_disposable_url,
)
from backfill_wicket_identity_from_raw import backfill as backfill_wicket_identity  # noqa: E402

URL = os.environ.get("TEST_DATABASE_URL", "")
try:
    _parts = validate_disposable_url(URL, frozenset({DESIGNATED_TEST_DATABASE}))
except ValueError as exc:
    raise pytest.UsageError(str(exc)) from exc
os.environ["DATABASE_URL"] = URL          # set before the app is imported
os.environ.pop("STATS_DATABASE_URL", None)

TABLES = {  # csv file -> (table, columns in CSV order)
    "matches": (
        "matches",
        "match_id,team_1,team_2,venue,city,season,toss_winner,toss_decision,match_winner,"
        "match_date,scheduled_overs,outcome_type,result_method,eliminator_team",
    ),
    "players": ("players", "player_id,player_name"),
    "match_squads": ("match_squads", "match_id,team_name,player_id,player_name"),
    "deliveries": (
        "deliveries",
        "match_id,innings_number,batting_team,over_number,ball_number,batter,non_striker,"
        "bowler,batter_runs,extras_runs,total_runs,wides,noballs,byes,legbyes,penalty,"
        "non_boundary,delivery_seq",
    ),
    "wickets": (
        "wickets",
        "match_id,innings_number,batting_team,over_number,ball_number,batter_out,bowler,fielder,kind_of_wicket",
    ),
    "extras_breakdown": (
        "extras_breakdown",
        "match_id,innings_number,over_number,ball_number,extra_type,extra_runs",
    ),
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
    """Drop and recreate one explicitly approved local synthetic database."""
    target_url = _validated_fixture_url(name)
    admin = psycopg2.connect(url_for_database(_parts, "postgres"))
    admin.autocommit = True
    try:
        with admin.cursor() as cur:
            cur.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))
            cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    finally:
        admin.close()
    return target_url


def _validated_fixture_url(name):
    # Check the actual DROP/CREATE target before opening the admin connection.
    target_url = url_for_database(_parts, name)
    try:
        validate_disposable_url(target_url, DISPOSABLE_FIXTURE_DATABASES)
    except ValueError as exc:
        raise pytest.UsageError(str(exc)) from exc
    return target_url


def drop_disposable_database(name):
    """Drop an explicitly approved fixture database during test cleanup."""
    _validated_fixture_url(name)
    admin = psycopg2.connect(url_for_database(_parts, "postgres"))
    admin.autocommit = True
    try:
        with admin.cursor() as cur:
            cur.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))
    finally:
        admin.close()


MIGRATION = BACKEND / "migrations/001_analytics_repair.sql"
MIGRATION_002 = BACKEND / "migrations/002_schema_integrity.sql"
MIGRATION_003 = BACKEND / "migrations/003_wicket_constraint.sql"
MIGRATION_004 = BACKEND / "migrations/004_statistics_integrity.sql"
MIGRATION_005 = BACKEND / "migrations/005_indexes.sql"
MIGRATION_006 = BACKEND / "migrations/006_phase3_schema_expand.sql"
MIGRATION_007 = BACKEND / "migrations/007_phase3_validate_and_aggregates.sql"
MIGRATION_008 = BACKEND / "migrations/008_phase3_indexes.sql"
MIGRATION_009 = BACKEND / "migrations/009_wicket_identity_expand.sql"
MIGRATION_010 = BACKEND / "migrations/010_wicket_identity_constraints.sql"
MIGRATION_011 = BACKEND / "migrations/011_wicket_identity_validate.sql"

WICKET_CSV_HEADERS = [
    "Match ID", "Innings Number", "Batting Team", "Over", "Ball Number",
    "Batter Out", "Bowler", "Fielder", "Kind of Wicket",
    "Delivery Sequence", "Wicket Event Sequence",
]


def create_baseline(cur):
    cur.execute((BACKEND / "tests/fixtures/baseline_schema.sql").read_text())
    cur.execute("SET search_path TO public")


def insert_synthetic_delivery_for_wicket(cur, match_id, innings_number, team, over, ball, batter, bowler):
    """Give a synthetic wicket a real referenced delivery in final-schema tests."""
    sequence = over * 10 + ball
    cur.execute(
        "INSERT INTO deliveries (match_id, innings_number, batting_team, over_number, ball_number, "
        "batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides, "
        "noballs, byes, legbyes, penalty, non_boundary, delivery_seq) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,0,0,0,0,0,0,0,0,FALSE,%s)",
        (match_id, innings_number, team, over, ball, batter, batter, bowler, sequence),
    )
    return sequence


def _validate_csv_header(csv_name, header, expected_count):
    expected = WICKET_CSV_HEADERS if csv_name == "wickets" else None
    if len(header) != (len(expected) if expected else expected_count) or (expected and header != expected):
        raise ValueError(
            f"Stale or incompatible {csv_name}.csv schema: got {header!r}. "
            f"Re-run backend/scripts/Extraction/extract_{csv_name}.py to regenerate CSV files."
        )


def _csv_val(col, raw_val):
    if raw_val == "" and col in {
        "venue",
        "city",
        "season",
        "toss_winner",
        "toss_decision",
        "match_winner",
        "match_date",
        "result_method",
        "eliminator_team",
        "fielder",
    }:
        return None
    return raw_val


def build_database(url, project, *, final_identity=True):
    """Build the historical post-008 stage, then optionally enforce 009-011."""
    from backfill_from_raw import backfill
    from backfill_phase3_from_raw import backfill_phase3
    from stats_pipeline import rebuild

    conn = psycopg2.connect(url)
    conn.autocommit = True
    with conn.cursor() as cur:
        create_baseline(cur)
        for mig in (MIGRATION, MIGRATION_002, MIGRATION_003, MIGRATION_004, MIGRATION_005, MIGRATION_006):
            cur.execute(mig.read_text())
        for csv_name, (table, columns) in TABLES.items():
            col_names = columns.split(",")
            with open(project / "data/processed" / f"{csv_name}.csv", newline="") as handle:
                reader = csv.reader(handle)
                header = next(reader, [])
                _validate_csv_header(csv_name, header, len(col_names))
                for row in reader:
                    if len(row) != len(header):
                        raise ValueError(f"Malformed {csv_name}.csv row; re-run extraction")
                    # The historical pre-009 load retains the original columns.
                    # Exact event identities are populated after 009 from raw JSON.
                    values = [_csv_val(c, v) for c, v in zip(col_names, row[:len(col_names)])]
                    marks = ",".join(["%s"] * len(values))
                    cur.execute(f"INSERT INTO {table} ({columns}) VALUES ({marks})", values)
        cur.execute("SELECT team_1 FROM matches UNION SELECT team_2 FROM matches ORDER BY 1")
        for team_id, (team,) in enumerate(cur.fetchall(), start=1):
            cur.execute("INSERT INTO teams VALUES (%s, %s)", (team_id, team))
            cur.execute("INSERT INTO team_aliases VALUES (%s, %s)", (team, team))
        cur.execute("INSERT INTO venues (venue_id, venue_name) VALUES (1, 'New Ground')")
        cur.execute("INSERT INTO venue_aliases VALUES ('Old Ground', 'New Ground')")

    conn.autocommit = False
    with conn.cursor() as cur:
        backfill(cur, str(project / "data" / "raw"))
        backfill_phase3(cur, str(project / "data" / "raw"))
    conn.commit()

    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute(MIGRATION_007.read_text())
        cur.execute(MIGRATION_008.read_text())
    if not final_identity:
        conn.autocommit = False
        with conn.cursor() as cur:
            rebuild(cur)
        conn.commit()
        conn.close()
        return url

    with conn.cursor() as cur:
        cur.execute(MIGRATION_009.read_text())

    conn.autocommit = False
    with conn.cursor() as cur:
        backfill_wicket_identity(cur, project / "data" / "raw")
    conn.commit()

    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute(MIGRATION_010.read_text())
        # 011 contains three explicitly committed stages and must be sent as
        # separate statements under autocommit (psycopg2 accepts the whole script).
        cur.execute(MIGRATION_011.read_text())

    conn.autocommit = False
    with conn.cursor() as cur:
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
