"""Map historical wickets to exact raw delivery and wicket-array positions.

Uses WICKET_IDENTITY_DATABASE_URL explicitly. Dry-run rolls back by default;
--apply also requires the manifest hash printed by a successful dry-run.
"""

import argparse
import hashlib
import ipaddress
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

import psycopg2
from psycopg2.extras import execute_values

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cricsheet import (  # noqa: E402
    iter_deliveries,
    load_match_json,
    resolve_registry_id,
    validate_delivery_extras,
)

ROOT = Path(__file__).resolve().parents[3]
REHEARSAL_DATABASE = "cricketiq_wicket_identity_rehearsal_3g2b"
# Existing, explicitly disposable synthetic fixture databases only. The
# preserved acceptance, clone, and historical rehearsal databases are absent.
SYNTHETIC_DATABASES = frozenset({
    "cricketiq_phase3_test",
    "cricketiq_bowling_edge_test",
    "cricketiq_indexes_test",
    "cricketiq_integrity_test",
    "cricketiq_migration_test",
    "cricketiq_real_test",
    "cricketiq_stats_integrity_test",
    "cricketiq_wicket_test",
    "cricketiq_phase3_mig_test",
    "cricketiq_phase3_pipe_test",
    "cricketiq_phase3_gduck_test",
    "cricketiq_phase3_007_test",
})
AUTHORIZED_DATABASES = SYNTHETIC_DATABASES | {REHEARSAL_DATABASE}
PRODUCTION_APPLY_CONFIRMATION = "APPLY-WICKET-IDENTITY-TO-NEONDB"
PRODUCTION_ENV_OVERRIDES = (
    "PGHOST", "PGHOSTADDR", "PGPORT", "PGDATABASE", "PGUSER", "PGSERVICE",
    "PGSERVICEFILE", "PGOPTIONS", "PGSSLMODE", "PGREQUIRESSL", "PGGSSENCMODE",
)


def validate_target_url(raw_url: str | None) -> tuple[str, str, int, str]:
    """Reject every unapproved target before opening a database connection."""
    if not raw_url:
        raise ValueError("Set WICKET_IDENTITY_DATABASE_URL to an approved local database.")
    try:
        parts = urlsplit(raw_url)
        host, port, user = parts.hostname, parts.port, parts.username
    except ValueError as exc:
        raise ValueError("Malformed WICKET_IDENTITY_DATABASE_URL.") from exc
    name = parts.path.removeprefix("/")
    if (
        parts.scheme != "postgresql"
        or host not in {"localhost", "127.0.0.1"}
        or port is None or port < 1
        or not user
        or parts.path != f"/{name}"
        or name not in AUTHORIZED_DATABASES
        or parts.query or parts.fragment
    ):
        raise ValueError(
            "WICKET_IDENTITY_DATABASE_URL must name the approved local rehearsal "
            "database or an explicitly disposable synthetic fixture, with user and port."
        )
    return name, host, port, unquote(user)


def connect_target(raw_url: str):
    name, _host, port, user = validate_target_url(raw_url)
    try:
        conn = psycopg2.connect(raw_url, connect_timeout=20)
    except psycopg2.Error as exc:
        raise RuntimeError("Could not connect to the validated local wicket identity target.") from None
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT current_database(), current_user, host(inet_server_addr()), "
                "inet_server_port()"
            )
            db_name, db_user, server_host, server_port = cur.fetchone()
        if (
            db_name != name or db_user != user or server_port != port
            or not server_host or not ipaddress.ip_address(server_host).is_loopback
        ):
            raise RuntimeError("Connected database identity is not the approved local target.")
        conn.rollback()
        return conn
    except Exception:
        conn.close()
        raise


