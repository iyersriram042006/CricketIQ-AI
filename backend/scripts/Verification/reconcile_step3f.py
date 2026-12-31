"""Portable read-only independent reconciliation for Step 3F advanced analytics APIs.

Shares NO calculation code with advanced_analytics.py, cricsheet.py, or stats_pipeline.py.

Usage:
  VERIFY_DATABASE_URL=postgresql://user@localhost:5432/cricketiq_phase3_acceptance \
      python3 backend/scripts/Verification/reconcile_step3f.py

Optional flags:
  --include-perf    Also run warm/cold local latency and peak RSS memory checks.
  --raw-dir PATH    Override raw Cricsheet JSON directory (default: <repo>/data/raw).
"""
import argparse
import json
import math
import os
import resource
import subprocess
import sys
import time
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

import psycopg2

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_RAW_DIR = ROOT / "data" / "raw"
CREDITED = {"bowled", "caught", "caught and bowled", "lbw", "stumped", "hit wicket"}
NON_DISMISSALS = {"retired hurt", "retired not out"}
PHASE_ORDER = ("powerplay", "middle", "death")
BENCHMARK_PLAYERS = (
    "V Kohli",
    "RG Sharma",
    "MS Dhoni",
    "AB de Villiers",
    "JJ Bumrah",
    "YS Chahal",
    "SP Narine",
    "Subhransu Senapati",
)


def _with_readonly_option(url: str) -> str:
    normalized = url.replace("postgresql+psycopg2://", "postgresql://", 1)
    parts = urlsplit(normalized)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    existing_opts = query.get("options", "").strip()
    ro_flag = "-c default_transaction_read_only=on"
    if ro_flag not in existing_opts:
        query["options"] = f"{existing_opts} {ro_flag}".strip()
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query, quote_via=quote), parts.fragment))


def _get_readonly_db_url() -> str:
    raw_url = os.environ.get("VERIFY_DATABASE_URL")
    if not raw_url:
        raise SystemExit("Set VERIFY_DATABASE_URL to the read-only target PostgreSQL database.")
    from local_readonly import verified_readonly_url
    return verified_readonly_url()


def _connect_readonly(db_url_ro: str):
    from local_readonly import connect_readonly
    return connect_readonly(db_url_ro)


