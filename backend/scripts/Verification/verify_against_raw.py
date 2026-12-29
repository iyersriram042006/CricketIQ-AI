"""Read-only check of a repaired database and its API against data/raw.

Shares no code with the extractors, backfill or pipeline.
Usage: VERIFY_DATABASE_URL=... python backend/scripts/Verification/verify_against_raw.py
"""
import glob
import json
import os
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
URL = os.environ["VERIFY_DATABASE_URL"]
os.environ["DATABASE_URL"] = URL
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
import psycopg2  # noqa: E402
from app.main import app  # noqa: E402
from app.db.database import engine  # noqa: E402
from app.api.analytics.stats import _bowler_table  # noqa: E402

CREDITED = {"bowled", "caught", "caught and bowled", "lbw", "stumped", "hit wicket"}
FIELDS = "runs balls fours sixes out dots ones twos threes".split()
FAILURES = []


def check(label, expected, actual):
    ok = expected == actual
    if not ok:
        FAILURES.append(label)
    return ok


def report(label, total, bad):
    print(f"{label}: checked {total}, mismatches {bad}")
    if bad:
        FAILURES.append(label)


raw = {int(Path(f).stem): json.load(open(f)) for f in glob.glob(str(ROOT / "data/raw/*.json"))}
conn = psycopg2.connect(
    URL,
    connect_timeout=30,
    keepalives=1,
    keepalives_idle=30,
    keepalives_interval=10,
    keepalives_count=3,
    options="-c statement_timeout=600000",
)
conn.set_session(readonly=True)
cur = conn.cursor()


def q(sql, *args):
    global conn, cur
    try:
        cur.execute(sql, args)
        return cur.fetchall()
    except (psycopg2.OperationalError, psycopg2.InterfaceError):
        try:
            conn.close()
        except Exception:
            pass

        conn = psycopg2.connect(
            URL,
            connect_timeout=30,
            keepalives=1,
            keepalives_idle=30,
            keepalives_interval=10,
            keepalives_count=3,
            options="-c statement_timeout=600000",
        )
        conn.set_session(readonly=True)
        cur = conn.cursor()

        cur.execute(sql, args)
        return cur.fetchall()


print("raw files:", len(raw))

# ---- matches
rows = q("SELECT match_id, match_date::text, match_winner FROM matches")
report("match ids", len(raw), len(set(raw) ^ {r[0] for r in rows}))
report("match dates", len(rows), sum(d != raw[m]["info"]["dates"][0] for m, d, _ in rows))
outcome = lambda m: raw[m]["info"]["outcome"]
report("match winners", len(rows), sum(
    w != (outcome(m).get("winner") or outcome(m).get("eliminator") or "No Result") for m, _, w in rows))
for m, _, w in sorted(rows):
    if "eliminator" in outcome(m):
        print(f"  super over {m}: raw={outcome(m)['eliminator']} | db={w}")
print("multi-date matches (first date used):", sorted(m for m in raw if len(raw[m]["info"]["dates"]) > 1))

# ---- deliveries, one by one
expected = {}
for m, data in raw.items():
    for n, inn in enumerate(data["innings"], 1):
        position = 0
        for over in inn["overs"]:
            for b in over["deliveries"]:
                position += 1
                expected[(m, n, position)] = (
                    over["over"], int(b["actual_delivery"].split(".")[1]), inn["team"], b["batter"],
                    b["non_striker"], b["bowler"], b["runs"]["batter"], b["runs"]["extras"],
                    b["runs"]["total"], b.get("extras", {}).get("wides", 0),
                    b["runs"].get("non_boundary", False))
stored, ids = {}, {}
for r in q("""SELECT match_id, innings_number, delivery_seq, delivery_id, over_number, ball_number,
              batting_team, batter, non_striker, bowler, batter_runs, extras_runs, total_runs, wides,
              non_boundary FROM deliveries"""):
    stored[r[:3]], ids[r[:3]] = r[4:], r[3]
print("deliveries raw/db:", len(expected), len(stored))
report("unmatched raw deliveries", len(expected), len(set(expected) - set(stored)))
report("unmatched database rows", len(stored), len(set(stored) - set(expected)))
report("delivery fields by position", len(expected), sum(expected[k] != stored.get(k) for k in expected))