def validate_production_url(raw_url: str | None, expected_host: str | None) -> str:
    """Validate a single direct Neon target without exposing its credentials."""
    if not raw_url or not expected_host:
        raise ValueError("Production mode requires WICKET_IDENTITY_DATABASE_URL and --expected-neon-host.")
    if (
        not re.fullmatch(r"ep-[a-z0-9-]+\.(?:[a-z0-9-]+\.)+(?:aws|gcp|azure)\.neon\.tech", expected_host)
        or expected_host.split(".")[0].endswith("-pooler")
        or "pooler" in expected_host.split(".")
    ):
        raise ValueError("Expected host must be a direct Neon endpoint hostname, not a pooler.")
    if any(ord(ch) < 33 or ord(ch) == 127 for ch in raw_url):
        raise ValueError("Malformed production database URL.")
    try:
        parts = urlsplit(raw_url)
        host, port, user, password = parts.hostname, parts.port, parts.username, parts.password
    except ValueError:
        raise ValueError("Malformed production database URL.") from None
    if (
        parts.scheme != "postgresql" or parts.path != "/neondb"
        or parts.query != "sslmode=verify-full" or parts.fragment
        or host != expected_host or port != 5432 or user != "neondb_owner"
        or not password or parts.netloc.count("@") != 1
        or parts.netloc.rpartition("@")[2] != f"{expected_host}:5432"
        or re.search(r"%(?![0-9a-fA-F]{2})", parts.netloc)
    ):
        raise ValueError("Production URL must use the exact direct Neon host, neondb_owner, neondb, port 5432, and sslmode=verify-full only.")
    if any(os.environ.get(key) for key in PRODUCTION_ENV_OVERRIDES):
        raise ValueError("Remove libpq target, service, and TLS mode environment overrides before production mode.")
    return expected_host


def connect_production_target(raw_url: str, expected_host: str):
    """Verify effective libpq settings and server identity before backfill."""
    host = validate_production_url(raw_url, expected_host)
    try:
        conn = psycopg2.connect(raw_url, connect_timeout=20)
    except psycopg2.Error:
        raise RuntimeError("Could not connect to the validated production wicket identity target.") from None
    try:
        settings = conn.get_dsn_parameters()
        if (
            settings.get("host") != host or settings.get("port") != "5432"
            or settings.get("dbname") != "neondb" or settings.get("user") != "neondb_owner"
            or settings.get("sslmode") != "verify-full"
            or any(settings.get(key) for key in ("hostaddr", "service", "options"))
        ):
            raise RuntimeError("Effective production connection settings do not match the approved target.")
        with conn.cursor() as cur:
            cur.execute(
                "SELECT current_database(), current_user, inet_server_port(), s.ssl "
                "FROM pg_stat_ssl s WHERE s.pid = pg_backend_pid()"
            )
            row = cur.fetchone()
        if row != ("neondb", "neondb_owner", 5432, True):
            raise RuntimeError("Connected production database identity or TLS status does not match the approved target.")
        conn.rollback()
        return conn
    except Exception:
        conn.close()
        raise


def raw_files_and_manifest(raw_dir: Path, match_ids: set[int]):
    if not raw_dir.is_dir():
        raise RuntimeError("Raw Cricsheet directory does not exist.")
    files = {}
    manifest = hashlib.sha256()
    for path in sorted(raw_dir.glob("*.json"), key=lambda item: item.name):
        if not path.stem.isdecimal() or int(path.stem) in files:
            raise RuntimeError(f"Duplicate or nonnumeric raw match filename: {path.name}")
        match_id = int(path.stem)
        files[match_id] = path
        file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest.update(f"{path.name} {file_hash}\n".encode("ascii"))
    missing = sorted(match_ids - files.keys())
    extra = sorted(files.keys() - match_ids)
    if missing or extra:
        raise RuntimeError(
            f"Raw manifest does not match database matches: "
            f"missing={missing[:5]} ({len(missing)}), extra={extra[:5]} ({len(extra)})."
        )
    return files, manifest.hexdigest()


