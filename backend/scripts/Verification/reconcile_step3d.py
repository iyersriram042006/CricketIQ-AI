"""Portable read-only independent reconciliation for Step 3D bowling analytics APIs.

Shares NO calculation code with bowling_analytics.py, cricsheet.py, or stats_pipeline.py.

Usage:
  VERIFY_DATABASE_URL=postgresql://user@localhost:5432/cricketiq_phase3_acceptance \
      python3 backend/scripts/Verification/reconcile_step3d.py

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
CREDITED_WICKETS = {"bowled", "caught", "caught and bowled", "lbw", "stumped", "hit wicket"}
BENCHMARK_NAMES = (
    "YS Chahal",
    "JJ Bumrah",
    "SL Malinga",
    "SP Narine",
    "RA Jadeja",
    "Subhransu Senapati",
)
REFERENCE_TOTALS = {
    "legal_balls": 284465,
    "runs_conceded": 394281,
    "wickets": 13460,
    "dot_balls": 106303,
    "strict_dot_balls": 101188,
    "four_wicket_hauls": 219,
    "five_wicket_hauls": 38,
}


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


def fmt_overs(legal_balls: int) -> str:
    return f"{legal_balls // 6}.{legal_balls % 6}"


def load_meta(db_url_ro: str):
    conn = _connect_readonly(db_url_ro)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT original_name, canonical_name FROM team_aliases")
            team_aliases = dict(cur.fetchall())
            cur.execute("SELECT original_name, canonical_name FROM venue_aliases")
            venue_aliases = dict(cur.fetchall())
            cur.execute(
                "SELECT match_id, innings_number, phase_eligibility, miscounted_over_numbers FROM match_innings"
            )
            innings_meta = {(m, i): (pe, set(mo or ())) for m, i, pe, mo in cur.fetchall()}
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
                FROM player_bowling_match_stats pbms
                JOIN match_innings mi
                  ON mi.match_id = pbms.match_id AND mi.innings_number = pbms.innings_number
                WHERE pbms.is_shortened_innings IS DISTINCT FROM (mi.phase_eligibility <> 'full_20')
                """
            )
            shortened_mismatch = cur.fetchone()[0]
    finally:
        conn.close()
    return team_aliases, venue_aliases, innings_meta, players, shortened_mismatch