flag_raw = sorted(k for k, v in expected.items() if v[-1])
flag_db = sorted(k for k, v in stored.items() if v[-1])
report("non_boundary positions", len(flag_raw), len(set(flag_raw) ^ set(flag_db)))
ordinary = sum(1 for k, v in stored.items() if v[-1] and not expected[k][-1])
report("ordinary deliveries flagged", len(stored) - len(flag_raw), ordinary)
twins = Counter((k[0], k[1]) + v[:-1] for k, v in expected.items())
print("non_boundary rows (match, innings, position, delivery_id, over.ball, batter, runs, content twins):")
for k in flag_raw:
    v = expected[k]
    print(f"  {k[0]} {k[1]} {k[2]:>3} {ids.get(k)} {v[0]}.{v[1]} {v[3]} {v[6]} {twins[(k[0], k[1]) + v[:-1]] - 1}"
          f" {'OK' if stored.get(k) == v else 'FAIL'}")

# ---- wickets and extras
w_raw, e_raw = Counter(), Counter()
for (m, data) in raw.items():
    for n, inn in enumerate(data["innings"], 1):
        for over in inn["overs"]:
            for b in over["deliveries"]:
                ball = int(b["actual_delivery"].split(".")[1])
                for w in b.get("wickets", []):
                    w_raw[(m, n, over["over"], ball, w["player_out"], b["bowler"], w["kind"])] += 1
                for t, value in b.get("extras", {}).items():
                    e_raw[(m, n, over["over"], ball, t, value)] += 1
w_db = Counter(q("SELECT match_id, innings_number, over_number, ball_number, batter_out, bowler, kind_of_wicket FROM wickets"))
e_db = Counter(q("SELECT match_id, innings_number, over_number, ball_number, extra_type, extra_runs FROM extras_breakdown"))
report("wicket rows", sum(w_raw.values()), sum(((w_raw - w_db) + (w_db - w_raw)).values()))
report("extras rows", sum(e_raw.values()), sum(((e_raw - e_db) + (e_db - e_raw)).values()))
print("penalty_runs innings:", sum("penalty_runs" in i for d in raw.values() for i in d["innings"]))

# ---- squads
squad_raw, kinds, inactive, overlap, xi_bad = set(), Counter(), Counter(), 0, 0
for m, data in raw.items():
    info, reg = data["info"], data["info"]["registry"]["people"]
    came_on, active = set(), set()
    for inn in data["innings"]:
        for over in inn["overs"]:
            for b in over["deliveries"]:
                active |= {b["batter"], b["non_striker"], b["bowler"]}
                for w in b.get("wickets", []):
                    active.add(w["player_out"])
                    active |= {f["name"] for f in w.get("fielders", []) if "name" in f and not f.get("substitute")}
                came_on |= {r["in"] for r in b.get("replacements", {}).get("match", [])}
    officials = {reg[n] for names in info.get("officials", {}).values() for n in names if n in reg}
    for team, names in info["players"].items():
        xi_bad += len([n for n in names if n not in came_on]) != 11
        for name in names:
            squad_raw.add((m, team, reg[name], name))
            kind = "substitute who came on" if name in came_on else "starting XI"
            kinds[kind] += 1
            inactive[kind] += name not in active
            overlap += reg[name] in officials
squad_db = set(q("SELECT match_id, team_name, player_id, player_name FROM match_squads"))
report("match_squads rows", len(squad_raw), len(squad_raw ^ squad_db))
print("  listed:", dict(kinds), "| no bat/bowl/field event:", dict(inactive))
print("  teams whose starting list is not 11:", xi_bad, "| listed players who are also officials:", overlap)