def read_raw(files):
    deliveries = {}
    wickets = {}
    for match_id, path in sorted(files.items()):
        data = load_match_json(path)
        registry = data["info"].get("registry", {}).get("people")
        if not isinstance(registry, dict):
            raise RuntimeError(f"Match {match_id}: missing player registry")
        for innings_number, over_number, sequence, ball_number, innings, delivery in iter_deliveries(data):
            extras = validate_delivery_extras(match_id, innings_number, sequence, delivery)
            runs = delivery["runs"]
            key = (match_id, innings_number, sequence)
            if key in deliveries:
                raise RuntimeError(f"Duplicate raw delivery position {key}")
            deliveries[key] = (
                over_number, ball_number, innings["team"], delivery["batter"],
                delivery["non_striker"], delivery["bowler"], runs["batter"],
                runs["extras"], runs["total"], extras[0],
                bool(runs.get("non_boundary", False)), *extras[1:],
            )
            resolve_registry_id(match_id, delivery["batter"], registry)
            resolve_registry_id(match_id, delivery["non_striker"], registry)
            resolve_registry_id(match_id, delivery["bowler"], registry)
            for event_seq, wicket in enumerate(delivery.get("wickets", []), start=1):
                if event_seq > 32767:
                    raise RuntimeError(f"Match {match_id} innings {innings_number} delivery {sequence}: event ordinal exceeds smallint")
                player_out = wicket["player_out"]
                resolve_registry_id(match_id, player_out, registry)
                legacy_key = (
                    match_id, innings_number, over_number, ball_number,
                    player_out, delivery["bowler"], wicket["kind"],
                )
                if legacy_key in wickets:
                    raise RuntimeError(f"Duplicate raw historical seven-field wicket key: {legacy_key}")
                fielders = wicket.get("fielders", [])
                if not isinstance(fielders, list):
                    raise RuntimeError(f"Invalid fielders list for raw wicket {legacy_key}")
                expected_fielders = []
                seen_fielder_ids = set()
                for fielder_seq, fielder in enumerate(fielders, start=1):
                    if not isinstance(fielder, dict):
                        raise RuntimeError(f"Invalid fielder entry for raw wicket {legacy_key}")
                    name = fielder.get("name")
                    fielder_id = resolve_registry_id(match_id, name, registry)
                    if fielder_id in seen_fielder_ids or fielder_seq > 32767:
                        raise RuntimeError(f"Duplicate fielder or invalid fielder ordinal for raw wicket {legacy_key}")
                    seen_fielder_ids.add(fielder_id)
                    if "substitute" in fielder and not isinstance(fielder["substitute"], bool):
                        raise RuntimeError(f"Non-boolean substitute flag for raw wicket {legacy_key}")
                    expected_fielders.append((fielder_seq, fielder_id, name, bool(fielder.get("substitute", False))))
                wickets[legacy_key] = (
                    sequence, event_seq, innings["team"], ", ".join(f[2] for f in expected_fielders),
                    expected_fielders, registry[player_out], registry[delivery["bowler"]],
                )
    return deliveries, wickets


