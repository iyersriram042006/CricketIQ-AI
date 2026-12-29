import os
import sys
import json
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))

import psycopg2
from fastapi.testclient import TestClient
from app.main import app
from app.db.database import engine

URL = os.environ["DATABASE_URL"]
RAW_DIR = ROOT / "data" / "raw"

conn = psycopg2.connect(URL, connect_timeout=30)
cur = conn.cursor()
cur.execute("""
    SELECT match_id
    FROM matches
    ORDER BY RANDOM()
    LIMIT 50
""")
match_ids = [str(row[0]) for row in cur.fetchall()]
cur.close()
conn.close()

raw_files = {}
for path in RAW_DIR.rglob("*.json"):
    try:
        data = json.loads(path.read_text())
        if str(data.get("meta", {}).get("data_version")):
            raw_files[path.stem] = data
    except Exception:
        continue

engine.dispose()
client = TestClient(app)

wrong = Counter()
checked = 0

for match_id in match_ids:
    data = raw_files.get(match_id)

    if not data:
        print(f"SKIP: Raw file not found for {match_id}")
        continue

    response = client.get(f"/matches/{match_id}/scorecard")

    if response.status_code != 200:
        print(f"FAIL: {match_id} HTTP {response.status_code}")
        wrong["http"] += 1
        continue

    card = response.json()
    checked += 1

    for inn, shown in zip(data["innings"], card["innings"]):
        total = sum(
            ball["runs"]["total"]
            for over in inn["overs"]
            for ball in over["deliveries"]
        )

        fallen = sum(
            wicket["kind"] not in ("retired hurt", "retired not out")
            for over in inn["overs"]
            for ball in over["deliveries"]
            for wicket in ball.get("wickets", [])
        )

        last = inn["overs"][-1]
        legal = sum(
            not {"wides", "noballs"} & set(ball.get("extras", {}))
            for ball in last["deliveries"]
        )

        complete = legal >= 6 or str(last["over"]) in inn.get("miscounted_overs", {})
        overs = f"{last['over'] + 1}.0" if complete else f"{last['over']}.{legal}"

        wrong["runs"] += shown["runs"] != total
        wrong["wickets"] += shown["wickets"] != fallen
        wrong["overs"] += shown["overs"] != overs

    wrong["innings"] += len(card["innings"]) != len(data["innings"])

    print(f"CHECKED: {match_id}")

client.close()

print("\nRESULT")
print("Matches checked:", checked)

for key in ("innings", "runs", "wickets", "overs", "http"):
    print(f"{key}: {wrong[key]} mismatches")