# ---- expected statistics, by player ID
pms, apps = {}, defaultdict(set)
bowled, wickets = defaultdict(set), Counter()
for m, data in raw.items():
    reg = data["info"]["registry"]["people"]
    for names in data["info"]["players"].values():
        for n in names:
            apps[reg[n]].add(m)
    for inn in data["innings"]:
        if inn.get("super_over"):
            continue
        for over in inn["overs"]:
            for b in over["deliveries"]:
                for n in (b["batter"], b["non_striker"]):
                    pms.setdefault((m, reg[n]), dict.fromkeys(FIELDS, 0))
                r = pms[(m, reg[b["batter"]])]
                runs, legal = b["runs"]["batter"], "wides" not in b.get("extras", {})
                edge = not b["runs"].get("non_boundary")
                r["runs"] += runs
                r["balls"] += legal
                r["fours"] += runs == 4 and edge
                r["sixes"] += runs == 6 and edge
                r["dots"] += legal and runs == 0
                r["ones"] += runs == 1
                r["twos"] += runs == 2
                r["threes"] += runs == 3
                bowled[reg[b["bowler"]]].add(m)
                for w in b.get("wickets", []):
                    out = pms.setdefault((m, reg[w["player_out"]]), dict.fromkeys(FIELDS, 0))
                    if w["kind"] not in ("retired hurt", "retired not out"):
                        out["out"] = 1
                    if w["kind"] in CREDITED:
                        wickets[reg[b["bowler"]]] += 1
got = {(r[0], r[1]): dict(zip(FIELDS, map(int, r[2:]))) for r in q(
    'SELECT match_id, player_id, runs, balls_faced, fours, sixes, "out", dot_balls, singles, doubles, triples FROM player_match_stats')}
missing = set(pms) - set(got)
extra = set(got) - set(pms)
diffs = []

for key in sorted(set(pms) & set(got)):
    for field in FIELDS:
        if pms[key][field] != got[key][field]:
            diffs.append((key, field, pms[key][field], got[key][field]))

bad_keys = missing | extra | {item[0] for item in diffs}

print("PMS missing rows:", len(missing), list(sorted(missing))[:10])
print("PMS extra rows:", len(extra), list(sorted(extra))[:10])
print("PMS differing fields:", len(diffs))

for item in diffs[:30]:
    print("PMS DIFF:", item)

report("player_match_stats rows", len(pms), len(bad_keys))

career = {p: {"matches": len(a), "innings": 0, "outs": 0, "runs": 0, "balls": 0, "ducks": 0, "hs": None}
          for p, a in apps.items()}
for (m, p), r in pms.items():
    c = career[p]
    c["innings"] += 1
    c["outs"] += r["out"]
    c["runs"] += r["runs"]
    c["balls"] += r["balls"]
    c["ducks"] += r["out"] and r["runs"] == 0
    c["hs"] = r["runs"] if c["hs"] is None else max(c["hs"], r["runs"])
ratio = lambda a, b: None if not b else a / b
close = lambda a, b: (a is None and b is None) or (a is not None and b is not None and abs(float(a) - b) <= 0.0051)

engine.dispose()
client = TestClient(app)


def get(url, **params):
    response = client.get(url, params=params)
    assert response.status_code == 200, (url, response.status_code)
    return response.json()


bad = Counter()
for p, c in career.items():
    a = get(f"/players/{p}/career")
    bad["career"] += not (all(a[x] == c[y] for x, y in (("matches", "matches"), ("innings", "innings"), ("runs", "runs"),
                          ("balls_faced", "balls"), ("ducks", "ducks"), ("highest_score", "hs")))
                          and close(a["average"], ratio(c["runs"], c["outs"]))
                          and close(a["strike_rate"], ratio(100 * c["runs"], c["balls"])))
alias_team = dict(q("SELECT original_name, canonical_name FROM team_aliases"))
alias_venue = dict(q("SELECT original_name, canonical_name FROM venue_aliases"))
groups = {"season-stats": defaultdict(list), "venues": defaultdict(list), "opponents": defaultdict(list)}
for (m, p), r in pms.items():
    info = raw[m]["info"]
    reg = info["registry"]["people"]
    side = next(t for t, names in info["players"].items() if p in {reg[n] for n in names})
    other = next(t for t in info["teams"] if t != side)
    groups["season-stats"][(p, str(info["season"]))].append(r)
    groups["venues"][(p, alias_venue.get(info["venue"], info["venue"]))].append(r)
    groups["opponents"][(p, alias_team.get(other, other))].append(r)
