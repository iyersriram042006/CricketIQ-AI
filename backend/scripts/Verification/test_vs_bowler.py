import os, sys, glob, json, random
from pathlib import Path
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient
from app.main import app
from app.db.database import engine

raw = {
    int(Path(f).stem): json.load(open(f))
    for f in glob.glob(str(ROOT / "data/raw/*.json"))
}

CREDITED = {"bowled", "caught", "caught and bowled", "lbw", "stumped", "hit wicket"}
pairs = defaultdict(lambda: [0, 0, 0])

for m, data in raw.items():
    reg = data["info"]["registry"]["people"]
    for inn in data["innings"]:
        if inn.get("super_over"):
            continue
        for over in inn["overs"]:
            for b in over["deliveries"]:
                batter, bowler = reg[b["batter"]], reg[b["bowler"]]
                e = pairs[(batter, bowler)]
                e[0] += "wides" not in b.get("extras", {})
                e[1] += b["runs"]["batter"]
                for w in b.get("wickets", []):
                    if w["kind"] in CREDITED:
                        pairs[(reg[w["player_out"]], bowler)][2] += 1

sample = random.Random(1).sample(sorted(pairs), 200)

engine.dispose()
client = TestClient(app)
wrong = 0

for batter, bowler in sample:
    r = client.get(f"/players/{batter}/vs-bowler", params={"bowler": bowler})
    if r.status_code != 200:
        print("HTTP FAIL:", batter, bowler, r.status_code)
        wrong += 1
        continue
    a = r.json()
    expected = pairs[(batter, bowler)]
    actual = [a["balls"], a["runs"], a["dismissals"]]
    if actual != expected:
        print("MISMATCH:", batter, bowler, "expected", expected, "actual", actual)
        wrong += 1

client.close()
print("\nPairs checked:", len(sample))
print("Mismatches:", wrong)
print("STATUS:", "PASS" if wrong == 0 else "FAIL")
sys.exit(bool(wrong))