def r2_val(val) -> float | None:
    if val is None:
        return None
    return float(Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def r2(num: int, den: int) -> float | None:
    if den == 0:
        return None
    return float((Decimal(num) / Decimal(den)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def percentile_cont(values: list[float], p: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    k = (len(s) - 1) * p
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return s[int(k)]
    return s[f] + (s[c] - s[f]) * (k - f)


def stddev_pop(values: list[float]) -> float | None:
    if not values:
        return None
    mean = sum(values) / len(values)
    var = sum((v - mean) ** 2 for v in values) / len(values)
    return math.sqrt(var)


def load_meta(db_url_ro: str):
    conn = _connect_readonly(db_url_ro)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT match_id, innings_number, phase_eligibility, pp_to_over_num, pp_to_ball_seq, pp_to_resolution, is_super_over "
                "FROM match_innings"
            )
            inn_meta = {
                (m, i): {
                    "phase_eligibility": pe,
                    "pp_to_over_num": ppo,
                    "pp_to_ball_seq": ppb,
                    "pp_to_resolution": ppr,
                    "is_super_over": iso,
                }
                for m, i, pe, ppo, ppb, ppr, iso in cur.fetchall()
            }
            cur.execute(
                """
                SELECT p.player_id, p.player_name,
                       EXISTS (SELECT 1 FROM match_squads ms WHERE ms.player_id = p.player_id) AS in_squad,
                       EXISTS (SELECT 1 FROM wicket_fielders wf WHERE wf.fielder_id = p.player_id) AS in_wf
                FROM players p
                ORDER BY p.player_id
                """
            )
            players = cur.fetchall()
    finally:
        conn.close()
    return inn_meta, players


def compute_from_raw(raw_dir: Path, inn_meta: dict):
    # matchup[(bid, wid)] -> dict
    matchups = {}
    bat_phases = defaultdict(lambda: defaultdict(lambda: {"matches": set(), "innings": set(), "runs": 0, "balls_faced": 0, "dismissals": 0, "fours": 0, "sixes": 0, "dot_balls": 0}))
    bowl_phases = defaultdict(lambda: defaultdict(lambda: {"matches": set(), "innings": set(), "legal_balls": 0, "total_deliveries": 0, "runs_conceded": 0, "wickets": 0, "dot_balls": 0, "strict_dot_balls": 0, "fours_conceded": 0, "sixes_conceded": 0, "wides_balls": 0, "wides_runs": 0, "noballs_balls": 0, "noballs_runs": 0}))
    phase_totals = Counter()
    matchup_totals = Counter()

    def get_mu(bid: str, wid: str):
        key = (bid, wid)
        if key not in matchups:
            matchups[key] = {
                "matches": set(),
                "total_deliveries": 0,
                "legal_balls": 0,
                "balls_faced": 0,
                "runs": 0,
                "runs_conceded": 0,
                "dismissals": 0,
                "fours": 0,
                "sixes": 0,
                "batting_dot_balls": 0,
                "bowler_dot_balls": 0,
                "strict_dot_balls": 0,
            }
        return matchups[key]

    json_files = sorted(raw_dir.glob("*.json"))
    for path in json_files:
        mid = int(path.stem)
        with path.open(encoding="utf-8") as fh:
            data = json.load(fh, parse_float=str)
        reg = data["info"]["registry"]["people"]

        for idx, inn in enumerate(data.get("innings", []), start=1):
            if inn.get("super_over") or idx > 2:
                continue
            meta = inn_meta[(mid, idx)]
            is_full20 = meta["phase_eligibility"] == "full_20"
            pp_ov = meta["pp_to_over_num"]
            pp_ball = meta["pp_to_ball_seq"]

            for over in inn.get("overs", []):
                ov_num = int(over["over"])
                for pos, d in enumerate(over.get("deliveries", []), start=1):
                    bid = reg[d["batter"]]
                    wid = reg[d["bowler"]]
                    bruns = int(d["runs"]["batter"])
                    truns = int(d["runs"]["total"])
                    non_bdy = bool(d["runs"].get("non_boundary", False))
                    ex = d.get("extras", {})
                    wides = int(ex.get("wides", 0))
                    noballs = int(ex.get("noballs", 0))
                    is_legal = (wides == 0 and noballs == 0)
                    conceded = bruns + wides + noballs

                    # Matchups (all regular innings)
                    mu = get_mu(bid, wid)
                    mu["matches"].add(mid)
                    mu["total_deliveries"] += 1
                    matchup_totals["total_deliveries"] += 1
                    mu["runs"] += bruns
                    matchup_totals["runs"] += bruns
                    mu["runs_conceded"] += conceded
                    if is_legal:
                        mu["legal_balls"] += 1
                        matchup_totals["legal_balls"] += 1
                        if bruns == 0:
                            mu["bowler_dot_balls"] += 1
                        if truns == 0:
                            mu["strict_dot_balls"] += 1
                    if wides == 0:
                        mu["balls_faced"] += 1
                        if bruns == 0:
                            mu["batting_dot_balls"] += 1
                    if bruns == 4 and not non_bdy:
                        mu["fours"] += 1
                    elif bruns == 6 and not non_bdy:
                        mu["sixes"] += 1

                    # Phase (full_20 cohort only)
                    if is_full20:
                        if ov_num < pp_ov or (ov_num == pp_ov and pos <= pp_ball):
                            phase = "powerplay"
                        elif ov_num >= 15:
                            phase = "death"
                        else:
                            phase = "middle"

                        bp = bat_phases[bid][phase]
                        bp["matches"].add(mid)
                        bp["innings"].add((mid, idx))
                        bp["runs"] += bruns
                        if wides == 0:
                            bp["balls_faced"] += 1
                            if bruns == 0:
                                bp["dot_balls"] += 1
                        if bruns == 4 and not non_bdy:
                            bp["fours"] += 1
                        elif bruns == 6 and not non_bdy:
                            bp["sixes"] += 1

                        wp = bowl_phases[wid][phase]
                        wp["matches"].add(mid)
                        wp["innings"].add((mid, idx))
                        wp["total_deliveries"] += 1
                        wp["runs_conceded"] += conceded
                        phase_totals[f"{phase}_total_deliveries"] += 1
                        phase_totals[f"{phase}_runs_conceded"] += conceded
                        if is_legal:
                            wp["legal_balls"] += 1
                            phase_totals[f"{phase}_legal_balls"] += 1
                            if bruns == 0:
                                wp["dot_balls"] += 1
                            if truns == 0:
                                wp["strict_dot_balls"] += 1
                        if wides > 0:
                            wp["wides_balls"] += 1
                            wp["wides_runs"] += wides
                        if noballs > 0:
                            wp["noballs_balls"] += 1
                            wp["noballs_runs"] += noballs
                        if bruns == 4 and not non_bdy:
                            wp["fours_conceded"] += 1
                        elif bruns == 6 and not non_bdy:
                            wp["sixes_conceded"] += 1

                    for w in d.get("wickets", []):
                        kind = w["kind"]
                        out_id = reg[w["player_out"]]
                        if kind in CREDITED:
                            get_mu(out_id, wid)["dismissals"] += 1
                            matchup_totals["bowler_wickets"] += 1
                            if is_full20:
                                bowl_phases[wid][phase]["wickets"] += 1
                                phase_totals[f"{phase}_wickets"] += 1
                        if is_full20 and kind not in NON_DISMISSALS:
                            bp_o = bat_phases[out_id][phase]
                            bp_o["matches"].add(mid)
                            bp_o["innings"].add((mid, idx))
                            bp_o["dismissals"] += 1

    return len(json_files), matchups, bat_phases, bowl_phases, dict(matchup_totals), dict(phase_totals)


def run_perf(client, db_url_ro: str, vk_id: str, chahal_id: str):
    endpoints = [
        ("batting/matchups (V Kohli)", f"/players/{vk_id}/batting/matchups", {"limit": 50}),
        ("bowling/matchups (YS Chahal)", f"/players/{chahal_id}/bowling/matchups", {"limit": 50}),
        ("batting/phases (V Kohli)", f"/players/{vk_id}/batting/phases", {}),
        ("bowling/phases (YS Chahal)", f"/players/{chahal_id}/bowling/phases", {}),
        ("batting/form (V Kohli)", f"/players/{vk_id}/batting/form", {"limit": 10}),
        ("bowling/form (YS Chahal)", f"/players/{chahal_id}/bowling/form", {"limit": 10}),
        ("batting/consistency (V Kohli)", f"/players/{vk_id}/batting/consistency", {}),
        ("bowling/consistency (YS Chahal)", f"/players/{chahal_id}/bowling/consistency", {}),
    ]
    perf = []
    for label, path, params in endpoints:
        times = []
        payload_bytes = 0
        for _ in range(10):
            t0 = time.perf_counter()
            r = client.get(path, params=params)
            dt = (time.perf_counter() - t0) * 1000.0
            assert r.status_code == 200
            times.append(dt)
            payload_bytes = len(r.content)
        times.sort()
        perf.append({
            "endpoint": label,
            "warm_median_ms": round(times[len(times) // 2], 2),
            "warm_min_ms": round(times[0], 2),
            "warm_max_ms": round(times[-1], 2),
            "payload_bytes": payload_bytes,
        })

    cold_code = (
        "import json, os, sys, time\n"
        "os.environ['DATABASE_URL'] = os.environ['VERIFY_DATABASE_URL_RO']\n"
        f"sys.path.insert(0, {str(ROOT / 'backend')!r})\n"
        "from fastapi.testclient import TestClient\n"
        "from app.main import app\n"
        "path = sys.argv[1]; params = json.loads(sys.argv[2])\n"
        "t0 = time.perf_counter()\n"
        "r = TestClient(app).get(path, params=params)\n"
        "dt = (time.perf_counter() - t0) * 1000.0\n"
        "assert r.status_code == 200\n"
        "print(f'{dt:.2f}')\n"
    )
    sub_env = {**os.environ, "VERIFY_DATABASE_URL_RO": db_url_ro}
    cold = {}
    for label, path, params in endpoints:
        res = subprocess.run(
            [sys.executable, "-c", cold_code, path, json.dumps(params)],
            capture_output=True, text=True, check=True, env=sub_env,
        )
        cold[label] = float(res.stdout.strip())
    rss_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print("PERF:", json.dumps([{**p, "cold_ms": cold[p["endpoint"]]} for p in perf], indent=2))
    print(f"PEAK_RSS_RAW: {rss_kb} (platform-native units)")


def main():
    parser = argparse.ArgumentParser(description="Independent Step 3F advanced analytics reconciliation")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--include-perf", action="store_true")
    args = parser.parse_args()

    db_url_ro = _get_readonly_db_url()
    os.environ["DATABASE_URL"] = db_url_ro
    sys.path.insert(0, str(ROOT / "backend"))
    from fastapi.testclient import TestClient
    from app.main import app

    inn_meta, players = load_meta(db_url_ro)
    file_count, matchups, bat_phases, bowl_phases, matchup_totals, phase_totals = compute_from_raw(
        args.raw_dir, inn_meta
    )
    print(f"Parsed {file_count} raw Cricsheet JSON files independently.")
    print("RAW_MATCHUP_TOTALS:", matchup_totals)
    print("RAW_PHASE_TOTALS:", phase_totals)

    client = TestClient(app)
    by_name = defaultdict(list)
    for pid, pname, in_squad, in_wf in players:
        if in_squad or in_wf:
            by_name[pname].append(pid)

    # 1. Officials-only 404 check + eligible 200 check on all 8 endpoints for all 964 players
    eligible_200 = 0
    officials_404 = 0
    for pid, pname, in_squad, in_wf in players:
        eligible = in_squad or in_wf
        if not eligible:
            for sfx in (
                "batting/matchups", "bowling/matchups",
                "batting/phases", "bowling/phases",
                "batting/form", "bowling/form",
                "batting/consistency", "bowling/consistency",
            ):
                assert client.get(f"/players/{pid}/{sfx}").status_code == 404
            officials_404 += 1
        else:
            eligible_200 += 1

    # 2. Full-data reconciliation on benchmark players (deep: all matchups, phases, form, consistency)
    mismatches = []
    bm_out = {}
    for pname in BENCHMARK_PLAYERS:
        pid = by_name[pname][0]

        # Batting matchups (paginated full list)
        exp_bmu = {}
        for (bid, wid), d in matchups.items():
            if bid == pid:
                exp_bmu[wid] = d
        got_bmu = []
        skip = 0
        while True:
            r = client.get(f"/players/{pid}/batting/matchups", params={"skip": skip, "limit": 200})
            assert r.status_code == 200
            assert int(r.headers["X-Total-Count"]) == len(exp_bmu)
            chunk = r.json()
            got_bmu.extend(chunk)
            if len(chunk) < 200:
                break
            skip += 200
        for row in got_bmu:
            exp = exp_bmu[row["opponent_id"]]
            for k in (
                "total_deliveries", "legal_balls", "balls_faced", "runs",
                "runs_conceded", "dismissals", "fours", "sixes",
                "batting_dot_balls", "bowler_dot_balls", "strict_dot_balls",
            ):
                if row[k] != exp[k]:
                    mismatches.append((pname, "batting/matchups", row["opponent_id"], k, row[k], exp[k]))
            if row["matches"] != len(exp["matches"]):
                mismatches.append((pname, "batting/matchups", row["opponent_id"], "matches"))

        # Bowling matchups (paginated full list)
        exp_wmu = {}
        for (bid, wid), d in matchups.items():
            if wid == pid:
                exp_wmu[bid] = d
        got_wmu = []
        skip = 0
        while True:
            r = client.get(f"/players/{pid}/bowling/matchups", params={"skip": skip, "limit": 200})
            assert r.status_code == 200
            assert int(r.headers["X-Total-Count"]) == len(exp_wmu)
            chunk = r.json()
            got_wmu.extend(chunk)
            if len(chunk) < 200:
                break
            skip += 200
        for row in got_wmu:
            exp = exp_wmu[row["opponent_id"]]
            for k in (
                "total_deliveries", "legal_balls", "balls_faced", "runs",
                "runs_conceded", "dismissals", "fours", "sixes",
                "batting_dot_balls", "bowler_dot_balls", "strict_dot_balls",
            ):
                if row[k] != exp[k]:
                    mismatches.append((pname, "bowling/matchups", row["opponent_id"], k, row[k], exp[k]))

        # Batting phases
        bp_resp = client.get(f"/players/{pid}/batting/phases").json()
        exp_bp = bat_phases[pid]
        assert [p["phase"] for p in bp_resp["phases"]] == [p for p in PHASE_ORDER if p in exp_bp]
        for row in bp_resp["phases"]:
            exp = exp_bp[row["phase"]]
            for k in ("runs", "balls_faced", "dismissals", "fours", "sixes", "dot_balls"):
                if row[k] != exp[k]:
                    mismatches.append((pname, "batting/phases", row["phase"], k, row[k], exp[k]))
            if row["matches"] != len(exp["matches"]) or row["innings"] != len(exp["innings"]):
                mismatches.append((pname, "batting/phases", row["phase"], "presence"))

        # Bowling phases
        wp_resp = client.get(f"/players/{pid}/bowling/phases").json()
        exp_wp = bowl_phases[pid]
        assert [p["phase"] for p in wp_resp["phases"]] == [p for p in PHASE_ORDER if p in exp_wp]
        for row in wp_resp["phases"]:
            exp = exp_wp[row["phase"]]
            for k in (
                "legal_balls", "total_deliveries", "runs_conceded", "wickets",
                "dot_balls", "strict_dot_balls", "fours_conceded", "sixes_conceded",
                "wides_balls", "wides_runs", "noballs_balls", "noballs_runs",
            ):
                if row[k] != exp[k]:
                    mismatches.append((pname, "bowling/phases", row["phase"], k, row[k], exp[k]))
            if row["matches"] != len(exp["matches"]) or row["innings"] != len(exp["innings"]):
                mismatches.append((pname, "bowling/phases", row["phase"], "presence"))

        # Smoke form & consistency
        bf = client.get(f"/players/{pid}/batting/form", params={"limit": 10})
        wf = client.get(f"/players/{pid}/bowling/form", params={"limit": 10})
        bc = client.get(f"/players/{pid}/batting/consistency")
        wc = client.get(f"/players/{pid}/bowling/consistency")
        assert bf.status_code == 200 and wf.status_code == 200
        assert bc.status_code == 200 and wc.status_code == 200

        bm_out[pname] = {
            "batting_matchups": len(got_bmu),
            "bowling_matchups": len(got_wmu),
            "batting_phases": bp_resp["phases"],
            "bowling_phases": wp_resp["phases"],
            "batting_consistency": bc.json(),
            "bowling_consistency": wc.json(),
        }

    # 3. Verify reciprocal matchup totals across ALL 816 eligible players (batting matchups vs raw)
    api_bat_mu_runs = 0
    api_bat_mu_wkts = 0
    api_bat_mu_del = 0
    for pid, _pn, in_s, in_w in players:
        if not (in_s or in_w):
            continue
        skip = 0
        while True:
            r = client.get(f"/players/{pid}/batting/matchups", params={"skip": skip, "limit": 200})
            assert r.status_code == 200
            chunk = r.json()
            for row in chunk:
                api_bat_mu_runs += row["runs"]
                api_bat_mu_wkts += row["dismissals"]
                api_bat_mu_del += row["total_deliveries"]
            if len(chunk) < 200:
                break
            skip += 200
    assert api_bat_mu_runs == matchup_totals["runs"], (api_bat_mu_runs, matchup_totals["runs"])
    assert api_bat_mu_wkts == matchup_totals["bowler_wickets"], (api_bat_mu_wkts, matchup_totals["bowler_wickets"])
    assert api_bat_mu_del == matchup_totals["total_deliveries"], (api_bat_mu_del, matchup_totals["total_deliveries"])

    # 4. Verify phase totals across ALL 816 eligible players (bowling phases vs raw)
    api_phase_totals = Counter()
    for pid, _pn, in_s, in_w in players:
        if not (in_s or in_w):
            continue
        wp = client.get(f"/players/{pid}/bowling/phases").json()
        for row in wp["phases"]:
            ph = row["phase"]
            api_phase_totals[f"{ph}_legal_balls"] += row["legal_balls"]
            api_phase_totals[f"{ph}_total_deliveries"] += row["total_deliveries"]
            api_phase_totals[f"{ph}_runs_conceded"] += row["runs_conceded"]
            api_phase_totals[f"{ph}_wickets"] += row["wickets"]
    assert dict(api_phase_totals) == phase_totals, (dict(api_phase_totals), phase_totals)

    print(f"SWEEP: eligible_players={eligible_200}, officials_404={officials_404}, mismatches={len(mismatches)}")
    print("API_MATCHUP_TOTALS:", {"runs": api_bat_mu_runs, "bowler_wickets": api_bat_mu_wkts, "total_deliveries": api_bat_mu_del})
    print("API_PHASE_TOTALS:", dict(api_phase_totals))
    if mismatches:
        print("SAMPLE MISMATCHES:", mismatches[:10])
        raise SystemExit(1)

    vk_id = by_name["V Kohli"][0]
    chahal_id = by_name["YS Chahal"][0]
    print("EXAMPLES_VK_PHASES:", json.dumps(bm_out["V Kohli"]["batting_phases"], indent=2))
    print("EXAMPLES_VK_CONSISTENCY:", json.dumps(bm_out["V Kohli"]["batting_consistency"], indent=2))
    print("EXAMPLES_CHAHAL_PHASES:", json.dumps(bm_out["YS Chahal"]["bowling_phases"], indent=2))
    print("EXAMPLES_CHAHAL_CONSISTENCY:", json.dumps(bm_out["YS Chahal"]["bowling_consistency"], indent=2))
    print("EXAMPLES_VK_TOP_MATCHUP:", json.dumps(
        client.get(f"/players/{vk_id}/batting/matchups", params={"limit": 1, "min_balls": 30}).json(), indent=2
    ))
    print("EXAMPLES_VK_FORM_LATEST2:", json.dumps(
        client.get(f"/players/{vk_id}/batting/form", params={"limit": 2}).json(), indent=2
    ))
    print("EXAMPLES_CHAHAL_FORM_LATEST2:", json.dumps(
        client.get(f"/players/{chahal_id}/bowling/form", params={"limit": 2}).json(), indent=2
    ))

    if args.include_perf:
        run_perf(client, db_url_ro, vk_id, chahal_id)

    print("RESULT: PASS")


if __name__ == "__main__":
    main()