for path, name in (("season-stats", "season"), ("venues", "venue"), ("opponents", "opponent")):
    api = {p: {r[name]: r for r in get(f"/players/{p}/{path}")} for p in career}
    wrong = 0
    for (p, key), rs in groups[path].items():
        a = api[p].get(key)
        runs, outs = sum(r["runs"] for r in rs), sum(r["out"] for r in rs)
        wrong += not (a and a["runs"] == runs and a["innings"] == len(rs)
                      and close(a["average"], ratio(runs, outs))
                      and close(a["strike_rate"], ratio(100 * runs, sum(r["balls"] for r in rs))))
    report(f"API {path} groups", len(groups[path]), wrong + bad[path])
report("API career", len(career), bad["career"])

# ---- bowlers
names = dict(q("SELECT player_id, player_name FROM players"))
with Session(create_engine(URL.replace("postgresql://", "postgresql+psycopg2://"))) as db:
    table = _bowler_table(db, limit=100000)
want = Counter((names[p], n, len(bowled[p])) for p, n in (+wickets).items())
have = Counter((r["bowler"], r["wickets"], r["matches"]) for r in table)
report("bowler wickets and matches", sum(want.values()), sum(((want - have) + (have - want)).values()))

# ---- scorecards
wrong = Counter()
for m, data in raw.items():
    card = get(f"/matches/{m}/scorecard")
    for n, (inn, shown) in enumerate(zip(data["innings"], card["innings"]), 1):
        total = sum(b["runs"]["total"] for o in inn["overs"] for b in o["deliveries"])
        fallen = sum(w["kind"] not in ("retired hurt", "retired not out")
                     for o in inn["overs"] for b in o["deliveries"] for w in b.get("wickets", []))
        last = inn["overs"][-1]
        legal = sum(not {"wides", "noballs"} & set(b.get("extras", {})) for b in last["deliveries"])
        complete = legal >= 6 or str(last["over"]) in inn.get("miscounted_overs", {})
        overs = f"{last['over'] + 1}.0" if complete else f"{last['over']}.{legal}"
        wrong["runs"] += shown["runs"] != total
        wrong["wickets"] += shown["wickets"] != fallen
        wrong["overs"] += shown["overs"] != overs
    wrong["innings"] += len(card["innings"]) != len(data["innings"])
for key in ("innings", "runs", "wickets", "overs"):
    report(f"scorecard {key}", 1243 if key == "innings" else 2514, wrong[key])

# ---- teams
teams = defaultdict(lambda: {"matches": 0, "wins": 0, "nr": 0})
for m, data in raw.items():
    o = outcome(m)
    winner = o.get("winner") or o.get("eliminator")
    for t in data["info"]["teams"]:
        e = teams[alias_team.get(t, t)]
        e["matches"] += 1
        e["wins"] += bool(winner) and alias_team.get(winner, winner) == alias_team.get(t, t)
        e["nr"] += not winner
wrong = 0
for team, e in teams.items():
    a = get(f"/teams/{team}")
    wrong += not ((a["matches"], a["wins"], a["no_results"]) == (e["matches"], e["wins"], e["nr"])
                  and close(a["win_percentage"], ratio(100 * e["wins"], e["matches"] - e["nr"])))
report("team records and win percentage", len(teams), wrong)

# ---- batter versus bowler (random sample)
pairs = defaultdict(lambda: [0, 0, 0])
for m, data in raw.items():
    reg = data["info"]["registry"]["people"]
    for inn in data["innings"]:
        if inn.get("super_over"):
            continue
        for o in inn["overs"]:
            for b in o["deliveries"]:
                e = pairs[(reg[b["batter"]], reg[b["bowler"]])]
                e[0] += "wides" not in b.get("extras", {})
                e[1] += b["runs"]["batter"]
                for w in b.get("wickets", []):
                    if w["kind"] in CREDITED:
                        pairs[(reg[w["player_out"]], reg[b["bowler"]])][2] += 1
sample = random.Random(1).sample(sorted(pairs), 1500)
wrong = 0
for batter, bowler in sample:
    a = get(f"/players/{batter}/vs-bowler", bowler=bowler)
    wrong += [a["balls"], a["runs"], a["dismissals"]] != pairs[(batter, bowler)]
report(f"vs-bowler sample of {len(pairs)} pairs", len(sample), wrong)

print("\nRESULT:", "PASS" if not FAILURES else f"FAIL {sorted(set(FAILURES))}")
sys.exit(bool(FAILURES))
