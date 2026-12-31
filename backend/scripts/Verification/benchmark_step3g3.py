"""Reproducible local read-only API benchmark & concurrency harness (Step 3G.3).

Starts an isolated single-worker Uvicorn server against an explicitly validated
read-only local PostgreSQL target, runs sequential warm/first-request benchmarks,
concurrent stress/mixed workloads (1, 2, 4, 8, 16), samples API-server RSS
separately from the client/PostgreSQL, captures response digests/bodies for
before/after diffing, and reliably terminates the server subprocess.

Usage:
  VERIFY_DATABASE_URL=postgresql://user@localhost:5432/cricketiq_wicket_identity_rehearsal_3g2b \
    python3 backend/scripts/Verification/benchmark_step3g3.py \
    --output ~/Backups/CricketIQ/step3g3_baseline.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend" / "scripts" / "Verification"))
from local_readonly import REHEARSAL_DATABASE, connect_readonly, verified_readonly_url  # noqa: E402

_BENCH_APP_NAME = f'cricketiq_step3g3_{os.getpid()}'


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    k = (len(s) - 1) * p
    f, c = math.floor(k), math.ceil(k)
    if f == c:
        return round(s[int(k)], 2)
    return round(s[f] + (s[c] - s[f]) * (k - f), 2)


def _rss_mib(pid: int) -> float | None:
    try:
        out = subprocess.check_output(["ps", "-o", "rss=", "-p", str(pid)], text=True).strip()
        return round(int(out) / 1024.0, 2) if out else None
    except Exception:
        return None


def _pg_active_connections(db_url: str, db_name: str) -> int | None:
    try:
        conn = connect_readonly(db_url)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM pg_stat_activity WHERE datname = %s AND application_name = %s",
                    (db_name, _BENCH_APP_NAME),
                )
                return int(cur.fetchone()[0])
        finally:
            conn.close()
    except Exception:
        return None


def _db_checksums(db_url: str) -> dict[str, Any]:
    """Capture read-only row counts and ordered projection checksums (excl. last_updated)."""
    conn = connect_readonly(db_url)
    tables = [
        ("matches", "match_id", "*"),
        ("players", "player_id", "*"),
        ("match_squads", "match_id, player_id", "*"),
        ("teams", "team_id", "*"),
        ("team_aliases", "original_name", "*"),
        ("venues", "venue_id", "*"),
        ("venue_aliases", "original_name", "*"),
        ("deliveries", "delivery_id", "*"),
        ("wickets", "wicket_id", "*"),
        ("wicket_fielders", "wicket_id, fielder_seq", "*"),
        ("match_innings", "match_id, innings_number", "*"),
        ("player_match_stats", "match_id, player_id", "*"),
        ("player_bowling_match_stats", "match_id, player_id", "*"),
        (
            "player_career_stats",
            "player_id",
            "player_id, player_name, matches, innings, not_outs, runs, balls_faced, "
            "highest_score, highest_score_not_out, average, strike_rate, hundreds, fifties, "
            "thirties, ducks, fours, sixes, dot_balls, singles, doubles, triples, "
            "boundary_percentage, balls_per_boundary, runs_per_match, runs_per_innings",
        ),
        (
            "player_bowling_career_stats",
            "player_id",
            "player_id, player_name, matches_bowled, legal_balls, total_deliveries, runs_conceded, "
            "wickets, maidens, dot_balls, strict_dot_balls, fours_conceded, sixes_conceded, "
            "wides_balls, wides_runs, noballs_balls, noballs_runs, four_wicket_hauls, "
            "five_wicket_hauls, best_wickets, best_runs_conceded, best_legal_balls, best_match_id, "
            "economy, average, strike_rate, boundary_ball_pct_conceded",
        ),
        (
            "player_fielding_career_stats",
            "player_id",
            "player_id, player_name, catches_primary, catches_substitute, catches_cnb, catches_total, "
            "stumpings_primary, stumpings_substitute, stumpings_total, run_outs_solo_primary, "
            "run_outs_solo_substitute, run_outs_assisted_primary, run_outs_assisted_substitute, "
            "run_outs_total_primary, run_outs_total_substitute, run_outs_total, involvements_total",
        ),
        ("player_stats", "player_id", "*"),
    ]
    result: dict[str, Any] = {}
    try:
        with conn.cursor() as cur:
            for tbl, order_by, cols in tables:
                row_expr = f"{tbl}::text" if cols == "*" else f"ROW({cols})::text"
                ord_expr = f"{order_by}" if "," not in order_by else f"ROW({order_by})"
                cur.execute(
                    f"SELECT COUNT(*), md5(COALESCE(string_agg(row_txt, '|' ORDER BY ord_key), '')) "
                    f"FROM (SELECT {row_expr} AS row_txt, {ord_expr} AS ord_key FROM {tbl}) t"
                )
                cnt, digest = cur.fetchone()
                result[tbl] = {"count": int(cnt), "md5": digest}
    finally:
        conn.close()
    return result


def _discover_players(db_url: str) -> dict[str, dict[str, Any]]:
    """Select deterministic representative players from the DB without hardcoding IDs."""
    conn = connect_readonly(db_url)
    try:
        with conn.cursor() as cur:
            def one(sql: str, params: tuple = ()) -> dict[str, Any]:
                cur.execute(sql, params)
                row = cur.fetchone()
                if row is None:
                    raise RuntimeError(f"Could not discover player for: {sql}")
                return {"player_id": row[0], "player_name": row[1]}

            # High-volume batter (V Kohli / max runs)
            high_bat = one(
                "SELECT player_id, player_name FROM player_career_stats ORDER BY runs DESC, player_id ASC LIMIT 1"
            )
            # High-volume bowler (YS Chahal / max wickets)
            high_bowl = one(
                "SELECT player_id, player_name FROM player_bowling_career_stats ORDER BY wickets DESC, player_id ASC LIMIT 1"
            )
            # High-volume fielder (MS Dhoni / max involvements)
            high_field = one(
                "SELECT player_id, player_name FROM player_fielding_career_stats ORDER BY involvements_total DESC, player_id ASC LIMIT 1"
            )
            # All-rounder (RA Jadeja or high batting + bowling)
            all_rounder = one(
                "SELECT c.player_id, c.player_name FROM player_career_stats c "
                "JOIN player_bowling_career_stats b ON b.player_id = c.player_id "
                "WHERE c.runs >= 2500 AND b.wickets >= 150 "
                "ORDER BY (c.runs + 25 * b.wickets) DESC, c.player_id ASC LIMIT 1"
            )
            # Average-volume batter (median innings)
            avg_bat = one(
                "SELECT player_id, player_name FROM player_career_stats WHERE innings BETWEEN 25 AND 35 "
                "ORDER BY innings ASC, player_id ASC LIMIT 1"
            )
            # Sparse batter (1-2 innings)
            sparse_bat = one(
                "SELECT player_id, player_name FROM player_career_stats WHERE innings = 1 "
                "ORDER BY player_id ASC LIMIT 1"
            )
            # Substitute-only fielder (absent from match_squads)
            sub_only = one(
                "SELECT p.player_id, p.player_name FROM players p "
                "WHERE NOT EXISTS (SELECT 1 FROM match_squads ms WHERE ms.player_id = p.player_id) "
                "AND EXISTS (SELECT 1 FROM wicket_fielders wf WHERE wf.fielder_id = p.player_id) "
                "ORDER BY p.player_id ASC LIMIT 1"
            )
            # Eligible squad player with 0 batting innings and 0 bowling appearances
            no_app = one(
                "SELECT c.player_id, c.player_name FROM player_career_stats c "
                "WHERE c.innings = 0 AND NOT EXISTS (SELECT 1 FROM player_bowling_career_stats b WHERE b.player_id = c.player_id) "
                "ORDER BY c.player_id ASC LIMIT 1"
            )
            # Representative match id & team
            cur.execute("SELECT match_id FROM matches ORDER BY match_date DESC NULLS LAST, match_id DESC LIMIT 1")
            latest_match = int(cur.fetchone()[0])
            cur.execute("SELECT team_name FROM teams ORDER BY team_name ASC LIMIT 1")
            sample_team = cur.fetchone()[0]
    finally:
        conn.close()

    return {
        "high_bat": high_bat,
        "high_bowl": high_bowl,
        "high_field": high_field,
        "all_rounder": all_rounder,
        "avg_bat": avg_bat,
        "sparse_bat": sparse_bat,
        "sub_only": sub_only,
        "no_app": no_app,
        "latest_match": {"match_id": latest_match},
        "sample_team": {"team_name": sample_team},
    }


def _build_cases(meta: dict[str, dict[str, Any]]) -> list[tuple[str, str, str]]:
    """Return (label, category, path_with_query) covering all 31 advanced + legacy endpoints."""
    hb = meta["high_bat"]["player_id"]
    hw = meta["high_bowl"]["player_id"]
    hf = meta["high_field"]["player_id"]
    ar = meta["all_rounder"]["player_id"]
    ab = meta["avg_bat"]["player_id"]
    sb = meta["sparse_bat"]["player_id"]
    so = meta["sub_only"]["player_id"]
    na = meta["no_app"]["player_id"]
    mid = meta["latest_match"]["match_id"]
    team = quote(meta["sample_team"]["team_name"], safe="")

    cases: list[tuple[str, str, str]] = [
        # All 8 Batting endpoints (high-volume)
        ("bat.overview[high]", "aggregate", f"/players/{hb}/batting/overview"),
        ("bat.seasons[high]", "aggregate", f"/players/{hb}/batting/seasons"),
        ("bat.positions[high]", "aggregate", f"/players/{hb}/batting/positions"),
        ("bat.dismissals[high]", "aggregate", f"/players/{hb}/batting/dismissals"),
        ("bat.innings-type[high]", "aggregate", f"/players/{hb}/batting/innings-type"),
        ("bat.opponents[high]", "aggregate", f"/players/{hb}/batting/opponents"),
        ("bat.venues[high]", "aggregate", f"/players/{hb}/batting/venues"),
        ("bat.innings.def50[high]", "aggregate", f"/players/{hb}/batting/innings"),
        ("bat.innings.max200[high]", "aggregate", f"/players/{hb}/batting/innings?limit=200"),
        ("bat.innings.late[high]", "aggregate", f"/players/{hb}/batting/innings?skip=250&limit=50"),
        ("bat.innings.empty[high]", "aggregate", f"/players/{hb}/batting/innings?skip=500&limit=50"),
        # All 9 Bowling endpoints (high-volume)
        ("bowl.overview[high]", "aggregate", f"/players/{hw}/bowling/overview"),
        ("bowl.seasons[high]", "aggregate", f"/players/{hw}/bowling/seasons"),
        ("bowl.opponents[high]", "aggregate", f"/players/{hw}/bowling/opponents"),
        ("bowl.venues[high]", "aggregate", f"/players/{hw}/bowling/venues"),
        ("bowl.innings-type[high]", "aggregate", f"/players/{hw}/bowling/innings-type"),
        ("bowl.wicket-types[high]", "aggregate", f"/players/{hw}/bowling/wicket-types"),
        ("bowl.discipline[high]", "aggregate", f"/players/{hw}/bowling/discipline"),
        ("bowl.best[high]", "aggregate", f"/players/{hw}/bowling/best-performances?limit=10"),
        ("bowl.innings.def50[high]", "aggregate", f"/players/{hw}/bowling/innings"),
        ("bowl.innings.max200[high]", "aggregate", f"/players/{hw}/bowling/innings?limit=200"),
        # All 6 Fielding endpoints (high-volume)
        ("field.overview[high]", "aggregate", f"/players/{hf}/fielding/overview"),
        ("field.seasons[high]", "aggregate", f"/players/{hf}/fielding/seasons"),
        ("field.opponents[high]", "aggregate", f"/players/{hf}/fielding/opponents"),
        ("field.venues[high]", "aggregate", f"/players/{hf}/fielding/venues"),
        ("field.dismissal-types[high]", "aggregate", f"/players/{hf}/fielding/dismissal-types"),
        ("field.matches.def50[high]", "aggregate", f"/players/{hf}/fielding/matches"),
        ("field.matches.max200[high]", "aggregate", f"/players/{hf}/fielding/matches?limit=200"),
        ("field.matches.late[high]", "aggregate", f"/players/{hf}/fielding/matches?skip=150&limit=50"),
        # All 8 Step 3F advanced endpoints (high-volume)
        ("bat.matchups.def50[high]", "matchup", f"/players/{hb}/batting/matchups"),
        ("bat.matchups.max200[high]", "matchup", f"/players/{hb}/batting/matchups?limit=200"),
        ("bat.matchups.season[high]", "matchup", f"/players/{hb}/batting/matchups?season=2025"),
        ("bowl.matchups.def50[high]", "matchup", f"/players/{hw}/bowling/matchups"),
        ("bowl.matchups.max200[high]", "matchup", f"/players/{hw}/bowling/matchups?limit=200"),
        ("bat.phases[high]", "phase", f"/players/{hb}/batting/phases"),
        ("bat.phases.season[high]", "phase", f"/players/{hb}/batting/phases?season=2025"),
        ("bowl.phases[high]", "phase", f"/players/{hw}/bowling/phases"),
        ("bowl.phases.season[high]", "phase", f"/players/{hw}/bowling/phases?season=2025"),
        ("bat.form[high]", "aggregate", f"/players/{hb}/batting/form?limit=10"),
        ("bowl.form[high]", "aggregate", f"/players/{hw}/bowling/form?limit=10"),
        ("bat.consistency[high]", "aggregate", f"/players/{hb}/batting/consistency"),
        ("bowl.consistency[high]", "aggregate", f"/players/{hw}/bowling/consistency"),
        # Representative cohort checks (all-rounder, average, sparse, sub-only, no-appearance)
        ("bat.phases[all_rounder]", "phase", f"/players/{ar}/batting/phases"),
        ("bowl.phases[all_rounder]", "phase", f"/players/{ar}/bowling/phases"),
        ("bat.phases[avg]", "phase", f"/players/{ab}/batting/phases"),
        ("bat.matchups[avg]", "matchup", f"/players/{ab}/batting/matchups"),
        ("bat.phases[sparse]", "phase", f"/players/{sb}/batting/phases"),
        ("field.overview[sub_only]", "aggregate", f"/players/{so}/fielding/overview"),
        ("bat.overview[sub_only]", "aggregate", f"/players/{so}/batting/overview"),
        ("bat.phases[no_app]", "phase", f"/players/{na}/batting/phases"),
        ("bowl.overview[no_app]", "aggregate", f"/players/{na}/bowling/overview"),
        # Representative legacy endpoints
        ("legacy.dashboard", "legacy", "/analytics/dashboard"),
        ("legacy.players.def50", "legacy", "/players"),
        ("legacy.players.search", "legacy", "/players/search?q=Kohli"),
        ("legacy.player.career[high]", "legacy", f"/players/{hb}/career"),
        ("legacy.player.recent[high]", "legacy", f"/players/{hb}/recent-innings"),
        ("legacy.matches.def50", "legacy", "/matches"),
        ("legacy.scorecard", "legacy", f"/matches/{mid}/scorecard"),
        ("legacy.team.profile", "legacy", f"/teams/{team}"),
        ("legacy.venue.top", "legacy", "/venue-analytics/top-venues"),
        ("legacy.vs-bowler[high]", "legacy", f"/players/{hb}/vs-bowler?bowler={hw}"),
    ]
    return cases


def _http_get(url: str, timeout: float = 30.0) -> tuple[int, bytes, dict[str, str], float]:
    req = Request(url, headers={"Accept": "application/json"})
    t0 = time.perf_counter()
    try:
        with urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            dt = (time.perf_counter() - t0) * 1000.0
            headers = {k.lower(): v for k, v in resp.headers.items()}
            return int(resp.status), body, headers, dt
    except HTTPError as exc:
        body = exc.read()
        dt = (time.perf_counter() - t0) * 1000.0
        headers = {k.lower(): v for k, v in exc.headers.items()}
        return int(exc.code), body, headers, dt


def _run_concurrent_workload(
    base_url: str,
    paths: list[str],
    concurrency: int,
    total_requests: int,
    server_pid: int,
    db_url: str,
    db_name: str,
    timeout: float = 30.0,
) -> dict[str, Any]:
    latencies: list[float] = []
    ok = 0
    errors = 0
    timeouts = 0
    peak_rss = _rss_mib(server_pid) or 0.0
    max_pg_conns = _pg_active_connections(db_url, db_name) or 0
    stop_flag = threading.Event()

    def sampler():
        nonlocal peak_rss, max_pg_conns
        while not stop_flag.is_set():
            r = _rss_mib(server_pid)
            if r is not None and r > peak_rss:
                peak_rss = r
            c = _pg_active_connections(db_url, db_name)
            if c is not None and c > max_pg_conns:
                max_pg_conns = c
            stop_flag.wait(0.05)

    t_samp = threading.Thread(target=sampler, daemon=True)
    t_samp.start()
    t_start = time.perf_counter()
    try:
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futs = [
                pool.submit(_http_get, f"{base_url}{paths[i % len(paths)]}", timeout)
                for i in range(total_requests)
            ]
            for fut in as_completed(futs):
                try:
                    status, _body, _hdrs, dt = fut.result()
                    latencies.append(dt)
                    if status == 200:
                        ok += 1
                    else:
                        errors += 1
                except TimeoutError:
                    timeouts += 1
                except URLError as exc:
                    if isinstance(exc.reason, socket.timeout):
                        timeouts += 1
                    else:
                        errors += 1
                except Exception:
                    errors += 1
    finally:
        wall_s = time.perf_counter() - t_start
        stop_flag.set()
        t_samp.join(timeout=2.0)

    return {
        "concurrency": concurrency,
        "total_requests": total_requests,
        "ok": ok,
        "errors": errors,
        "timeouts": timeouts,
        "wall_seconds": round(wall_s, 3),
        "throughput_rps": round(ok / wall_s, 2) if wall_s > 0 else 0.0,
        "p50_ms": _percentile(latencies, 0.50),
        "p95_ms": _percentile(latencies, 0.95),
        "max_ms": round(max(latencies), 2) if latencies else None,
        "peak_server_rss_mib": round(peak_rss, 2),
        "max_pg_connections": max_pg_conns,
    }


def _run_stability_workload(
    base_url: str, paths: list[str], concurrency: int, duration: int,
    server_pid: int, db_url: str, db_name: str, timeout: float,
) -> dict[str, Any]:
    """Keep only `concurrency` requests in flight; stop on failures or high RSS."""
    stop = threading.Event()
    start = time.perf_counter()
    deadline = start + duration
    initial_rss = _rss_mib(server_pid)
    if initial_rss is None:
        raise RuntimeError('Cannot measure isolated API-server memory')
    peak = initial_rss
    pg_min = pg_max = _pg_active_connections(db_url, db_name)
    if pg_min is None:
        raise RuntimeError('Cannot measure local PostgreSQL connections')
    results = [[], 0, 0, 0]  # latencies, HTTP errors, timeouts, other errors
    sample_error = []
    lock = threading.Lock()

    def sample():
        nonlocal peak, pg_min, pg_max
        while not stop.wait(0.25):
            rss = _rss_mib(server_pid)
            pg = _pg_active_connections(db_url, db_name)
            if rss is None or pg is None:
                sample_error.append('Memory or database connection sampling failed')
                stop.set()
                return
            peak = max(peak, rss)
            pg_min, pg_max = min(pg_min, pg), max(pg_max, pg)
            if peak > 300 or peak - initial_rss > 150:
                sample_error.append('Conservative API-server RSS stop condition reached')
                stop.set()
                return

    def worker(index: int):
        request_index = index
        while not stop.is_set() and time.perf_counter() < deadline:
            try:
                status, _body, _headers, latency = _http_get(
                    base_url + paths[request_index % len(paths)], timeout=timeout,
                )
                with lock:
                    results[0].append(latency)
                    if status != 200:
                        results[1] += 1
                        stop.set()
            except (TimeoutError, socket.timeout):
                with lock:
                    results[2] += 1
                stop.set()
            except URLError as exc:
                with lock:
                    results[2 if isinstance(exc.reason, socket.timeout) else 3] += 1
                stop.set()
            except Exception:
                with lock:
                    results[3] += 1
                stop.set()
            request_index += concurrency

    sampler = threading.Thread(target=sample, daemon=True)
    sampler.start()
    try:
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = [pool.submit(worker, i) for i in range(concurrency)]
            for future in futures:
                future.result()
    finally:
        stop.set()
        sampler.join(timeout=2)
    elapsed = time.perf_counter() - start
    if sample_error:
        raise RuntimeError(sample_error[0])
    latencies, http_errors, timeouts, other_errors = results
    peak = max(peak, _rss_mib(server_pid) or peak)
    ok = len(latencies) - http_errors
    return {
        'concurrency': concurrency, 'target_seconds': duration,
        'wall_seconds': round(elapsed, 3), 'total_requests': len(latencies) + timeouts + other_errors,
        'ok': ok, 'errors': http_errors + other_errors, 'http_errors': http_errors,
        'timeouts': timeouts, 'throughput_rps': round(ok / elapsed, 2),
        'p50_ms': _percentile(latencies, .5), 'p95_ms': _percentile(latencies, .95),
        'max_ms': round(max(latencies), 2) if latencies else None,
        'startup_level_server_rss_mib': initial_rss, 'peak_server_rss_mib': peak,
        'post_server_rss_mib': _rss_mib(server_pid),
        'min_pg_connections': pg_min, 'max_pg_connections': pg_max,
    }


def _wait_ready(base_url: str, port: int, proc: subprocess.Popen, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError('Isolated benchmark server exited before readiness')
        try:
            listener = subprocess.check_output(
                ['/usr/sbin/lsof', '-nP', '-a', f'-iTCP:{port}', '-sTCP:LISTEN', '-t'],
                text=True, stderr=subprocess.DEVNULL,
            ).splitlines()
            if listener and set(listener) != {str(proc.pid)}:
                raise RuntimeError('Benchmark port is held by an unrelated process')
            if not listener:
                time.sleep(0.1)
                continue
            status, _b, _h, _dt = _http_get(f"{base_url}/", timeout=2.0)
            if status == 200:
                return
        except RuntimeError:
            raise
        except Exception:
            time.sleep(0.1)
    raise RuntimeError("Isolated Uvicorn benchmark server failed to become ready in time.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Step 3G.3 read-only backend benchmark harness")
    parser.add_argument("--output", type=Path, required=True, help="JSON output path (recommend ~/Backups/CricketIQ/...)")
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--iterations", type=int, default=20)
    parser.add_argument("--skip-concurrency", action="store_true")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument('--stability-only', action='store_true', help='Run only 60-second mixed workloads at concurrency 8 and 16')
    parser.add_argument('--stability-seconds', type=int, default=60)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output already exists; use a unique timestamped path')
    if not (0 <= args.warmup <= 10 and 1 <= args.iterations <= 100 and
            1 <= args.stability_seconds <= 120 and 1 <= args.timeout <= 30):
        parser.error('Workload parameters exceed bounded limits')

    db_url = verified_readonly_url()
    db_name = db_url.split("://", 1)[1].split("/", 1)[1].split("?", 1)[0]
    if db_name != REHEARSAL_DATABASE:
        parser.error('Step 3G.3 benchmarks require the approved local rehearsal database')

    meta = _discover_players(db_url)
    cases = _build_cases(meta)
    checksums_before = _db_checksums(db_url)

    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    server_env = {**os.environ, "DATABASE_URL": db_url}
    server_env['PGAPPNAME'] = _BENCH_APP_NAME
    server_env['PYTHONPATH'] = str(ROOT / 'backend' / 'scripts' / 'Verification') + os.pathsep + str(ROOT / 'backend')
    cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "benchmark_readonly_app:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--workers",
        "1",
        "--log-level",
        "warning",
    ]
    proc = subprocess.Popen(
        cmd,
        cwd=str(ROOT / "backend"),
        env=server_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_ready(base_url, port, proc, timeout=15.0)
        startup_rss = _rss_mib(proc.pid)
        time.sleep(0.2)
        idle_rss = _rss_mib(proc.pid)

        sequential_results: list[dict[str, Any]] = []
        peak_seq_rss = idle_rss or 0.0
        for label, category, path in ([] if args.stability_only else cases):
            url = f"{base_url}{path}"
            first_status, first_body, first_hdrs, first_ms = _http_get(url, timeout=args.timeout)
            body_sha = hashlib.sha256(first_body).hexdigest()
            x_total = first_hdrs.get("x-total-count")

            # Warmup
            for _ in range(max(0, args.warmup - 1)):
                _http_get(url, timeout=args.timeout)

            samples: list[float] = []
            for _ in range(args.iterations):
                st, _b, _h, dt = _http_get(url, timeout=args.timeout)
                assert st == 200, f"{label} returned HTTP {st}"
                samples.append(dt)

            rss_now = _rss_mib(proc.pid)
            if rss_now is not None and rss_now > peak_seq_rss:
                peak_seq_rss = rss_now

            sequential_results.append({
                "label": label,
                "category": category,
                "path": path,
                "status": first_status,
                "response_bytes": len(first_body),
                "x_total_count": x_total,
                "body_sha256": body_sha,
                "first_request_ms": round(first_ms, 2),
                "warmup": args.warmup,
                "iterations": args.iterations,
                "p50_ms": _percentile(samples, 0.50),
                "p95_ms": _percentile(samples, 0.95),
                "max_ms": round(max(samples), 2),
            })

        concurrency_results: dict[str, list[dict[str, Any]]] = {}
        if not args.skip_concurrency or args.stability_only:
            hb = meta["high_bat"]["player_id"]
            hw = meta["high_bowl"]["player_id"]
            hf = meta["high_field"]["player_id"]
            expensive_paths = [
                f"/players/{hb}/batting/phases",
                f"/players/{hw}/bowling/phases",
                f"/players/{hb}/batting/matchups",
                f"/players/{hw}/bowling/matchups",
            ]
            mixed_paths = [
                "/analytics/dashboard",
                f"/players/{hb}/batting/overview",
                f"/players/{hb}/batting/phases",
                f"/players/{hb}/batting/matchups?limit=20",
                f"/players/{hb}/batting/form?limit=10",
                f"/players/{hb}/batting/consistency",
                f"/players/{hw}/bowling/overview",
                f"/players/{hw}/bowling/phases",
                f"/players/{hw}/bowling/form?limit=10",
                f"/players/{hf}/fielding/matches?limit=50",
            ]
            levels = () if args.stability_only else (1, 2, 4, 8, 16)
            exp_runs = []
            mix_runs = []
            for c in levels:
                n_exp = max(c * 3, 12)
                exp_runs.append(
                    _run_concurrent_workload(
                        base_url, expensive_paths, c, n_exp, proc.pid, db_url, db_name, args.timeout
                    )
                )
                n_mix = max(c * 4, 20)
                mix_runs.append(
                    _run_concurrent_workload(
                        base_url, mixed_paths, c, n_mix, proc.pid, db_url, db_name, args.timeout
                    )
                )
            concurrency_results = {"expensive": exp_runs, "mixed": mix_runs}
            if args.stability_only:
                concurrency_results = {'stability_mixed': [
                    _run_stability_workload(base_url, mixed_paths, c, args.stability_seconds,
                                            proc.pid, db_url, db_name, args.timeout)
                    for c in (8, 16)
                ]}

        post_rss = _rss_mib(proc.pid)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5.0)

    checksums_after = _db_checksums(db_url)
    assert checksums_before == checksums_after, "Database checksums changed during read-only benchmark!"

    payload = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "environment": {
            "platform": platform.platform(),
            "python": sys.version.split()[0],
            "database": db_name,
            "workers": 1,
            "application_name": _BENCH_APP_NAME,
            "warmup": args.warmup,
            "iterations": args.iterations,
        },
        "players": meta,
        "memory_mib": {
            "startup_rss": startup_rss,
            "idle_rss": idle_rss,
            "peak_sequential_rss": round(peak_seq_rss, 2),
            "post_workload_rss": post_rss,
        },
        "checksums": checksums_after,
        "checksums_before": checksums_before,
        "checksums_after": checksums_after,
        "sequential": sequential_results,
        "concurrency": concurrency_results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as output:
        json.dump(payload, output, indent=2)

    print(f"SAVED: {args.output} (chmod 600)")
    print(f"MEMORY_MIB: {payload['memory_mib']}")
    print("TOP_12_SLOWEST_P95:")
    for r in sorted(sequential_results, key=lambda x: x["p95_ms"] or 0, reverse=True)[:12]:
        print(
            f"  {r['label']:32s} p50={r['p50_ms']:7.2f}ms  p95={r['p95_ms']:7.2f}ms  "
            f"max={r['max_ms']:7.2f}ms  first={r['first_request_ms']:7.2f}ms  bytes={r['response_bytes']}"
        )
    if concurrency_results:
        for wk, runs in concurrency_results.items():
            print(f"CONCURRENCY[{wk}]:")
            for cr in runs:
                print(
                    f"  c={cr['concurrency']:2d} n={cr['total_requests']:2d} ok={cr['ok']:2d} "
                    f"err={cr['errors']} to={cr['timeouts']} rps={cr['throughput_rps']:6.2f} "
                    f"p50={cr['p50_ms']:7.2f}ms p95={cr['p95_ms']:7.2f}ms max={cr['max_ms']:7.2f}ms "
                    f"rss={cr['peak_server_rss_mib']:6.2f}MiB pg={cr['max_pg_connections']}"
                )


if __name__ == "__main__":
    main()
