"""Backfill Phase 3 columns and normalized tables from raw Cricsheet JSON.

Populates:
  - deliveries.{noballs, byes, legbyes, penalty}
  - matches.{scheduled_overs, outcome_type, result_method, eliminator_team}
  - match_innings (metadata, lossless powerplay tokens + integer positions, phase classification)
  - wicket_fielders (match-scoped registry IDs, substitute flag, preserves unattributed run-outs)

Single transaction, dry run unless --apply is given, uses staging tables and bulk SQL
(zero per-row UPDATE loops), verifies every existing delivery/wicket/fielder before
accepting reruns, and detects unexpected extra or stale normalized records.
"""
import glob
import os
import sys
import time
from collections import Counter, defaultdict

from psycopg2.extras import execute_values

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cricsheet import (  # noqa: E402
    classify_match_outcome,
    extract_innings_metadata,
    iter_deliveries,
    load_match_json,
    resolve_registry_id,
    validate_delivery_extras,
)
from db_util import connect, parse_args  # noqa: E402

RAW_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "data", "raw")


def verify_target_identity(cur):
    """Return safe target database metadata without printing credentials or URLs."""
    cur.execute(
        """
        SELECT current_database(),
               COALESCE(inet_server_addr()::text, 'local_socket'),
               COALESCE(inet_server_port()::text, ''),
               current_user
        """
    )
    db_name, host, port, user = cur.fetchone()
    return {"database": db_name, "host": host, "port": port, "user": user}


def read_raw_phase3(raw_dir, match_ids):
    """Read and validate raw JSON for the requested match_ids using lossless parsing."""
    files = {
        int(os.path.splitext(os.path.basename(path))[0]): path
        for path in glob.glob(os.path.join(raw_dir, "*.json"))
    }
    missing = sorted(set(match_ids) - set(files))
    if missing:
        raise RuntimeError(f"No raw file for {len(missing)} match(es), e.g. {missing[:5]}")

    match_meta = {}
    innings_meta = {}
    raw_deliveries = defaultdict(list)
    raw_wickets = {}
    raw_fielders = defaultdict(list)  # 7-tuple wicket key -> list of (seq, id, name, is_sub)
    so_flag_mismatches = []
    unattributed_run_outs = 0
    sub_events = 0
    sub_ids = set()
    pp_resolutions = Counter()
    phase_counts = Counter()

    for match_id in sorted(match_ids):
        data = load_match_json(files[match_id])
        info = data["info"]
        outcome = classify_match_outcome(match_id, info)
        match_meta[match_id] = outcome

        registry = info.get("registry", {})
        registry_people = registry.get("people") if isinstance(registry, dict) else None
        if not isinstance(registry_people, dict):
            raise RuntimeError(f"Match {match_id}: missing or invalid info.registry.people")

        for innings_number, innings in enumerate(data["innings"], start=1):
            meta = extract_innings_metadata(
                match_id,
                innings_number,
                innings,
                outcome["scheduled_overs"],
                outcome["outcome_type"],
            )
            if (innings_number > 2) != meta["is_super_over"]:
                so_flag_mismatches.append((match_id, innings_number, meta["is_super_over"]))
            innings_meta[(match_id, innings_number)] = meta
            if meta["pp_to_resolution"] is not None:
                pp_resolutions[meta["pp_to_resolution"]] += 1
            if meta["phase_eligibility"] is not None:
                phase_counts[meta["phase_eligibility"]] += 1

        for innings_number, over_number, sequence, ball_num, innings, delivery in iter_deliveries(data):
            wides, noballs, byes, legbyes, penalty = validate_delivery_extras(
                match_id, innings_number, sequence, delivery
            )
            runs = delivery["runs"]
            identity = (
                over_number,
                ball_num,
                innings["team"],
                delivery["batter"],
                delivery["non_striker"],
                delivery["bowler"],
                runs["batter"],
                runs["extras"],
                runs["total"],
                wides,
                bool(runs.get("non_boundary", False)),
            )
            raw_deliveries[(match_id, innings_number)].append(
                (sequence, identity, (noballs, byes, legbyes, penalty))
            )

            wickets = delivery.get("wickets", [])
            if len(wickets) > 1:
                raise RuntimeError(
                    f"Match {match_id} inn {innings_number} seq {sequence}: "
                    f"multiple wickets ({len(wickets)}) on one delivery require schema extension"
                )
            for wicket in wickets:
                kind = wicket["kind"]
                wkt_key = (
                    match_id,
                    innings_number,
                    over_number,
                    ball_num,
                    wicket["player_out"],
                    delivery["bowler"],
                    kind,
                )
                if wkt_key in raw_wickets:
                    raise RuntimeError(f"Duplicate raw wicket 7-tuple: {wkt_key}")
                raw_wickets[wkt_key] = True

                fielders = wicket.get("fielders", [])
                if kind == "run out" and not fielders:
                    unattributed_run_outs += 1
                seen_fids = set()
                for fielder_seq, fielder in enumerate(fielders, start=1):
                    if not isinstance(fielder, dict):
                        raise RuntimeError(f"Invalid fielder entry on wicket {wkt_key}: {fielder!r}")
                    fielder_name = fielder.get("name")
                    fielder_id = resolve_registry_id(match_id, fielder_name, registry_people)
                    if fielder_id in seen_fids:
                        raise RuntimeError(
                            f"Duplicate fielder_id {fielder_id!r} on wicket {wkt_key}"
                        )
                    seen_fids.add(fielder_id)
                    if "substitute" in fielder and not isinstance(fielder["substitute"], bool):
                        raise RuntimeError(
                            f"Non-boolean substitute flag on wicket {wkt_key}: {fielder!r}"
                        )
                    is_sub = bool(fielder.get("substitute", False))
                    if is_sub:
                        sub_events += 1
                        sub_ids.add(fielder_id)
                    raw_fielders[wkt_key].append((fielder_seq, fielder_id, fielder_name, is_sub))

    if so_flag_mismatches:
        raise RuntimeError(
            f"Raw super_over flag disagrees with innings_number > 2: {so_flag_mismatches[:5]}"
        )

    return {
        "match_meta": match_meta,
        "innings_meta": innings_meta,
        "raw_deliveries": raw_deliveries,
        "raw_wickets": raw_wickets,
        "raw_fielders": raw_fielders,
        "stats": {
            "unattributed_run_outs": unattributed_run_outs,
            "substitute_events": sub_events,
            "distinct_substitute_ids": len(sub_ids),
            "sub_ids": sub_ids,
            "pp_resolutions": dict(pp_resolutions),
            "phase_counts": dict(phase_counts),
        },
    }