def compute_from_raw(raw_dir: Path, team_aliases: dict, venue_aliases: dict, innings_meta: dict):
    matches_by_pid = defaultdict(set)
    spells_by_pid = defaultdict(list)
    wkt_kinds_by_pid = defaultdict(list)  # list of (is_shortened, kind)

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
            raw_bowl_team = teams[1] if teams[0] == raw_bat_team else teams[0]
            canon_opp = team_aliases.get(raw_bat_team, raw_bat_team)
            canon_bowl = team_aliases.get(raw_bowl_team, raw_bowl_team)
            phase_elig, miscounted_overs = innings_meta[(mid, idx)]
            is_shortened = phase_elig != "full_20"

            per_bowler = {}
            # (over_num, bowler_id) -> [legal_balls, conceded]
            over_bowler_stats = defaultdict(lambda: [0, 0])
            over_bowlers = defaultdict(set)

            for over in inn.get("overs", []):
                ov_num = int(over["over"])
                for d in over.get("deliveries", []):
                    bw_id = reg[d["bowler"]]
                    over_bowlers[ov_num].add(bw_id)
                    if bw_id not in per_bowler:
                        per_bowler[bw_id] = {
                            "match_id": mid,
                            "match_date": match_date,
                            "season": season,
                            "bowling_team": canon_bowl,
                            "opponent": canon_opp,
                            "venue": canon_venue,
                            "innings_number": idx,
                            "innings_type": "bowling_first" if idx == 1 else "defending",
                            "legal_balls": 0,
                            "total_deliveries": 0,
                            "runs_conceded": 0,
                            "wickets": 0,
                            "maidens": 0,
                            "dot_balls": 0,
                            "strict_dot_balls": 0,
                            "fours_conceded": 0,
                            "sixes_conceded": 0,
                            "wides_balls": 0,
                            "wides_runs": 0,
                            "noballs_balls": 0,
                            "noballs_runs": 0,
                            "is_shortened_innings": is_shortened,
                        }
                    st = per_bowler[bw_id]
                    bruns = int(d["runs"]["batter"])
                    truns = int(d["runs"]["total"])
                    non_bdy = bool(d["runs"].get("non_boundary", False))
                    extras = d.get("extras", {})
                    wides = int(extras.get("wides", 0))
                    noballs = int(extras.get("noballs", 0))
                    is_legal = (wides == 0 and noballs == 0)
                    conceded = bruns + wides + noballs

                    st["total_deliveries"] += 1
                    st["runs_conceded"] += conceded
                    if is_legal:
                        st["legal_balls"] += 1
                        if bruns == 0:
                            st["dot_balls"] += 1
                        if truns == 0:
                            st["strict_dot_balls"] += 1
                    if wides > 0:
                        st["wides_balls"] += 1
                        st["wides_runs"] += wides
                    if noballs > 0:
                        st["noballs_balls"] += 1
                        st["noballs_runs"] += noballs
                    if bruns == 4 and not non_bdy:
                        st["fours_conceded"] += 1
                    elif bruns == 6 and not non_bdy:
                        st["sixes_conceded"] += 1

                    ov_st = over_bowler_stats[(ov_num, bw_id)]
                    if is_legal:
                        ov_st[0] += 1
                    ov_st[1] += conceded

                    for w in d.get("wickets", []):
                        kind = w["kind"]
                        if kind in CREDITED_WICKETS:
                            st["wickets"] += 1
                            wkt_kinds_by_pid[bw_id].append((is_shortened, kind))

            # Strict 6-legal-ball single-bowler maidens excluding miscounted overs
            for (ov_num, bw_id), (leg_cnt, conc_sum) in over_bowler_stats.items():
                if (
                    len(over_bowlers[ov_num]) == 1
                    and ov_num not in miscounted_overs
                    and leg_cnt == 6
                    and conc_sum == 0
                ):
                    per_bowler[bw_id]["maidens"] += 1

            for bw_id, st in per_bowler.items():
                st["overs"] = fmt_overs(st["legal_balls"])
                st["average"] = r2(st["runs_conceded"], st["wickets"])
                st["economy"] = r2(6 * st["runs_conceded"], st["legal_balls"])
                st["strike_rate"] = r2(st["legal_balls"], st["wickets"])
                st["dot_ball_percentage"] = r2(100 * st["dot_balls"], st["legal_balls"])
                st["strict_dot_ball_percentage"] = r2(100 * st["strict_dot_balls"], st["legal_balls"])
                st["boundary_ball_pct_conceded"] = r2(
                    100 * (st["fours_conceded"] + st["sixes_conceded"]),
                    st["legal_balls"] + st["noballs_balls"],
                )
                spells_by_pid[bw_id].append(st)

    return len(json_files), matches_by_pid, spells_by_pid, wkt_kinds_by_pid


