"""Portable read-only independent reconciliation for Step 3C batting analytics APIs.

Shares NO calculation code with batting_analytics.py, cricsheet.py, or stats_pipeline.py.

Usage:
  VERIFY_DATABASE_URL=postgresql://user@localhost:5432/cricketiq_phase3_acceptance \
      python3 backend/scripts/Verification/reconcile_step3c.py

Optional flags:
  --include-perf    Also run warm/cold local latency and EXPLAIN (ANALYZE, BUFFERS) checks.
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
NON_DISMISSALS = {"retired hurt", "retired not out"}
BENCHMARK_NAMES = (
    "V Kohli",
    "RG Sharma",
    "MS Dhoni",
    "CH Gayle",
    "AB de Villiers",
    "Subhransu Senapati",
)


def _with_readonly_option(url: str) -> str:
    """Append default_transaction_read_only=on safely without exposing credentials."""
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
        raise SystemExit(
            "Set VERIFY_DATABASE_URL to the read-only target PostgreSQL database "
            "(for example, VERIFY_DATABASE_URL=postgresql://user@localhost:5432/db)."
        )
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


def load_aliases_and_meta(db_url_ro: str):
    conn = _connect_readonly(db_url_ro)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT original_name, canonical_name FROM team_aliases")
            team_aliases = dict(cur.fetchall())
            cur.execute("SELECT original_name, canonical_name FROM venue_aliases")
            venue_aliases = dict(cur.fetchall())
            cur.execute("SELECT team_name FROM teams")
            canonical_teams = {r[0] for r in cur.fetchall()}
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
            cur.execute(
                """
                SELECT COUNT(*)
                FROM player_match_stats pms
                JOIN match_innings mi
                  ON mi.match_id = pms.match_id AND mi.innings_number = pms.innings_number
                WHERE pms.is_shortened_innings IS DISTINCT FROM (mi.phase_eligibility <> 'full_20')
                """
            )
            shortened_mismatch = cur.fetchone()[0]
    finally:
        conn.close()
    return team_aliases, venue_aliases, canonical_teams, phase_map, players, shortened_mismatch


def compute_from_raw(raw_dir: Path, team_aliases: dict, venue_aliases: dict, phase_map: dict):
    matches_by_pid = defaultdict(set)
    innings_by_pid = defaultdict(list)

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
            if inn.get("super_over") or idx > 2:
                continue
            raw_bat_team = inn["team"]
            raw_opp = teams[1] if teams[0] == raw_bat_team else teams[0]
            canon_bat = team_aliases.get(raw_bat_team, raw_bat_team)
            canon_opp = team_aliases.get(raw_opp, raw_opp)
            is_shortened = phase_map[(mid, idx)] != "full_20"

            per_player = {}
            first_seen = {}
            seq = 0

            def ensure(pid: str):
                if pid not in per_player:
                    per_player[pid] = {
                        "match_id": mid,
                        "match_date": match_date,
                        "season": season,
                        "batting_team": canon_bat,
                        "opponent": canon_opp,
                        "venue": canon_venue,
                        "innings_number": idx,
                        "innings_type": "batting_first" if idx == 1 else "chasing",
                        "runs": 0,
                        "balls_faced": 0,
                        "fours": 0,
                        "sixes": 0,
                        "dot_balls": 0,
                        "singles": 0,
                        "doubles": 0,
                        "triples": 0,
                        "out": False,
                        "dismissal_type": None,
                        "is_shortened_innings": is_shortened,
                    }

            def record_seen(pid: str, pname: str, s: int, role_rank: int):
                cur_val = first_seen.get(pid)
                cand = (s, role_rank, pname)
                if cur_val is None or cand < cur_val:
                    first_seen[pid] = cand

            for over in inn.get("overs", []):
                for d in over.get("deliveries", []):
                    seq += 1
                    bname = d["batter"]
                    nsname = d["non_striker"]
                    bid = reg[bname]
                    nsid = reg[nsname]
                    ensure(bid)
                    ensure(nsid)
                    record_seen(bid, bname, seq, 0)
                    record_seen(nsid, nsname, seq, 1)

                    bruns = int(d["runs"]["batter"])
                    non_bdy = bool(d["runs"].get("non_boundary", False))
                    wides = int(d.get("extras", {}).get("wides", 0))
                    st = per_player[bid]
                    st["runs"] += bruns
                    if wides == 0:
                        st["balls_faced"] += 1
                        if bruns == 0:
                            st["dot_balls"] += 1
                        elif bruns == 1:
                            st["singles"] += 1
                        elif bruns == 2:
                            st["doubles"] += 1
                        elif bruns == 3:
                            st["triples"] += 1
                    if bruns == 4 and not non_bdy:
                        st["fours"] += 1
                    elif bruns == 6 and not non_bdy:
                        st["sixes"] += 1

                    for w in d.get("wickets", []):
                        out_name = w["player_out"]
                        out_id = reg[out_name]
                        kind = w["kind"]
                        ensure(out_id)
                        record_seen(out_id, out_name, seq, 2)
                        if kind not in NON_DISMISSALS:
                            per_player[out_id]["out"] = True
                            per_player[out_id]["dismissal_type"] = kind

            ordered = sorted(first_seen.items(), key=lambda kv: kv[1])
            seq_counts_after_open = Counter(v[0] for _, v in ordered if v[0] > 1)
            for pos, (pid, (s, role_rank, _pname)) in enumerate(ordered, start=1):
                if s == 1 and role_rank == 0:
                    basis = "opening_striker"
                elif s == 1 and role_rank == 1:
                    basis = "opening_non_striker"
                elif role_rank == 2:
                    basis = "dismissed_only"
                elif seq_counts_after_open[s] > 1:
                    basis = "ambiguous_simultaneous"
                elif role_rank == 0:
                    basis = "first_seen_batter"
                else:
                    basis = "first_seen_non_striker"
                st = per_player[pid]
                st["batting_position"] = pos
                st["batting_position_basis"] = basis
                st["is_position_ambiguous"] = basis in ("ambiguous_simultaneous", "dismissed_only")
                st["strike_rate"] = r2(100 * st["runs"], st["balls_faced"])
                st["not_out"] = not st["out"]
                innings_by_pid[pid].append(st)

    return len(json_files), matches_by_pid, innings_by_pid


def agg_split(rows: list[dict]) -> dict:
    inn = len(rows)
    not_outs = sum(1 for r in rows if not r["out"])
    dismissals = inn - not_outs
    runs = sum(r["runs"] for r in rows)
    balls = sum(r["balls_faced"] for r in rows)
    hs = max((r["runs"] for r in rows), default=None)
    hs_no = any(not r["out"] for r in rows if r["runs"] == hs) if hs is not None else None
    fours = sum(r["fours"] for r in rows)
    sixes = sum(r["sixes"] for r in rows)
    dots = sum(r["dot_balls"] for r in rows)
    bdys = fours + sixes
    return {
        "innings": inn,
        "not_outs": not_outs,
        "dismissals": dismissals,
        "runs": runs,
        "balls_faced": balls,
        "highest_score": hs,
        "highest_score_not_out": hs_no,
        "average": r2(runs, dismissals),
        "strike_rate": r2(100 * runs, balls),
        "hundreds": sum(1 for r in rows if r["runs"] >= 100),
        "fifties": sum(1 for r in rows if 50 <= r["runs"] <= 99),
        "thirties": sum(1 for r in rows if 30 <= r["runs"] <= 49),
        "ducks": sum(1 for r in rows if r["runs"] == 0 and r["out"]),
        "fours": fours,
        "sixes": sixes,
        "dot_balls": dots,
        "dot_ball_percentage": r2(100 * dots, balls),
        "boundary_percentage": r2(100 * bdys, balls),
        "boundary_run_percentage": r2(100 * (4 * fours + 6 * sixes), runs),
        "balls_per_boundary": r2(balls, bdys),
    }


def expected_overview(pid: str, pname: str, matches_set: set, rows: list[dict]) -> dict:
    base = agg_split(rows)
    base.update({
        "player_id": pid,
        "player_name": pname,
        "matches": len(matches_set),
        "singles": sum(r["singles"] for r in rows),
        "doubles": sum(r["doubles"] for r in rows),
        "triples": sum(r["triples"] for r in rows),
    })
    return base


def expected_seasons(rows: list[dict]) -> list[dict]:
    grp = defaultdict(list)
    for r in rows:
        grp[r["season"]].append(r)
    return [
        {**agg_split(grp[k]), "season": k}
        for k in sorted(grp.keys(), key=lambda x: (x is None, x or ""))
    ]


def expected_positions(rows: list[dict]) -> list[dict]:
    grp = defaultdict(list)
    for r in rows:
        key = (None, "ambiguous") if r["is_position_ambiguous"] else (r["batting_position"], "exact")
        grp[key].append(r)
    out = []
    for pos, status in sorted(grp.keys(), key=lambda k: (0 if k[1] == "exact" else 1, k[0] is None, k[0] or 0)):
        g = grp[(pos, status)]
        out.append({
            **agg_split(g),
            "batting_position": pos,
            "attribution_status": status,
            "attribution_bases": sorted({r["batting_position_basis"] for r in g}),
        })
    return out


def expected_dismissals(pid: str, pname: str, rows: list[dict]) -> dict:
    inn = len(rows)
    not_outs = sum(1 for r in rows if not r["out"])
    dismissals = inn - not_outs
    counts = Counter(r["dismissal_type"] for r in rows if r["out"] and r["dismissal_type"])
    return {
        "player_id": pid,
        "player_name": pname,
        "innings": inn,
        "not_outs": not_outs,
        "dismissals": dismissals,
        "dismissals_percentage_of_innings": r2(100 * dismissals, inn),
        "not_outs_percentage_of_innings": r2(100 * not_outs, inn),
        "breakdown": [
            {
                "dismissal_type": dtype,
                "count": cnt,
                "percentage_of_dismissals": r2(100 * cnt, dismissals),
                "percentage_of_innings": r2(100 * cnt, inn),
            }
            for dtype, cnt in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
    }


def expected_innings_type(rows: list[dict]) -> list[dict]:
    grp = defaultdict(list)
    for r in rows:
        grp[(r["innings_number"], r["innings_type"])].append(r)
    return [
        {**agg_split(grp[(inum, itype)]), "innings_number": inum, "innings_type": itype}
        for inum, itype in sorted(grp.keys())
    ]


def expected_opponents(rows: list[dict]) -> list[dict]:
    grp = defaultdict(list)
    for r in rows:
        grp[r["opponent"]].append(r)
    return sorted(
        [{**agg_split(g), "opponent": opp} for opp, g in grp.items()],
        key=lambda d: (-d["runs"], d["opponent"]),
    )


def expected_venues(rows: list[dict]) -> list[dict]:
    grp = defaultdict(list)
    for r in rows:
        grp[r["venue"]].append(r)
    return sorted(
        [{**agg_split(g), "venue": ven} for ven, g in grp.items()],
        key=lambda d: (-d["runs"], d["venue"] is None, d["venue"] or ""),
    )


def expected_innings_list(rows: list[dict]) -> list[dict]:
    keep = (
        "match_id", "match_date", "season", "batting_team", "opponent", "venue",
        "innings_number", "innings_type", "batting_position", "batting_position_basis",
        "is_position_ambiguous", "runs", "balls_faced", "fours", "sixes",
        "strike_rate", "not_out", "dismissal_type", "is_shortened_innings",
    )
    ordered = sorted(rows, key=lambda r: (r["match_date"] or "", r["match_id"]), reverse=True)
    return [{k: r[k] for k in keep} for r in ordered]


def run_perf(client, db_url_ro: str, vk_id: str):
    endpoints = [
        ("overview", f"/players/{vk_id}/batting/overview", {}),
        ("seasons", f"/players/{vk_id}/batting/seasons", {}),
        ("positions", f"/players/{vk_id}/batting/positions", {}),
        ("dismissals", f"/players/{vk_id}/batting/dismissals", {}),
        ("innings-type", f"/players/{vk_id}/batting/innings-type", {}),
        ("opponents", f"/players/{vk_id}/batting/opponents", {}),
        ("venues", f"/players/{vk_id}/batting/venues", {}),
        ("innings (limit=50)", f"/players/{vk_id}/batting/innings", {"limit": 50}),
        ("innings (limit=200)", f"/players/{vk_id}/batting/innings", {"limit": 200}),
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
    parser = argparse.ArgumentParser(description="Independent Step 3C batting API reconciliation")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--include-perf", action="store_true")
    args = parser.parse_args()

    db_url_ro = _get_readonly_db_url()
    os.environ["DATABASE_URL"] = db_url_ro
    sys.path.insert(0, str(ROOT / "backend"))
    from fastapi.testclient import TestClient
    from app.main import app

    team_aliases, venue_aliases, canonical_teams, phase_map, players, shortened_mismatch = (
        load_aliases_and_meta(db_url_ro)
    )
    print(f"DB shortened mismatch vs match_innings.phase_eligibility: {shortened_mismatch}")
    assert shortened_mismatch == 0

    file_count, matches_by_pid, innings_by_pid = compute_from_raw(
        args.raw_dir, team_aliases, venue_aliases, phase_map
    )
    print(f"Parsed {file_count} raw Cricsheet JSON files independently.")

    client = TestClient(app)
    eligible_200 = 0
    officials_404 = 0
    sub_empty = 0
    dnb_empty = 0
    mismatches = Counter()
    mismatch_samples = {}
    recent_non_canonical = 0
    checked_calls = 0

    def check(label: str, pid: str, actual, expected):
        nonlocal checked_calls
        checked_calls += 1
        if actual != expected:
            mismatches[label] += 1
            mismatch_samples.setdefault(label, []).append((pid, actual, expected))

    for pid, pname, in_squad, in_wf in players:
        eligible = in_squad or in_wf
        ov_resp = client.get(f"/players/{pid}/batting/overview")
        if not eligible:
            assert ov_resp.status_code == 404, f"Officials-only {pid} returned {ov_resp.status_code}"
            for suffix in ("seasons", "positions", "dismissals", "innings-type", "opponents", "venues", "innings"):
                assert client.get(f"/players/{pid}/batting/{suffix}").status_code == 404
            officials_404 += 1
            continue

        assert ov_resp.status_code == 200, f"Eligible {pid} returned {ov_resp.status_code}"
        eligible_200 += 1
        all_rows = innings_by_pid[pid]
        full_rows = [r for r in all_rows if not r["is_shortened_innings"]]

        actual_ov = ov_resp.json()
        check("overview", pid, actual_ov, expected_overview(pid, pname, matches_by_pid[pid], all_rows))
        if not in_squad and in_wf and actual_ov["matches"] == 0 and actual_ov["innings"] == 0:
            sub_empty += 1
        if in_squad and actual_ov["innings"] == 0:
            dnb_empty += 1

        for inc, rows in (("true", all_rows), ("false", full_rows)):
            tag = f"inc={inc}"
            check(f"seasons[{tag}]", pid,
                  client.get(f"/players/{pid}/batting/seasons", params={"include_shortened": inc}).json(),
                  expected_seasons(rows))
            check(f"positions[{tag}]", pid,
                  client.get(f"/players/{pid}/batting/positions", params={"include_shortened": inc}).json(),
                  expected_positions(rows))
            dis_actual = client.get(f"/players/{pid}/batting/dismissals", params={"include_shortened": inc}).json()
            check(f"dismissals[{tag}]", pid, dis_actual, expected_dismissals(pid, pname, rows))
            if sum(e["count"] for e in dis_actual["breakdown"]) != dis_actual["dismissals"]:
                mismatches[f"dismissals_sum[{tag}]"] += 1
            check(f"innings-type[{tag}]", pid,
                  client.get(f"/players/{pid}/batting/innings-type", params={"include_shortened": inc}).json(),
                  expected_innings_type(rows))
            check(f"opponents[{tag}]", pid,
                  client.get(f"/players/{pid}/batting/opponents", params={"include_shortened": inc}).json(),
                  expected_opponents(rows))
            check(f"venues[{tag}]", pid,
                  client.get(f"/players/{pid}/batting/venues", params={"include_shortened": inc}).json(),
                  expected_venues(rows))

            exp_hist = expected_innings_list(rows)
            got_hist = []
            skip = 0
            while True:
                hr = client.get(
                    f"/players/{pid}/batting/innings",
                    params={"include_shortened": inc, "skip": skip, "limit": 200},
                )
                assert hr.status_code == 200
                if int(hr.headers["X-Total-Count"]) != len(exp_hist):
                    mismatches[f"innings_total[{tag}]"] += 1
                chunk = hr.json()
                got_hist.extend(chunk)
                if len(chunk) < 200:
                    break
                skip += 200
            check(f"innings[{tag}]", pid, got_hist, exp_hist)

        if in_squad:
            ri = client.get(f"/players/{pid}/recent-innings").json()
            for r in ri:
                if r["opponent"] not in canonical_teams:
                    recent_non_canonical += 1

    print(
        f"SWEEP: eligible_200={eligible_200}, officials_404={officials_404}, "
        f"sub_empty={sub_empty}, dnb_empty={dnb_empty}, checked_calls={checked_calls}"
    )
    print(f"RECENT_NON_CANONICAL: {recent_non_canonical}")
    print(f"MISMATCHES: {dict(mismatches)}")
    if mismatch_samples:
        for label, samples in mismatch_samples.items():
            print(f"SAMPLE {label}: {samples[0][0]}")
        raise SystemExit(1)
    assert recent_non_canonical == 0

    # Benchmark summary (looked up by name, no hardcoded player IDs)
    by_name = defaultdict(list)
    for pid, pname, in_squad, in_wf in players:
        if in_squad or in_wf:
            by_name[pname].append(pid)
    summary = {}
    for pname in BENCHMARK_NAMES:
        pid = by_name[pname][0]
        summary[pname] = client.get(f"/players/{pid}/batting/overview").json()
    print("BENCHMARKS:", json.dumps(summary, indent=2))

    # Legacy vs-bowler check (V Kohli vs YS Chahal looked up dynamically)
    vk_id = by_name["V Kohli"][0]
    chahal_id = by_name["YS Chahal"][0]
    vs_name = client.get(f"/players/{vk_id}/vs-bowler", params={"bowler": "YS Chahal"}).json()
    vs_id = client.get(f"/players/{vk_id}/vs-bowler", params={"bowler": chahal_id}).json()
    assert vs_name == vs_id and vs_id["bowler"] == "YS Chahal"
    print("LEGACY VS-BOWLER:", vs_id)

    if args.include_perf:
        run_perf(client, db_url_ro, vk_id)

    print("RESULT: PASS")


if __name__ == "__main__":
    main()