def _match_innings_tuple(meta):
    return (
        meta["match_id"],
        meta["innings_number"],
        meta["batting_team"],
        meta["is_super_over"],
        meta["target_runs"],
        meta["target_overs_raw"],
        meta["target_legal_balls"],
        meta["completed_legal_balls"],
        meta["wickets_fallen"],
        meta["is_all_out"],
        meta["has_miscounted_overs"],
        meta["miscounted_over_numbers"],
        meta["pp_type"],
        meta["pp_from_raw_token"],
        meta["pp_to_raw_token"],
        meta["pp_from_over_num"],
        meta["pp_from_ball_seq"],
        meta["pp_to_over_num"],
        meta["pp_to_ball_seq"],
        meta["pp_to_resolution"],
        meta["phase_eligibility"],
    )


def backfill_phase3(cur, raw_dir=RAW_DIR):
    """Historical post-006/pre-009 backfill; caller commits or rolls back."""
    t0 = time.perf_counter()
    target = verify_target_identity(cur)
    cur.execute("SET LOCAL lock_timeout = '10s'")
    cur.execute(
        "LOCK TABLE matches, deliveries, wickets, match_innings, wicket_fielders, "
        "match_squads, players IN SHARE ROW EXCLUSIVE MODE"
    )
    cur.execute(
        "SELECT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid='public.wickets'::regclass "
        "AND attname IN ('delivery_seq','wicket_event_seq') AND NOT attisdropped)"
    )
    if cur.fetchone()[0]:
        raise RuntimeError(
            "Historical Phase 3 backfill runs before migration 009; "
            "use backfill_wicket_identity_from_raw.py for wicket identity thereafter"
        )

    # 1. Validate matches present in DB
    cur.execute(
        """
        SELECT match_id, team_1, team_2, match_winner, match_date::text,
               scheduled_overs, outcome_type, result_method, eliminator_team
        FROM matches ORDER BY match_id
        """
    )
    db_matches = {row[0]: row for row in cur.fetchall()}
    if not db_matches:
        raise RuntimeError("matches table is empty; refusing to run Phase 3 backfill")

    parsed = read_raw_phase3(raw_dir, db_matches.keys())
    match_meta = parsed["match_meta"]
    innings_meta = parsed["innings_meta"]
    raw_deliveries = parsed["raw_deliveries"]
    raw_wickets = parsed["raw_wickets"]
    raw_fielders = parsed["raw_fielders"]

    # 2. Verify matches metadata and classify insert/update/unchanged/conflict
    match_updates = []
    match_unchanged = 0
    match_conflicts = []
    for match_id, row in db_matches.items():
        _mid, t1, t2, db_winner, db_date, db_overs, db_otype, db_method, db_elim = row
        exp = match_meta[match_id]
        if (t1, t2) != (exp["team_1"], exp["team_2"]):
            match_conflicts.append(f"match {match_id}: teams {(t1, t2)} != {(exp['team_1'], exp['team_2'])}")
            continue
        if db_date != exp["match_date"]:
            match_conflicts.append(f"match {match_id}: match_date {db_date} != {exp['match_date']}")
            continue
        if db_winner != exp["match_winner"]:
            match_conflicts.append(f"match {match_id}: match_winner {db_winner!r} != {exp['match_winner']!r}")
            continue
        exp_tuple = (exp["scheduled_overs"], exp["outcome_type"], exp["result_method"], exp["eliminator_team"])
        db_tuple = (db_overs, db_otype, db_method, db_elim)
        if db_tuple == exp_tuple:
            match_unchanged += 1
        elif db_overs is None and db_otype is None and db_method is None and db_elim is None:
            match_updates.append((match_id, *exp_tuple))
        else:
            match_conflicts.append(f"match {match_id}: existing outcome {db_tuple!r} != {exp_tuple!r}")

    if match_conflicts:
        raise RuntimeError(f"{len(match_conflicts)} match conflict(s): {match_conflicts[:5]}")

    # 3. Verify EVERY delivery positionally and compare every existing + new field
    cur.execute(
        """
        SELECT match_id, innings_number, delivery_id, delivery_seq,
               over_number, ball_number, batting_team, batter, non_striker, bowler,
               batter_runs, extras_runs, total_runs, wides, non_boundary,
               noballs, byes, legbyes, penalty
        FROM deliveries
        ORDER BY match_id, innings_number, delivery_id
        """
    )
    stored_deliveries = defaultdict(list)
    for row in cur.fetchall():
        stored_deliveries[row[:2]].append(row[2:])

    expected_inn_keys = set(raw_deliveries)
    stored_inn_keys = set(stored_deliveries)
    if expected_inn_keys != stored_inn_keys:
        missing_k = sorted(expected_inn_keys - stored_inn_keys)[:5]
        extra_k = sorted(stored_inn_keys - expected_inn_keys)[:5]
        raise RuntimeError(
            f"Delivery innings mismatch: missing={missing_k}, extra={extra_k}"
        )

    delivery_updates = []
    delivery_unchanged = 0
    delivery_conflicts = []
    for key in sorted(expected_inn_keys):
        raw_list = raw_deliveries[key]
        db_list = stored_deliveries[key]
        if len(raw_list) != len(db_list):
            delivery_conflicts.append(f"{key}: raw={len(raw_list)}, db={len(db_list)}")
            continue
        for (raw_seq, raw_ident, raw_ext), db_row in zip(raw_list, db_list):
            deliv_id = db_row[0]
            db_seq = db_row[1]
            db_ident = tuple(db_row[2:13])
            db_ext = tuple(db_row[13:17])
            if db_seq != raw_seq or db_ident != raw_ident:
                delivery_conflicts.append(
                    f"{key} seq {raw_seq} id {deliv_id}: existing {db_seq}/{db_ident} != raw {raw_seq}/{raw_ident}"
                )
                break
            if db_ext == raw_ext:
                delivery_unchanged += 1
            elif all(v is None for v in db_ext):
                delivery_updates.append((deliv_id, *raw_ext))
            else:
                delivery_conflicts.append(
                    f"{key} seq {raw_seq} id {deliv_id}: existing extras {db_ext} != raw {raw_ext}"
                )
                break

    if delivery_conflicts:
        raise RuntimeError(
            f"{len(delivery_conflicts)} delivery conflict(s): {delivery_conflicts[:5]}"
        )

    # 4. Verify EVERY wicket 7-tuple matches DB 1-to-1 and resolve fielder IDs
    cur.execute(
        """
        SELECT wicket_id, match_id, innings_number, over_number, ball_number,
               batter_out, bowler, kind_of_wicket
        FROM wickets
        ORDER BY wicket_id
        """
    )
    db_wickets = {}
    dup_db_wickets = []
    for row in cur.fetchall():
        wkt_id, wkt_key = row[0], tuple(row[1:])
        if wkt_key in db_wickets:
            dup_db_wickets.append(wkt_key)
        db_wickets[wkt_key] = wkt_id
    if dup_db_wickets:
        raise RuntimeError(f"Duplicate DB wicket 7-tuple(s): {dup_db_wickets[:5]}")

    missing_wkts = sorted(set(raw_wickets) - set(db_wickets))
    extra_wkts = sorted(set(db_wickets) - set(raw_wickets))
    if missing_wkts or extra_wkts:
        raise RuntimeError(
            f"Wicket mismatch: missing_in_db={len(missing_wkts)} {missing_wkts[:3]}, "
            f"extra_in_db={len(extra_wkts)} {extra_wkts[:3]}"
        )

    cur.execute("SELECT player_id FROM players")
    known_players = {row[0] for row in cur.fetchall()}
    cur.execute("SELECT match_id, player_id FROM match_squads")
    squad_pairs = set(cur.fetchall())

    expected_fielders = {}
    missing_players = []
    non_sub_outside_squad = []
    for wkt_key, f_list in raw_fielders.items():
        wkt_id = db_wickets[wkt_key]
        match_id = wkt_key[0]
        for fielder_seq, fielder_id, fielder_name, is_sub in f_list:
            if fielder_id not in known_players:
                missing_players.append((match_id, wkt_id, fielder_id, fielder_name, is_sub))
            if not is_sub and (match_id, fielder_id) not in squad_pairs:
                non_sub_outside_squad.append((match_id, wkt_id, fielder_id, fielder_name))
            expected_fielders[(wkt_id, fielder_seq)] = (fielder_id, fielder_name, is_sub)

    if missing_players:
        raise RuntimeError(
            f"{len(missing_players)} fielder(s) missing from players table: {missing_players[:5]}"
        )
    if non_sub_outside_squad:
        raise RuntimeError(
            f"{len(non_sub_outside_squad)} non-substitute fielder(s) absent from match_squads: "
            f"{non_sub_outside_squad[:5]}"
        )

    # 5. Reconcile existing match_innings rows (detect conflicts + extra/stale rows!)
    cur.execute(
        """
        SELECT match_id, innings_number, batting_team, is_super_over,
               target_runs, target_overs_raw, target_legal_balls,
               completed_legal_balls, wickets_fallen, is_all_out,
               has_miscounted_overs, miscounted_over_numbers,
               pp_type, pp_from_raw_token, pp_to_raw_token,
               pp_from_over_num, pp_from_ball_seq, pp_to_over_num, pp_to_ball_seq,
               pp_to_resolution, phase_eligibility
        FROM match_innings
        """
    )
    existing_innings = {row[:2]: row for row in cur.fetchall()}
    expected_innings_rows = {k: _match_innings_tuple(v) for k, v in innings_meta.items()}

    extra_innings = sorted(set(existing_innings) - set(expected_innings_rows))
    if extra_innings:
        raise RuntimeError(
            f"{len(extra_innings)} unexpected extra/stale match_innings row(s): {extra_innings[:5]}"
        )

    innings_inserts = []
    innings_unchanged = 0
    innings_conflicts = []
    for key, exp_row in sorted(expected_innings_rows.items()):
        if key not in existing_innings:
            innings_inserts.append(exp_row)
        elif existing_innings[key] == exp_row:
            innings_unchanged += 1
        else:
            innings_conflicts.append((key, existing_innings[key], exp_row))
    if innings_conflicts:
        raise RuntimeError(
            f"{len(innings_conflicts)} conflicting match_innings row(s): e.g. {innings_conflicts[0][0]}"
        )

    # 6. Reconcile existing wicket_fielders rows (detect conflicts + extra/stale rows!)
    cur.execute(
        "SELECT wicket_id, fielder_seq, fielder_id, fielder_name, is_substitute FROM wicket_fielders"
    )
    existing_fielders = {(r[0], r[1]): (r[2], r[3], r[4]) for r in cur.fetchall()}

    extra_fielders = sorted(set(existing_fielders) - set(expected_fielders))
    if extra_fielders:
        raise RuntimeError(
            f"{len(extra_fielders)} unexpected extra/stale wicket_fielders row(s): {extra_fielders[:5]}"
        )

    fielder_inserts = []
    fielder_unchanged = 0
    fielder_conflicts = []
    for key, exp_val in sorted(expected_fielders.items()):
        if key not in existing_fielders:
            fielder_inserts.append((key[0], key[1], *exp_val))
        elif existing_fielders[key] == exp_val:
            fielder_unchanged += 1
        else:
            fielder_conflicts.append((key, existing_fielders[key], exp_val))
    if fielder_conflicts:
        raise RuntimeError(
            f"{len(fielder_conflicts)} conflicting wicket_fielders row(s): e.g. {fielder_conflicts[0]}"
        )

    # 7. Apply bulk set-based writes via staging tables (only changed/new rows!)
    if match_updates:
        cur.execute(
            """
            CREATE TEMP TABLE _p3_matches (
                match_id integer PRIMARY KEY,
                scheduled_overs smallint NOT NULL,
                outcome_type text NOT NULL,
                result_method text,
                eliminator_team text
            ) ON COMMIT DROP
            """
        )
        execute_values(
            cur,
            "INSERT INTO _p3_matches VALUES %s",
            match_updates,
            page_size=1000,
        )
        cur.execute(
            """
            UPDATE matches AS m
            SET scheduled_overs = s.scheduled_overs,
                outcome_type = s.outcome_type,
                result_method = s.result_method,
                eliminator_team = s.eliminator_team
            FROM _p3_matches AS s
            WHERE m.match_id = s.match_id
            """
        )

    if delivery_updates:
        cur.execute(
            """
            CREATE TEMP TABLE _p3_deliveries (
                delivery_id bigint PRIMARY KEY,
                noballs smallint NOT NULL,
                byes smallint NOT NULL,
                legbyes smallint NOT NULL,
                penalty smallint NOT NULL
            ) ON COMMIT DROP
            """
        )
        execute_values(
            cur,
            "INSERT INTO _p3_deliveries VALUES %s",
            delivery_updates,
            page_size=10000,
        )
        cur.execute(
            """
            UPDATE deliveries AS d
            SET noballs = s.noballs,
                byes = s.byes,
                legbyes = s.legbyes,
                penalty = s.penalty
            FROM _p3_deliveries AS s
            WHERE d.delivery_id = s.delivery_id
            """
        )

    if innings_inserts:
        execute_values(
            cur,
            """
            INSERT INTO match_innings (
                match_id, innings_number, batting_team, is_super_over,
                target_runs, target_overs_raw, target_legal_balls,
                completed_legal_balls, wickets_fallen, is_all_out,
                has_miscounted_overs, miscounted_over_numbers,
                pp_type, pp_from_raw_token, pp_to_raw_token,
                pp_from_over_num, pp_from_ball_seq, pp_to_over_num, pp_to_ball_seq,
                pp_to_resolution, phase_eligibility
            ) VALUES %s
            """,
            innings_inserts,
            page_size=1000,
        )

    if fielder_inserts:
        execute_values(
            cur,
            """
            INSERT INTO wicket_fielders (
                wicket_id, fielder_seq, fielder_id, fielder_name, is_substitute
            ) VALUES %s
            """,
            fielder_inserts,
            page_size=2000,
        )

    # 8. In-transaction reconciliation vs extras_breakdown & delivery arithmetic
    cur.execute(
        """
        SELECT COUNT(*) FROM deliveries
        WHERE noballs IS NULL OR byes IS NULL OR legbyes IS NULL OR penalty IS NULL
           OR extras_runs <> wides + noballs + byes + legbyes + penalty
           OR total_runs <> batter_runs + extras_runs
        """
    )
    bad_deliv = cur.fetchone()[0]
    if bad_deliv:
        raise RuntimeError(f"Post-backfill delivery extras check failed on {bad_deliv} row(s)")

    cur.execute(
        """
        WITH new_ext AS (
            SELECT match_id, innings_number, 'wides'::text AS extra_type, SUM(wides)::bigint AS runs
            FROM deliveries WHERE wides > 0 GROUP BY match_id, innings_number
            UNION ALL
            SELECT match_id, innings_number, 'noballs', SUM(noballs)::bigint
            FROM deliveries WHERE noballs > 0 GROUP BY match_id, innings_number
            UNION ALL
            SELECT match_id, innings_number, 'byes', SUM(byes)::bigint
            FROM deliveries WHERE byes > 0 GROUP BY match_id, innings_number
            UNION ALL
            SELECT match_id, innings_number, 'legbyes', SUM(legbyes)::bigint
            FROM deliveries WHERE legbyes > 0 GROUP BY match_id, innings_number
            UNION ALL
            SELECT match_id, innings_number, 'penalty', SUM(penalty)::bigint
            FROM deliveries WHERE penalty > 0 GROUP BY match_id, innings_number
        ),
        old_ext AS (
            SELECT match_id, innings_number, extra_type, SUM(extra_runs)::bigint AS runs
            FROM extras_breakdown
            GROUP BY match_id, innings_number, extra_type
        )
        SELECT COUNT(*)
        FROM new_ext n
        FULL OUTER JOIN old_ext o
          ON n.match_id = o.match_id
         AND n.innings_number = o.innings_number
         AND n.extra_type = o.extra_type
        WHERE COALESCE(n.runs, 0) <> COALESCE(o.runs, 0)
        """
    )
    ext_mismatches = cur.fetchone()[0]
    if ext_mismatches:
        raise RuntimeError(
            f"Per-innings extras mismatch between deliveries and extras_breakdown: {ext_mismatches}"
        )

    cur.execute("SELECT DISTINCT player_id FROM match_squads")
    all_squad_ids = {r[0] for r in cur.fetchall()}
    sub_only_ids = sorted(parsed["stats"]["sub_ids"] - all_squad_ids)

    elapsed = round(time.perf_counter() - t0, 2)
    return {
        "target": target,
        "elapsed_seconds": elapsed,
        "matches": {"updated": len(match_updates), "unchanged": match_unchanged, "conflicting": 0},
        "deliveries": {"updated": len(delivery_updates), "unchanged": delivery_unchanged, "conflicting": 0},
        "match_innings": {"inserted": len(innings_inserts), "unchanged": innings_unchanged, "conflicting": 0},
        "wicket_fielders": {"inserted": len(fielder_inserts), "unchanged": fielder_unchanged, "conflicting": 0},
        "wickets_verified": len(db_wickets),
        "super_over_flag_mismatches": 0,
        "unattributed_run_outs": parsed["stats"]["unattributed_run_outs"],
        "substitute_events": parsed["stats"]["substitute_events"],
        "distinct_substitute_ids": parsed["stats"]["distinct_substitute_ids"],
        "substitute_only_ids": sub_only_ids,
        "pp_resolutions": parsed["stats"]["pp_resolutions"],
        "phase_counts": parsed["stats"]["phase_counts"],
    }


def main():
    args = parse_args("Backfill Phase 3 columns and normalized tables from raw JSON")
    conn = connect()
    try:
        with conn.cursor() as cur:
            target = verify_target_identity(cur)
            print("TARGET:", target)
            result = backfill_phase3(cur)
        if args.apply:
            conn.commit()
            print("COMMITTED", result)
        else:
            conn.rollback()
            print("DRY RUN (rolled back)", result)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