def agg_split(rows: list[dict]) -> dict:
    inn = len(rows)
    leg = sum(r["legal_balls"] for r in rows)
    tot = sum(r["total_deliveries"] for r in rows)
    runs = sum(r["runs_conceded"] for r in rows)
    wkts = sum(r["wickets"] for r in rows)
    mdns = sum(r["maidens"] for r in rows)
    dots = sum(r["dot_balls"] for r in rows)
    sdots = sum(r["strict_dot_balls"] for r in rows)
    f4 = sum(r["fours_conceded"] for r in rows)
    s6 = sum(r["sixes_conceded"] for r in rows)
    wb = sum(r["wides_balls"] for r in rows)
    wr = sum(r["wides_runs"] for r in rows)
    nb = sum(r["noballs_balls"] for r in rows)
    nr = sum(r["noballs_runs"] for r in rows)
    return {
        "innings": inn,
        "matches_bowled": inn,
        "legal_balls": leg,
        "total_deliveries": tot,
        "overs": fmt_overs(leg),
        "runs_conceded": runs,
        "wickets": wkts,
        "average": r2(runs, wkts),
        "economy": r2(6 * runs, leg),
        "strike_rate": r2(leg, wkts),
        "maidens": mdns,
        "dot_balls": dots,
        "strict_dot_balls": sdots,
        "dot_ball_percentage": r2(100 * dots, leg),
        "strict_dot_ball_percentage": r2(100 * sdots, leg),
        "fours_conceded": f4,
        "sixes_conceded": s6,
        "boundary_ball_pct_conceded": r2(100 * (f4 + s6), leg + nb),
        "wides_balls": wb,
        "wides_runs": wr,
        "noballs_balls": nb,
        "noballs_runs": nr,
        "four_wicket_hauls": sum(1 for r in rows if r["wickets"] == 4),
        "five_wicket_hauls": sum(1 for r in rows if r["wickets"] >= 5),
    }


def best_sort_key(r: dict):
    # Matches stats_pipeline.py: wickets DESC, runs_conceded ASC, legal_balls ASC, match_date DESC NULLS LAST, match_id DESC
    date_ord = r["match_date"] or ""
    return (-r["wickets"], r["runs_conceded"], r["legal_balls"], "" if r["match_date"] else "~", -int(date_ord.replace("-", "") or 0), -r["match_id"])


def expected_overview(pid: str, pname: str, matches_set: set, rows: list[dict]) -> dict:
    base = agg_split(rows)
    base.update({"player_id": pid, "player_name": pname, "matches": len(matches_set)})
    if not rows:
        base.update({
            "best_wickets": None,
            "best_runs_conceded": None,
            "best_legal_balls": None,
            "best_overs": None,
            "best_bowling": None,
            "best_match_id": None,
        })
    else:
        best = min(rows, key=best_sort_key)
        base.update({
            "best_wickets": best["wickets"],
            "best_runs_conceded": best["runs_conceded"],
            "best_legal_balls": best["legal_balls"],
            "best_overs": fmt_overs(best["legal_balls"]),
            "best_bowling": f"{best['wickets']}/{best['runs_conceded']}",
            "best_match_id": best["match_id"],
        })
    return base


def expected_seasons(rows: list[dict]) -> list[dict]:
    grp = defaultdict(list)
    for r in rows:
        grp[r["season"]].append(r)
    return [{**agg_split(grp[k]), "season": k} for k in sorted(grp.keys())]


def expected_opponents(rows: list[dict]) -> list[dict]:
    grp = defaultdict(list)
    for r in rows:
        grp[r["opponent"]].append(r)
    return sorted(
        [{**agg_split(g), "opponent": opp} for opp, g in grp.items()],
        key=lambda d: (-d["wickets"], d["runs_conceded"], d["opponent"]),
    )


def expected_venues(rows: list[dict]) -> list[dict]:
    grp = defaultdict(list)
    for r in rows:
        grp[r["venue"]].append(r)
    return sorted(
        [{**agg_split(g), "venue": ven} for ven, g in grp.items()],
        key=lambda d: (-d["wickets"], d["runs_conceded"], d["venue"] is None, d["venue"] or ""),
    )


def expected_innings_type(rows: list[dict]) -> list[dict]:
    grp = defaultdict(list)
    for r in rows:
        grp[(r["innings_number"], r["innings_type"])].append(r)
    return [
        {**agg_split(grp[(inum, itype)]), "innings_number": inum, "innings_type": itype}
        for inum, itype in sorted(grp.keys())
    ]