def backfill(cur, raw_dir: Path, expected_manifest_sha256: str | None = None) -> dict:
    """Validate all historical rows, then fill only missing identity columns."""
    cur.execute("SET LOCAL lock_timeout = '10s'")
    cur.execute("SET LOCAL statement_timeout = '600s'")
    # Same relative order as the Phase 3 backfill; all locks block concurrent
    # writes while allowing ordinary readers during mapping and update.
    for table in ("matches", "deliveries", "wickets", "wicket_fielders", "match_squads", "players"):
        cur.execute(f"LOCK TABLE public.{table} IN SHARE ROW EXCLUSIVE MODE")
    cur.execute(
        "SELECT COUNT(*) FROM information_schema.columns WHERE table_schema='public' "
        "AND table_name='wickets' AND column_name IN ('delivery_seq','wicket_event_seq')"
    )
    if cur.fetchone()[0] != 2:
        raise RuntimeError("Migration 009 is required before wicket identity backfill")

    cur.execute("SELECT match_id FROM public.matches")
    match_ids = {row[0] for row in cur.fetchall()}
    files, manifest = raw_files_and_manifest(Path(raw_dir), match_ids)
    if expected_manifest_sha256 is not None and manifest != expected_manifest_sha256:
        raise RuntimeError("Raw manifest changed after the validated dry-run")
    raw_deliveries, raw_wickets = read_raw(files)

    cur.execute(
        "SELECT match_id, innings_number, delivery_seq, over_number, ball_number, "
        "batting_team, batter, non_striker, bowler, batter_runs, extras_runs, "
        "total_runs, wides, non_boundary, noballs, byes, legbyes, penalty "
        "FROM public.deliveries"
    )
    db_deliveries = {}
    for row in cur.fetchall():
        key = row[:3]
        if key in db_deliveries:
            raise RuntimeError(f"Duplicate stored delivery position {key}")
        db_deliveries[key] = row[3:]
    if raw_deliveries.keys() != db_deliveries.keys():
        raise RuntimeError(
            f"Delivery coverage mismatch: raw_only={list(raw_deliveries.keys() - db_deliveries.keys())[:5]}, "
            f"db_only={list(db_deliveries.keys() - raw_deliveries.keys())[:5]}"
        )
    for key, expected in raw_deliveries.items():
        if db_deliveries[key] != expected:
            raise RuntimeError(f"Stored delivery fields disagree with raw match/innings/sequence {key}")

    cur.execute("SELECT match_id, player_name, player_id FROM public.match_squads")
    squad_ids = {(mid, name): pid for mid, name, pid in cur.fetchall()}
    cur.execute("SELECT player_id FROM public.players")
    player_ids = {row[0] for row in cur.fetchall()}

    cur.execute(
        "SELECT wicket_id, match_id, innings_number, over_number, ball_number, "
        "batter_out, bowler, kind_of_wicket, batting_team, fielder, "
        "delivery_seq, wicket_event_seq FROM public.wickets"
    )
    db_wickets = {}
    for row in cur.fetchall():
        legacy_key = row[1:8]
        if legacy_key in db_wickets:
            raise RuntimeError(f"Duplicate stored historical seven-field wicket key {legacy_key}")
        db_wickets[legacy_key] = (row[0], *row[8:])
    missing = raw_wickets.keys() - db_wickets.keys()
    extra = db_wickets.keys() - raw_wickets.keys()
    if missing or extra:
        raise RuntimeError(
            f"Wicket mapping mismatch: raw_only={list(missing)[:5]} ({len(missing)}), "
            f"db_only={list(extra)[:5]} ({len(extra)})"
        )

    expected_fielders = {}
    updates = []
    unchanged = 0
    for key, (sequence, event_seq, batting_team, fielder_text, fielders, out_id, bowler_id) in raw_wickets.items():
        wicket_id, db_team, db_fielder, db_seq, db_event_seq = db_wickets[key]
        if db_team != batting_team or (db_fielder or "") != fielder_text:
            raise RuntimeError(f"Stored descriptive fields disagree for wicket {wicket_id} / {key}")
        if squad_ids.get((key[0], key[4])) != out_id or squad_ids.get((key[0], key[5])) != bowler_id:
            raise RuntimeError(f"Canonical match-scoped player ID mismatch for wicket {wicket_id} / {key}")
        for fielder_seq, fielder_id, name, is_substitute in fielders:
            if fielder_id not in player_ids:
                raise RuntimeError(f"Unknown canonical fielder ID on wicket {wicket_id} / {key}")
            expected_fielders[(wicket_id, fielder_seq)] = (fielder_id, name, is_substitute)
        if (db_seq, db_event_seq) == (None, None):
            updates.append((wicket_id, sequence, event_seq))
        elif (db_seq, db_event_seq) == (sequence, event_seq):
            unchanged += 1
        else:
            raise RuntimeError(f"Conflicting existing event identity on wicket {wicket_id} / {key}")

    cur.execute(
        "SELECT wicket_id, fielder_seq, fielder_id, fielder_name, is_substitute "
        "FROM public.wicket_fielders"
    )
    db_fielders = {(wid, seq): (fid, name, sub) for wid, seq, fid, name, sub in cur.fetchall()}
    if db_fielders != expected_fielders:
        missing_f = list(expected_fielders.keys() - db_fielders.keys())[:5]
        extra_f = list(db_fielders.keys() - expected_fielders.keys())[:5]
        conflicts = [k for k in expected_fielders.keys() & db_fielders.keys()
                     if expected_fielders[k] != db_fielders[k]][:5]
        raise RuntimeError(f"Fielder event association mismatch: missing={missing_f}, extra={extra_f}, conflicts={conflicts}")

    if updates:
        cur.execute(
            "CREATE TEMP TABLE _wicket_identity_stage "
            "(wicket_id integer PRIMARY KEY, delivery_seq integer NOT NULL, "
            "wicket_event_seq smallint NOT NULL) ON COMMIT DROP"
        )
        execute_values(
            cur,
            "INSERT INTO _wicket_identity_stage "
            "(wicket_id, delivery_seq, wicket_event_seq) VALUES %s",
            updates,
            page_size=2000,
        )
        cur.execute(
            "UPDATE public.wickets w SET delivery_seq = s.delivery_seq, "
            "wicket_event_seq = s.wicket_event_seq "
            "FROM _wicket_identity_stage s "
            "WHERE w.wicket_id = s.wicket_id "
            "AND w.delivery_seq IS NULL AND w.wicket_event_seq IS NULL"
        )
        if cur.rowcount != len(updates):
            raise RuntimeError("Wicket identity update count differed from staged mapping")

    cur.execute(
        "SELECT wicket_id, match_id, innings_number, over_number, ball_number, "
        "batter_out, bowler, kind_of_wicket, delivery_seq, wicket_event_seq "
        "FROM public.wickets"
    )
    seen_identity = set()
    verified = 0
    for wid, mid, inn, over, ball, out, bowler, kind, seq, event_seq in cur.fetchall():
        key = (mid, inn, over, ball, out, bowler, kind)
        if (seq, event_seq) != raw_wickets[key][:2]:
            raise RuntimeError(f"Post-update identity mismatch for wicket {wid}")
        identity = (mid, inn, seq, event_seq)
        if identity in seen_identity:
            raise RuntimeError(f"Duplicate post-update wicket event identity {identity}")
        seen_identity.add(identity)
        verified += 1
    return {
        "raw_manifest_sha256": manifest,
        "raw_files": len(files),
        "deliveries_verified": len(raw_deliveries),
        "wickets_verified": verified,
        "fielders_verified": len(expected_fielders),
        "updated": len(updates),
        "unchanged": unchanged,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data" / "raw")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--expected-manifest-sha256")
    parser.add_argument("--production", action="store_true")
    parser.add_argument("--expected-neon-host")
    parser.add_argument("--confirm-production-apply")
    args = parser.parse_args()
    url = os.environ.get("WICKET_IDENTITY_DATABASE_URL")
    try:
        if args.production:
            validate_production_url(url, args.expected_neon_host)
            if args.apply and args.confirm_production_apply != PRODUCTION_APPLY_CONFIRMATION:
                raise ValueError("Production --apply requires --confirm-production-apply with the exact confirmation phrase.")
            if not args.apply and args.confirm_production_apply:
                raise ValueError("--confirm-production-apply is only valid with production --apply.")
        else:
            if args.expected_neon_host or args.confirm_production_apply:
                raise ValueError("Production options require --production.")
            validate_target_url(url)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    if args.apply and (
        not args.expected_manifest_sha256
        or len(args.expected_manifest_sha256) != 64
        or any(ch not in "0123456789abcdef" for ch in args.expected_manifest_sha256)
    ):
        raise SystemExit("--apply requires --expected-manifest-sha256 from a successful dry-run")
    conn = connect_production_target(url, args.expected_neon_host) if args.production else connect_target(url)
    try:
        with conn.cursor() as cur:
            report = backfill(cur, args.raw_dir, args.expected_manifest_sha256)
        if args.apply:
            conn.commit()
            print("COMMITTED", report)
        else:
            conn.rollback()
            print("DRY RUN (rolled back)", report)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
