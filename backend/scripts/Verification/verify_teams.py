
import os
import sys
import glob
import json
from pathlib import Path
from collections import defaultdict
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))

import psycopg2
from fastapi.testclient import TestClient
from app.main import app
from app.db.database import engine

URL = os.environ["DATABASE_URL"]

conn = psycopg2.connect(URL, connect_timeout=30)
cur = conn.cursor()

cur.execute("SELECT original_name, canonical_name FROM team_aliases")
aliases = dict(cur.fetchall())

cur.close()
conn.close()

raw = {
    int(Path(f).stem): json.load(open(f))
    for f in glob.glob(str(ROOT / "data/raw/*.json"))
}

teams = defaultdict(lambda: {"matches": 0, "wins": 0, "nr": 0})

for match_id, data in raw.items():
    outcome = data["info"]["outcome"]
    winner = outcome.get("winner") or outcome.get("eliminator")

    for team in data["info"]["teams"]:
        canonical = aliases.get(team, team)

        teams[canonical]["matches"] += 1
        teams[canonical]["wins"] += (
            bool(winner)
            and aliases.get(winner, winner) == canonical
        )
        teams[canonical]["nr"] += not winner

engine.dispose()
client = TestClient(app)

wrong = 0

for team, expected in sorted(teams.items()):
    response = client.get(f"/teams/{quote(team, safe='')}")

    if response.status_code != 200:
        print(f"FAIL: {team} | HTTP {response.status_code}")
        wrong += 1
        continue

    actual = response.json()

    checks = (
        actual["matches"] == expected["matches"]
        and actual["wins"] == expected["wins"]
        and actual["no_results"] == expected["nr"]
    )

    expected_pct = (
        100 * expected["wins"] / (expected["matches"] - expected["nr"])
        if expected["matches"] != expected["nr"]
        else None
    )

    actual_pct = actual["win_percentage"]

    percentage_ok = (
        actual_pct is None and expected_pct is None
    ) or (
        actual_pct is not None
        and expected_pct is not None
        and abs(float(actual_pct) - expected_pct) <= 0.0051
    )

    if checks and percentage_ok:
        print(f"PASS: {team}")
    else:
        print(f"FAIL: {team}")
        print("Expected:", expected, "Win %:", expected_pct)
        print("Actual:", {
            "matches": actual["matches"],
            "wins": actual["wins"],
            "no_results": actual["no_results"],
            "win_percentage": actual_pct
        })
        wrong += 1

client.close()

print("\nRESULT")
print("Teams checked:", len(teams))
print("Mismatches:", wrong)
print("STATUS:", "PASS" if wrong == 0 else "FAIL")

sys.exit(bool(wrong))