def expected_wicket_types(pid: str, pname: str, rows: list[dict], kinds: list[tuple[bool, str]], inc_shortened: bool) -> dict:
    inn = len(rows)
    filtered_kinds = [k for is_sh, k in kinds if inc_shortened or not is_sh]
    wkts = len(filtered_kinds)
    counts = Counter(filtered_kinds)
    return {
        "player_id": pid,
        "player_name": pname,
        "innings": inn,
        "wickets": wkts,
        "breakdown": [
            {"wicket_type": wt, "count": cnt, "percentage_of_wickets": r2(100 * cnt, wkts)}
            for wt, cnt in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
    }


def expected_discipline(pid: str, pname: str, rows: list[dict]) -> dict:
    leg = sum(r["legal_balls"] for r in rows)
    tot = sum(r["total_deliveries"] for r in rows)
    wb = sum(r["wides_balls"] for r in rows)
    wr = sum(r["wides_runs"] for r in rows)
    nb = sum(r["noballs_balls"] for r in rows)
    nr = sum(r["noballs_runs"] for r in rows)
    f4 = sum(r["fours_conceded"] for r in rows)
    s6 = sum(r["sixes_conceded"] for r in rows)
    dots = sum(r["dot_balls"] for r in rows)
    sdots = sum(r["strict_dot_balls"] for r in rows)
    return {
        "player_id": pid,
        "player_name": pname,
        "innings": len(rows),
        "legal_balls": leg,
        "total_deliveries": tot,
        "illegal_deliveries": wb + nb,
        "wides_balls": wb,
        "wides_runs": wr,
        "noballs_balls": nb,
        "noballs_runs": nr,
        "legal_delivery_percentage": r2(100 * leg, tot),
        "wide_delivery_percentage": r2(100 * wb, tot),
        "noball_delivery_percentage": r2(100 * nb, tot),
        "fours_conceded": f4,
        "sixes_conceded": s6,
        "boundary_ball_pct_conceded": r2(100 * (f4 + s6), leg + nb),
        "dot_balls": dots,
        "strict_dot_balls": sdots,
        "dot_ball_percentage": r2(100 * dots, leg),
        "strict_dot_ball_percentage": r2(100 * sdots, leg),
    }


def expected_best(rows: list[dict], limit: int = 10) -> list[dict]:
    keep = (
        "match_id", "match_date", "season", "bowling_team", "opponent", "venue",
        "wickets", "runs_conceded", "legal_balls", "overs", "maidens",
        "economy", "strike_rate", "is_shortened_innings",
    )
    ranked = sorted(rows, key=best_sort_key)[:limit]
    return [{k: r[k] for k in keep} for r in ranked]


def expected_innings_list(rows: list[dict]) -> list[dict]:
    keep = (
        "match_id", "match_date", "season", "bowling_team", "opponent", "venue",
        "innings_number", "innings_type", "legal_balls", "total_deliveries", "overs",
        "runs_conceded", "wickets", "maidens", "dot_balls", "strict_dot_balls",
        "dot_ball_percentage", "strict_dot_ball_percentage", "fours_conceded",
        "sixes_conceded", "boundary_ball_pct_conceded", "wides_balls", "wides_runs",
        "noballs_balls", "noballs_runs", "average", "economy", "strike_rate",
        "is_shortened_innings",
    )
    ordered = sorted(rows, key=lambda r: (r["match_date"] or "", r["match_id"]), reverse=True)
    return [{k: r[k] for k in keep} for r in ordered]


def run_perf(client, db_url_ro: str, chahal_id: str):
    endpoints = [
        ("overview", f"/players/{chahal_id}/bowling/overview", {}),
        ("seasons", f"/players/{chahal_id}/bowling/seasons", {}),
        ("opponents", f"/players/{chahal_id}/bowling/opponents", {}),
        ("venues", f"/players/{chahal_id}/bowling/venues", {}),
        ("innings-type", f"/players/{chahal_id}/bowling/innings-type", {}),
        ("wicket-types", f"/players/{chahal_id}/bowling/wicket-types", {}),
        ("discipline", f"/players/{chahal_id}/bowling/discipline", {}),
        ("best-performances (limit=10)", f"/players/{chahal_id}/bowling/best-performances", {"limit": 10}),
        ("innings (limit=50)", f"/players/{chahal_id}/bowling/innings", {"limit": 50}),
        ("innings (limit=200)", f"/players/{chahal_id}/bowling/innings", {"limit": 200}),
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
    parser = argparse.ArgumentParser(description="Independent Step 3D bowling API reconciliation")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--include-perf", action="store_true")
    args = parser.parse_args()

    db_url_ro = _get_readonly_db_url()
    os.environ["DATABASE_URL"] = db_url_ro
    sys.path.insert(0, str(ROOT / "backend"))
    from fastapi.testclient import TestClient
    from app.main import app

    team_aliases, venue_aliases, innings_meta, players, shortened_mismatch = load_meta(db_url_ro)
    print(f"DB shortened mismatch vs match_innings.phase_eligibility: {shortened_mismatch}")
    assert shortened_mismatch == 0

    file_count, matches_by_pid, spells_by_pid, wkt_kinds_by_pid = compute_from_raw(
        args.raw_dir, team_aliases, venue_aliases, innings_meta
    )
    print(f"Parsed {file_count} raw Cricsheet JSON files independently.")

    # Verify global reference totals from raw JSON
    raw_totals = Counter()
    for rows in spells_by_pid.values():
        for r in rows:
            raw_totals["legal_balls"] += r["legal_balls"]
            raw_totals["runs_conceded"] += r["runs_conceded"]
            raw_totals["wickets"] += r["wickets"]
            raw_totals["dot_balls"] += r["dot_balls"]
            raw_totals["strict_dot_balls"] += r["strict_dot_balls"]
            if r["wickets"] == 4:
                raw_totals["four_wicket_hauls"] += 1
            elif r["wickets"] >= 5:
                raw_totals["five_wicket_hauls"] += 1
    print("RAW_REFERENCE_TOTALS:", dict(raw_totals))
    for k, exp_v in REFERENCE_TOTALS.items():
        assert raw_totals[k] == exp_v, f"Raw total mismatch for {k}: got {raw_totals[k]}, expected {exp_v}"

    client = TestClient(app)
    eligible_200 = 0
    officials_404 = 0
    sub_empty = 0
    non_bowler_empty = 0
    zero_wkt_bowlers = 0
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
        ov_resp = client.get(f"/players/{pid}/bowling/overview")
        if not eligible:
            assert ov_resp.status_code == 404, f"Officials-only {pid} returned {ov_resp.status_code}"
            for suffix in (
                "seasons", "opponents", "venues", "innings-type",
                "wicket-types", "discipline", "best-performances", "innings",
            ):
                assert client.get(f"/players/{pid}/bowling/{suffix}").status_code == 404
            officials_404 += 1
            continue

        assert ov_resp.status_code == 200, f"Eligible {pid} returned {ov_resp.status_code}"
        eligible_200 += 1
        all_rows = spells_by_pid[pid]
        full_rows = [r for r in all_rows if not r["is_shortened_innings"]]

        ov = ov_resp.json()
        check("overview", pid, ov, expected_overview(pid, pname, matches_by_pid[pid], all_rows))
        for k in REFERENCE_TOTALS:
            api_totals[k] += ov[k]
        if not in_squad and in_wf and ov["matches"] == 0 and ov["innings"] == 0:
            sub_empty += 1
        if ov["innings"] == 0:
            non_bowler_empty += 1
        elif ov["wickets"] == 0:
            zero_wkt_bowlers += 1

        for inc, rows in (("true", all_rows), ("false", full_rows)):
            inc_bool = inc == "true"
            tag = f"inc={inc}"
            check(f"seasons[{tag}]", pid,
                  client.get(f"/players/{pid}/bowling/seasons", params={"include_shortened": inc}).json(),
                  expected_seasons(rows))
            check(f"opponents[{tag}]", pid,
                  client.get(f"/players/{pid}/bowling/opponents", params={"include_shortened": inc}).json(),
                  expected_opponents(rows))
            check(f"venues[{tag}]", pid,
                  client.get(f"/players/{pid}/bowling/venues", params={"include_shortened": inc}).json(),
                  expected_venues(rows))
            check(f"innings-type[{tag}]", pid,
                  client.get(f"/players/{pid}/bowling/innings-type", params={"include_shortened": inc}).json(),
                  expected_innings_type(rows))
            wt_actual = client.get(f"/players/{pid}/bowling/wicket-types", params={"include_shortened": inc}).json()
            check(f"wicket-types[{tag}]", pid, wt_actual,
                  expected_wicket_types(pid, pname, rows, wkt_kinds_by_pid[pid], inc_bool))
            if sum(e["count"] for e in wt_actual["breakdown"]) != wt_actual["wickets"]:
                mismatches[f"wicket_types_sum[{tag}]"] += 1
            check(f"discipline[{tag}]", pid,
                  client.get(f"/players/{pid}/bowling/discipline", params={"include_shortened": inc}).json(),
                  expected_discipline(pid, pname, rows))
            check(f"best-performances[{tag}]", pid,
                  client.get(f"/players/{pid}/bowling/best-performances", params={"include_shortened": inc, "limit": 10}).json(),
                  expected_best(rows, limit=10))

            exp_hist = expected_innings_list(rows)
            got_hist = []
            skip = 0
            while True:
                hr = client.get(
                    f"/players/{pid}/bowling/innings",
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

    print(
        f"SWEEP: eligible_200={eligible_200}, officials_404={officials_404}, "
        f"sub_empty={sub_empty}, non_bowler_empty={non_bowler_empty}, "
        f"zero_wkt_bowlers={zero_wkt_bowlers}, checked_calls={checked_calls}"
    )
    print("API_REFERENCE_TOTALS:", dict(api_totals))
    for k, exp_v in REFERENCE_TOTALS.items():
        assert api_totals[k] == exp_v, f"API total mismatch for {k}: got {api_totals[k]}, expected {exp_v}"

    print(f"MISMATCHES: {dict(mismatches)}")
    if mismatch_samples:
        for label, samples in mismatch_samples.items():
            print(f"SAMPLE {label}: {samples[0][0]}")
        raise SystemExit(1)

    # Benchmark summary (looked up by name, no hardcoded player IDs)
    by_name = defaultdict(list)
    for pid, pname, in_squad, in_wf in players:
        if in_squad or in_wf:
            by_name[pname].append(pid)

    summary = {}
    for pname in BENCHMARK_NAMES:
        pid = by_name[pname][0]
        summary[pname] = client.get(f"/players/{pid}/bowling/overview").json()

    # Dynamic zero-wicket bowler and squad non-bowler
    zw_pid = next(
        pid for pid, _pn, in_s, _in_w in players
        if in_s and spells_by_pid[pid] and sum(r["wickets"] for r in spells_by_pid[pid]) == 0
    )
    nb_pid = next(
        pid for pid, _pn, in_s, _in_w in players
        if in_s and not spells_by_pid[pid]
    )
    summary["zero_wicket_bowler_example"] = client.get(f"/players/{zw_pid}/bowling/overview").json()
    summary["non_bowler_example"] = client.get(f"/players/{nb_pid}/bowling/overview").json()
    print("BENCHMARKS:", json.dumps(summary, indent=2))

    # Example rich payloads for YS Chahal
    chahal_id = by_name["YS Chahal"][0]
    examples = {
        "overview": client.get(f"/players/{chahal_id}/bowling/overview").json(),
        "wicket_types": client.get(f"/players/{chahal_id}/bowling/wicket-types").json(),
        "discipline": client.get(f"/players/{chahal_id}/bowling/discipline").json(),
        "innings_type": client.get(f"/players/{chahal_id}/bowling/innings-type").json(),
        "best_top2": client.get(f"/players/{chahal_id}/bowling/best-performances", params={"limit": 2}).json(),
        "innings_latest2": client.get(f"/players/{chahal_id}/bowling/innings", params={"limit": 2}).json(),
    }
    print("EXAMPLES_CHAHAL:", json.dumps(examples, indent=2))

    if args.include_perf:
        run_perf(client, db_url_ro, chahal_id)

    print("RESULT: PASS")


if __name__ == "__main__":
    main()
