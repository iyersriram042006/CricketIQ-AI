"""Portable read-only independent reconciliation for Step 3E fielding analytics APIs.

Shares NO calculation code with fielding_analytics.py, cricsheet.py, or stats_pipeline.py.

Usage:
  VERIFY_DATABASE_URL=postgresql://user@localhost:5432/cricketiq_phase3_acceptance \
      python3 backend/scripts/Verification/reconcile_step3e.py

Optional flags:
  --include-perf    Also run warm/cold local latency checks.
  --raw-dir PATH    Override raw Cricsheet JSON directory (default: <repo>/data/raw).
"""
import argparse
import json
import os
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
BENCHMARK_NAMES = (
    "MS Dhoni",
    "RA Jadeja",
    "V Kohli",
    "RG Sharma",
    "KD Karthik",
    "Subhransu Senapati",
)
ZERO_COUNTS = {
    "catches_primary": 0,
    "catches_substitute": 0,
    "catches_cnb": 0,
    "stumpings_primary": 0,
    "stumpings_substitute": 0,
    "run_outs_solo_primary": 0,
    "run_outs_solo_substitute": 0,
    "run_outs_assisted_primary": 0,
    "run_outs_assisted_substitute": 0,
}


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


def r2(num: int, den: int):
    if den == 0:
        return None
    val = (Decimal(num) / Decimal(den)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return float(val)


def finalize_counts(c: dict) -> dict:
    ct = c["catches_primary"] + c["catches_cnb"] + c["catches_substitute"]
    st = c["stumpings_primary"] + c["stumpings_substitute"]
    rop = c["run_outs_solo_primary"] + c["run_outs_assisted_primary"]
    ros = c["run_outs_solo_substitute"] + c["run_outs_assisted_substitute"]
    rot = rop + ros
    ip = c["catches_primary"] + c["catches_cnb"] + c["stumpings_primary"] + rop
    isub = c["catches_substitute"] + c["stumpings_substitute"] + ros
    return {
        **c,
        "catches_total": ct,
        "stumpings_total": st,
        "run_outs_total_primary": rop,
        "run_outs_total_substitute": ros,
        "run_outs_total": rot,
        "involvements_primary": ip,
        "involvements_substitute": isub,
        "involvements_total": ip + isub,
    }


def load_meta(db_url_ro: str):
    conn = _connect_readonly(db_url_ro)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT original_name, canonical_name FROM team_aliases")
            team_aliases = dict(cur.fetchall())
            cur.execute("SELECT original_name, canonical_name FROM venue_aliases")
            venue_aliases = dict(cur.fetchall())
            cur.execute("SELECT match_id, innings_number, phase_eligibility FROM match_innings")
            phase_map = {(m, i): pe for m, i, pe in cur.fetchall()}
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
    return team_aliases, venue_aliases, phase_map, players


def compute_from_raw(raw_dir: Path, team_aliases: dict, venue_aliases: dict, phase_map: dict):
    matches_by_pid = defaultdict(set)
    # pid -> list of match dicts (one per regular match with >=1 involvement)
    records_by_pid = defaultdict(list)
    reg_totals = Counter()
    all_totals = Counter()
    unattr_reg_ro = 0
    unattr_all_ro = 0

    json_files = sorted(raw_dir.glob("*.json"))
    if not json_files:
        raise SystemExit(f"No Cricsheet JSON files found in {raw_dir}")

    for path in json_files:
        mid = int(path.stem)
        with path.open(encoding="utf-8") as fh:
            data = json.load(fh, parse_float=str)
        info = data["info"]
        reg = info["registry"]["people"]
        match_date = info["dates"][0] if info.get("dates") else None
        season = str(info["season"]) if info.get("season") is not None else None
        raw_venue = info.get("venue")
        canon_venue = venue_aliases.get(raw_venue, raw_venue)
        teams = info["teams"]

        for squad in info["players"].values():
            for pname in squad:
                matches_by_pid[reg[pname]].add(mid)

        for idx, inn in enumerate(data.get("innings", []), start=1):
            is_so = bool(inn.get("super_over")) or idx > 2
            raw_bat = inn["team"]
            raw_fld = teams[1] if teams[0] == raw_bat else teams[0]
            canon_opp = team_aliases.get(raw_bat, raw_bat)
            canon_fld = team_aliases.get(raw_fld, raw_fld)
            is_shortened = False if is_so else (phase_map[(mid, idx)] != "full_20")

            per_player = defaultdict(lambda: dict(ZERO_COUNTS))

            for over in inn.get("overs", []):
                for d in over.get("deliveries", []):
                    bowler_id = reg[d["bowler"]]
                    for w in d.get("wickets", []):
                        kind = w["kind"]
                        fielders = w.get("fielders", [])
                        if kind == "caught":
                            for f in fielders:
                                fid = reg[f["name"]]
                                key = "catches_substitute" if f.get("substitute") else "catches_primary"
                                all_totals[key] += 1
                                if not is_so:
                                    reg_totals[key] += 1
                                    per_player[fid][key] += 1
                        elif kind == "caught and bowled":
                            all_totals["catches_cnb"] += 1
                            if not is_so:
                                reg_totals["catches_cnb"] += 1
                                per_player[bowler_id]["catches_cnb"] += 1
                        elif kind == "stumped":
                            for f in fielders:
                                fid = reg[f["name"]]
                                key = "stumpings_substitute" if f.get("substitute") else "stumpings_primary"
                                all_totals[key] += 1
                                if not is_so:
                                    reg_totals[key] += 1
                                    per_player[fid][key] += 1
                        elif kind == "run out":
                            if not fielders:
                                unattr_all_ro += 1
                                if not is_so:
                                    unattr_reg_ro += 1
                            elif len(fielders) == 1:
                                f = fielders[0]
                                fid = reg[f["name"]]
                                key = "run_outs_solo_substitute" if f.get("substitute") else "run_outs_solo_primary"
                                all_totals[key] += 1
                                if not is_so:
                                    reg_totals[key] += 1
                                    per_player[fid][key] += 1
                            else:
                                for f in fielders:
                                    fid = reg[f["name"]]
                                    key = (
                                        "run_outs_assisted_substitute"
                                        if f.get("substitute")
                                        else "run_outs_assisted_primary"
                                    )
                                    all_totals[key] += 1
                                    if not is_so:
                                        reg_totals[key] += 1
                                        per_player[fid][key] += 1

            if not is_so:
                for fid, counts in per_player.items():
                    records_by_pid[fid].append({
                        "match_id": mid,
                        "match_date": match_date,
                        "season": season,
                        "fielding_team": canon_fld,
                        "opponent": canon_opp,
                        "venue": canon_venue,
                        "innings_number": idx,
                        "is_shortened_innings": is_shortened,
                        **finalize_counts(counts),
                    })

    return len(json_files), matches_by_pid, records_by_pid, dict(reg_totals), dict(all_totals), unattr_reg_ro, unattr_all_ro


def sum_records(rows: list[dict]) -> dict:
    c = {k: sum(r[k] for r in rows) for k in ZERO_COUNTS}
    return finalize_counts(c)


def expected_overview(pid: str, pname: str, matches_set: set, rows: list[dict]) -> dict:
    return {
        "player_id": pid,
        "player_name": pname,
        "matches": len(matches_set),
        "matches_with_involvements": len({r["match_id"] for r in rows}),
        **sum_records(rows),
    }


def expected_seasons(rows: list[dict]) -> list[dict]:
    grp = defaultdict(list)
    for r in rows:
        grp[r["season"]].append(r)
    return [{**sum_records(grp[k]), "season": k} for k in sorted(grp.keys())]


def expected_opponents(rows: list[dict]) -> list[dict]:
    grp = defaultdict(list)
    for r in rows:
        grp[r["opponent"]].append(r)
    return sorted(
        [{**sum_records(g), "opponent": opp} for opp, g in grp.items()],
        key=lambda d: (-d["involvements_total"], d["opponent"]),
    )


def expected_venues(rows: list[dict]) -> list[dict]:
    grp = defaultdict(list)
    for r in rows:
        grp[r["venue"]].append(r)
    return sorted(
        [{**sum_records(g), "venue": ven} for ven, g in grp.items()],
        key=lambda d: (-d["involvements_total"], d["venue"] is None, d["venue"] or ""),
    )


def expected_dismissal_types(pid: str, pname: str, rows: list[dict]) -> dict:
    s = sum_records(rows)
    total = s["involvements_total"]
    cats = [
        ("caught", s["catches_primary"], s["catches_substitute"]),
        ("caught and bowled", s["catches_cnb"], 0),
        ("stumped", s["stumpings_primary"], s["stumpings_substitute"]),
        ("run out (solo)", s["run_outs_solo_primary"], s["run_outs_solo_substitute"]),
        ("run out (assisted)", s["run_outs_assisted_primary"], s["run_outs_assisted_substitute"]),
    ]
    breakdown = [
        {
            "category": cat,
            "count": p + sub,
            "primary_count": p,
            "substitute_count": sub,
            "percentage_of_involvements": r2(100 * (p + sub), total),
        }
        for cat, p, sub in cats
        if p + sub > 0
    ]
    breakdown.sort(key=lambda e: (-e["count"], e["category"]))
    return {
        "player_id": pid,
        "player_name": pname,
        "involvements_total": total,
        "breakdown": breakdown,
    }


def expected_matches(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: (r["match_date"] or "", r["match_id"]), reverse=True)


def run_perf(client, db_url_ro: str, dhoni_id: str):
    endpoints = [
        ("overview", f"/players/{dhoni_id}/fielding/overview", {}),
        ("seasons", f"/players/{dhoni_id}/fielding/seasons", {}),
        ("opponents", f"/players/{dhoni_id}/fielding/opponents", {}),
        ("venues", f"/players/{dhoni_id}/fielding/venues", {}),
        ("dismissal-types", f"/players/{dhoni_id}/fielding/dismissal-types", {}),
        ("matches (limit=50)", f"/players/{dhoni_id}/fielding/matches", {"limit": 50}),
        ("matches (limit=200)", f"/players/{dhoni_id}/fielding/matches", {"limit": 200}),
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
    print("PERF:", json.dumps([{**p, "cold_ms": cold[p["endpoint"]]} for p in perf], indent=2))


def main():
    parser = argparse.ArgumentParser(description="Independent Step 3E fielding API reconciliation")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--include-perf", action="store_true")
    args = parser.parse_args()

    db_url_ro = _get_readonly_db_url()
    os.environ["DATABASE_URL"] = db_url_ro
    sys.path.insert(0, str(ROOT / "backend"))
    from fastapi.testclient import TestClient
    from app.main import app

    team_aliases, venue_aliases, phase_map, players = load_meta(db_url_ro)
    (
        file_count, matches_by_pid, records_by_pid,
        reg_totals, all_totals, unattr_reg_ro, unattr_all_ro,
    ) = compute_from_raw(args.raw_dir, team_aliases, venue_aliases, phase_map)

    print(f"Parsed {file_count} raw Cricsheet JSON files independently.")
    print("RAW_REGULAR_INNINGS_TOTALS:", reg_totals, "unattributed_run_outs:", unattr_reg_ro)
    print("RAW_ALL_INNINGS_TOTALS:", all_totals, "unattributed_run_outs:", unattr_all_ro)

    client = TestClient(app)
    eligible_200 = 0
    officials_404 = 0
    sub_only = 0
    zero_inv = 0
    api_totals = Counter()
    mismatches = Counter()
    mismatch_samples = {}
    checked_calls = 0

    def check(label: str, pid: str, actual, expected):
        nonlocal checked_calls
        checked_calls += 1
        if actual != expected:
            mismatches[label] += 1
            mismatch_samples.setdefault(label, []).append((pid, actual, expected))

    for pid, pname, in_squad, in_wf in players:
        eligible = in_squad or in_wf
        ov_resp = client.get(f"/players/{pid}/fielding/overview")
        if not eligible:
            assert ov_resp.status_code == 404, f"Official {pid} returned {ov_resp.status_code}"
            for suffix in ("seasons", "opponents", "venues", "dismissal-types", "matches"):
                assert client.get(f"/players/{pid}/fielding/{suffix}").status_code == 404
            officials_404 += 1
            continue

        assert ov_resp.status_code == 200
        eligible_200 += 1
        all_rows = records_by_pid[pid]
        full_rows = [r for r in all_rows if not r["is_shortened_innings"]]

        ov = ov_resp.json()
        check("overview", pid, ov, expected_overview(pid, pname, matches_by_pid[pid], all_rows))
        for k in ZERO_COUNTS:
            api_totals[k] += ov[k]
        if not in_squad and in_wf:
            sub_only += 1
        if ov["involvements_total"] == 0:
            zero_inv += 1

        for inc, rows in (("true", all_rows), ("false", full_rows)):
            tag = f"inc={inc}"
            check(f"seasons[{tag}]", pid,
                  client.get(f"/players/{pid}/fielding/seasons", params={"include_shortened": inc}).json(),
                  expected_seasons(rows))
            check(f"opponents[{tag}]", pid,
                  client.get(f"/players/{pid}/fielding/opponents", params={"include_shortened": inc}).json(),
                  expected_opponents(rows))
            check(f"venues[{tag}]", pid,
                  client.get(f"/players/{pid}/fielding/venues", params={"include_shortened": inc}).json(),
                  expected_venues(rows))
            dt_actual = client.get(f"/players/{pid}/fielding/dismissal-types", params={"include_shortened": inc}).json()
            check(f"dismissal-types[{tag}]", pid, dt_actual, expected_dismissal_types(pid, pname, rows))

            exp_hist = expected_matches(rows)
            got_hist = []
            skip = 0
            while True:
                hr = client.get(
                    f"/players/{pid}/fielding/matches",
                    params={"include_shortened": inc, "skip": skip, "limit": 200},
                )
                assert hr.status_code == 200
                if int(hr.headers["X-Total-Count"]) != len(exp_hist):
                    mismatches[f"matches_total[{tag}]"] += 1
                chunk = hr.json()
                got_hist.extend(chunk)
                if len(chunk) < 200:
                    break
                skip += 200
            check(f"matches[{tag}]", pid, got_hist, exp_hist)

    print(
        f"SWEEP: eligible_200={eligible_200}, officials_404={officials_404}, "
        f"sub_only={sub_only}, zero_inv={zero_inv}, checked_calls={checked_calls}"
    )
    print("API_REGULAR_TOTALS:", dict(api_totals))
    assert dict(api_totals) == reg_totals, f"Totals mismatch: API={dict(api_totals)} vs Raw={reg_totals}"
    print(f"MISMATCHES: {dict(mismatches)}")
    if mismatch_samples:
        for label, samples in mismatch_samples.items():
            print(f"SAMPLE {label}: {samples[0][0]}")
        raise SystemExit(1)

    by_name = defaultdict(list)
    for pid, pname, in_squad, in_wf in players:
        if in_squad or in_wf:
            by_name[pname].append(pid)
    summary = {}
    for pname in BENCHMARK_NAMES:
        pid = by_name[pname][0]
        summary[pname] = client.get(f"/players/{pid}/fielding/overview").json()
    zero_pid = next(pid for pid, _pn, in_s, _in_w in players if in_s and not records_by_pid[pid])
    summary["zero_involvements_example"] = client.get(f"/players/{zero_pid}/fielding/overview").json()
    print("BENCHMARKS:", json.dumps(summary, indent=2))

    dhoni_id = by_name["MS Dhoni"][0]
    examples = {
        "overview": client.get(f"/players/{dhoni_id}/fielding/overview").json(),
        "dismissal_types": client.get(f"/players/{dhoni_id}/fielding/dismissal-types").json(),
        "matches_latest2": client.get(f"/players/{dhoni_id}/fielding/matches", params={"limit": 2}).json(),
    }
    print("EXAMPLES_DHONI:", json.dumps(examples, indent=2))

    if args.include_perf:
        run_perf(client, db_url_ro, dhoni_id)

    print("RESULT: PASS")


if __name__ == "__main__":
    main()
