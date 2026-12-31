"""Read-only check of a repaired Phase 3 database and its API against data/raw.

Shares NO code with the extractors, cricsheet.py, backfill scripts, or stats_pipeline.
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
NOT_OUT_KINDS = {"retired hurt", "retired not out"}
BAT_FIELDS = "runs balls fours sixes out dots ones twos threes innings_number bat_pos basis shortened".split()
FAILURES = []


def report(label, total, bad):
    print(f"{label}: checked {total}, mismatches {bad}")
    if bad:
        FAILURES.append(label)


def load_raw_lossless(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh, parse_float=str)


def ref_target_balls(raw_val):
    s = str(raw_val)
    if "." in s:
        ov, b = s.split(".")
        return int(ov) * 6 + int(b)
    return int(s) * 6


def ref_ratio(num, den):
    return None if not den else num / den


def ref_close(a, b):
    return (a is None and b is None) or (
        a is not None and b is not None and abs(float(a) - float(b)) <= 0.0051
    )


raw = {int(Path(f).stem): load_raw_lossless(f) for f in glob.glob(str(ROOT / "data/raw/*.json"))}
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


def _to_unique_map(label, rows, key_fn, val_fn):
    """Index DB rows by key and report duplicate rows explicitly instead of collapsing them."""
    mapping = {}
    dups = 0
    for row in rows:
        key = key_fn(row)
        if key in mapping:
            dups += 1
        mapping[key] = val_fn(row)
    report(f"{label} unique keys", len(rows), dups)
    return mapping


print("raw files:", len(raw))

# ---- 1. matches & outcome metadata
rows = q("SELECT match_id, match_date::text, match_winner, scheduled_overs, outcome_type, result_method, eliminator_team FROM matches")
report("match ids", len(raw), len(set(raw) ^ {r[0] for r in rows}))
report("match duplicate ids", len(rows), len(rows) - len({r[0] for r in rows}))
report("match dates", len(rows), sum(d != raw[m]["info"]["dates"][0] for m, d, *_ in rows))
outcome = lambda m: raw[m]["info"]["outcome"]
report("match winners", len(rows), sum(
    w != (outcome(m).get("winner") or outcome(m).get("eliminator") or "No Result") for m, _, w, *_ in rows))
bad_m_meta = 0
for m, _d, _w, sched, otype, rmethod, elim in rows:
    o = outcome(m)
    exp_otype = "winner" if "winner" in o else ("tie_eliminator" if "eliminator" in o else "no_result")
    bad_m_meta += (sched, otype, rmethod, elim) != (raw[m]["info"]["overs"], exp_otype, o.get("method"), o.get("eliminator"))
report("match outcome metadata", len(rows), bad_m_meta)

# ---- 2. deliveries + all 5 extras columns, position by position
expected_d = {}
for m, data in raw.items():
    for n, inn in enumerate(data["innings"], 1):
        position = 0
        for over in inn["overs"]:
            for b in over["deliveries"]:
                position += 1
                ex = b.get("extras", {})
                expected_d[(m, n, position)] = (
                    over["over"], int(str(b["actual_delivery"]).split(".")[1]), inn["team"],
                    b["batter"], b["non_striker"], b["bowler"], b["runs"]["batter"],
                    b["runs"]["extras"], b["runs"]["total"],
                    ex.get("wides", 0), ex.get("noballs", 0), ex.get("byes", 0),
                    ex.get("legbyes", 0), ex.get("penalty", 0),
                    b["runs"].get("non_boundary", False),
                )
stored_d = _to_unique_map(
    "deliveries",
    q("""SELECT match_id, innings_number, delivery_seq, over_number, ball_number,
                  batting_team, batter, non_striker, bowler, batter_runs, extras_runs, total_runs,
                  wides, noballs, byes, legbyes, penalty, non_boundary FROM deliveries"""),
    lambda r: r[:3],
    lambda r: r[3:],
)
report("unmatched raw deliveries", len(expected_d), len(set(expected_d) - set(stored_d)))
report("unmatched db deliveries", len(stored_d), len(set(stored_d) - set(expected_d)))
report("delivery fields + 5 extras by position", len(expected_d),
       sum(expected_d[k] != stored_d.get(k) for k in expected_d))

# ---- 3. match_innings metadata & independent shortened-innings check
inn_shortened = {}  # (match_id, inn_num) -> bool
bad_mi = 0
mi_db = _to_unique_map(
    "match_innings",
    q("""SELECT match_id, innings_number, is_super_over, target_legal_balls,
                  completed_legal_balls, wickets_fallen, is_all_out, has_miscounted_overs,
                  pp_from_raw_token, pp_to_raw_token, pp_to_over_num, pp_to_ball_seq,
                  pp_to_resolution, phase_eligibility
                  FROM match_innings"""),
    lambda r: (r[0], r[1]),
    lambda r: r[2:],
)
total_mi = 0
for m, data in raw.items():
    o = outcome(m)
    otype = "winner" if "winner" in o else ("tie_eliminator" if "eliminator" in o else "no_result")
    sched = data["info"]["overs"]
    for n, inn in enumerate(data["innings"], 1):
        total_mi += 1
        is_so = bool(inn.get("super_over", False))
        tgt = inn.get("target")
        tgt_balls = ref_target_balls(tgt["overs"]) if tgt else None
        mc = inn.get("miscounted_overs", {})
        leg = 0
        wkts = 0
        ov_map = {}
        for ov in inn["overs"]:
            ov_map[ov["over"]] = ov["deliveries"]
            for b in ov["deliveries"]:
                ex = b.get("extras", {})
                if "wides" not in ex and "noballs" not in ex:
                    leg += 1
                for w in b.get("wickets", []):
                    if w["kind"] not in NOT_OUT_KINDS:
                        wkts += 1
        all_out = wkts == 10
        last_ov = inn["overs"][-1]
        last_ov_n = last_ov["over"]
        last_leg = sum(1 for b in last_ov["deliveries"] if not ({"wides", "noballs"} & set(b.get("extras", {}))))
        last_done = last_leg == 6 or str(last_ov_n) in mc
        full_sched = last_ov_n == sched - 1 and last_done
        pps = inn.get("powerplays", [])
        pp = pps[0] if pps else None
        pp_to_tok = str(pp["to"]) if pp else None
        pp_to_ov = int(pp_to_tok.split(".")[0]) if pp_to_tok else None
        pp_res = "exact_token" if pp else None
        pp_to_ball = int(pp_to_tok.split(".")[1]) if pp_to_tok else None
        if pp and pp_to_tok.endswith(".1") and len(ov_map[pp_to_ov]) == 10 and (pp_to_ov + 1) in ov_map and sched == 20 and pp_to_ov == 5 and (tgt is None or str(tgt["overs"]) == "20"):
            pp_to_ball = 10
            pp_res = "expanded_trailing_zero"
        ended_at_pp = pp is not None and pp_to_ov == last_ov_n and pp_to_ball == len(last_ov["deliveries"])
        is_red_tgt = tgt_balls is not None and tgt_balls < sched * 6
        if is_so:
            phase = None
        elif otype == "no_result" and not (full_sched or all_out):
            phase = "abandoned_no_result"
        elif (sched != 20 or is_red_tgt
              or (pp_to_ov == 5 and pp_to_ball < 6 and not ended_at_pp)
              or (n == 1 and not full_sched and not all_out)
              or (pp_to_ov is not None and pp_to_ov < 5 and not (n == 2 and (otype == "winner" or all_out) and not is_red_tgt and ended_at_pp))):
            phase = "shortened"
        else:
            phase = "full_20"
        inn_shortened[(m, n)] = (phase != "full_20") if not is_so else False
        got = mi_db.get((m, n))
        exp = (is_so, tgt_balls, leg, wkts, all_out, bool(mc),
               str(pp["from"]) if pp else None, pp_to_tok, pp_to_ov, pp_to_ball, pp_res, phase)
        if got != exp:
            bad_mi += 1
report("match_innings metadata & classification", total_mi, bad_mi)

# ---- 4. wickets & normalized wicket_fielders
w_raw_keys = {}
f_raw = {}
for m, data in raw.items():
    reg = data["info"]["registry"]["people"]
    for n, inn in enumerate(data["innings"], 1):
        for ov in inn["overs"]:
            for b in ov["deliveries"]:
                ball_num = int(str(b["actual_delivery"]).split(".")[1])
                for w in b.get("wickets", []):
                    key = (m, n, ov["over"], ball_num, w["player_out"], b["bowler"], w["kind"])
                    w_raw_keys[key] = w
                    for fseq, fl in enumerate(w.get("fielders", []), 1):
                        f_raw[(key, fseq)] = (reg[fl["name"]], fl["name"], bool(fl.get("substitute", False)))

w_db_rows = q("SELECT wicket_id, match_id, innings_number, over_number, ball_number, batter_out, bowler, kind_of_wicket FROM wickets")
w_db_by_id = _to_unique_map("wickets id", w_db_rows, lambda r: r[0], lambda r: tuple(r[1:]))
report("wicket 7-tuple duplicate count", len(w_db_rows), len(w_db_rows) - len(set(w_db_by_id.values())))
report("wicket 7-tuple match", len(w_raw_keys), len(set(w_raw_keys) ^ set(w_db_by_id.values())))
f_db = _to_unique_map(
    "wicket_fielders",
    q("SELECT wicket_id, fielder_seq, fielder_id, fielder_name, is_substitute FROM wicket_fielders"),
    lambda r: (w_db_by_id[r[0]], r[1]),
    lambda r: (r[2], r[3], r[4]),
)
report("wicket_fielders exact match", len(f_raw), len(set(f_raw) ^ set(f_db)) + sum(f_raw[k] != f_db.get(k) for k in set(f_raw) & set(f_db)))

# ---- 5. independent batting match & career (incl. batting_position, basis, shortened, HS not out)
pms = {}
apps = defaultdict(set)
bowl_match = {}
field_career = defaultdict(lambda: [0] * 9)  # cp, cs, ccnb, sp, ss, r_sp, r_ss, r_ap, r_as
reg_totals = Counter()

for m, data in raw.items():
    info = data["info"]
    reg = info["registry"]["people"]
    for names in info["players"].values():
        for nm in names:
            apps[reg[nm]].add(m)

    for n, inn in enumerate(data["innings"], 1):
        if inn.get("super_over", False):
            continue
        mc_overs = {int(k) for k in inn.get("miscounted_overs", {})}
        first_seen = {}
        seq = 0
        for ov in inn["overs"]:
            ov_num = ov["over"]
            ov_by_bowler = defaultdict(lambda: [0, 0])  # legal, bowler_runs
            for b in ov["deliveries"]:
                seq += 1
                ex = b.get("extras", {})
                wides = ex.get("wides", 0)
                noballs = ex.get("noballs", 0)
                br = b["runs"]["batter"]
                tr = b["runs"]["total"]
                nb_flag = bool(b["runs"].get("non_boundary", False))
                is_legal = wides == 0 and noballs == 0
                is_wide = wides > 0
                bowler_runs = br + wides + noballs
                reg_totals["batter_runs"] += br
                reg_totals["extras"] += b["runs"]["extras"]
                reg_totals["bowler_conceded"] += bowler_runs
                if is_legal:
                    reg_totals["legal_balls"] += 1
                    if br == 0:
                        reg_totals["bowler_dots"] += 1
                    if tr == 0:
                        reg_totals["strict_dots"] += 1

                for role_rank, nm in ((0, b["batter"]), (1, b["non_striker"])):
                    cand = (seq, role_rank)
                    if nm not in first_seen or cand < first_seen[nm]:
                        first_seen[nm] = cand
                    pid = reg[nm]
                    pms.setdefault((m, pid), {
                        "runs": 0, "balls": 0, "fours": 0, "sixes": 0, "out": False,
                        "dots": 0, "ones": 0, "twos": 0, "threes": 0,
                        "innings_number": n, "shortened": inn_shortened[(m, n)],
                    })

                r = pms[(m, reg[b["batter"]])]
                r["runs"] += br
                r["balls"] += (not is_wide)
                r["fours"] += (br == 4 and not nb_flag)
                r["sixes"] += (br == 6 and not nb_flag)
                r["dots"] += (not is_wide and br == 0)
                r["ones"] += (br == 1)
                r["twos"] += (br == 2)
                r["threes"] += (br == 3)

                bpid = reg[b["bowler"]]
                bm = bowl_match.setdefault((m, bpid), {
                    "inn": n, "opp": inn["team"], "shortened": inn_shortened[(m, n)],
                    "legal": 0, "total": 0, "runs": 0, "wkts": 0, "maidens": 0,
                    "dots": 0, "sdots": 0, "fours": 0, "sixes": 0,
                    "wb": 0, "wr": 0, "nbb": 0, "nbr": 0,
                })
                bm["total"] += 1
                bm["runs"] += bowler_runs
                if is_legal:
                    bm["legal"] += 1
                    ov_by_bowler[bpid][0] += 1
                    if br == 0:
                        bm["dots"] += 1
                    if tr == 0:
                        bm["sdots"] += 1
                ov_by_bowler[bpid][1] += bowler_runs
                if br == 4 and not nb_flag:
                    bm["fours"] += 1
                if br == 6 and not nb_flag:
                    bm["sixes"] += 1
                if wides > 0:
                    bm["wb"] += 1
                    bm["wr"] += wides
                if noballs > 0:
                    bm["nbb"] += 1
                    bm["nbr"] += noballs

                for wk in b.get("wickets", []):
                    kind = wk["kind"]
                    out_nm = wk["player_out"]
                    out_pid = reg[out_nm]
                    if out_nm not in first_seen:
                        first_seen[out_nm] = (seq, 2)
                    op = pms.setdefault((m, out_pid), {
                        "runs": 0, "balls": 0, "fours": 0, "sixes": 0, "out": False,
                        "dots": 0, "ones": 0, "twos": 0, "threes": 0,
                        "innings_number": n, "shortened": inn_shortened[(m, n)],
                    })
                    if kind not in NOT_OUT_KINDS:
                        op["out"] = True
                    if kind in CREDITED:
                        bm["wkts"] += 1
                        reg_totals["bowler_wickets"] += 1
                    if kind == "caught and bowled":
                        field_career[bpid][2] += 1
                    flds = wk.get("fielders", [])
                    if kind == "caught":
                        field_career[reg[flds[0]["name"]]][1 if flds[0].get("substitute") else 0] += 1
                    elif kind == "stumped":
                        field_career[reg[flds[0]["name"]]][4 if flds[0].get("substitute") else 3] += 1
                    elif kind == "run out":
                        for fl in flds:
                            fc = field_career[reg[fl["name"]]]
                            is_sub = bool(fl.get("substitute"))
                            if len(flds) == 1:
                                fc[6 if is_sub else 5] += 1
                            elif len(flds) >= 2:
                                fc[8 if is_sub else 7] += 1

            for bpid, (ov_leg, ov_runs) in ov_by_bowler.items():
                if ov_leg == 6 and ov_runs == 0 and ov_num not in mc_overs:
                    bowl_match[(m, bpid)]["maidens"] += 1

        # Assign batting_position & basis for this innings
        seq_counts = Counter(v[0] for v in first_seen.values())
        ordered = sorted(first_seen.items(), key=lambda kv: (kv[1][0], kv[1][1], kv[0]))
        for pos, (nm, (fs, fr)) in enumerate(ordered, 1):
            if fs > 1 and seq_counts[fs] > 1:
                basis = "ambiguous_simultaneous"
            elif fs == 1 and fr == 0:
                basis = "opening_striker"
            elif fs == 1 and fr == 1:
                basis = "opening_non_striker"
            elif fr == 0:
                basis = "first_seen_batter"
            elif fr == 1:
                basis = "first_seen_non_striker"
            else:
                basis = "dismissed_only"
            pms[(m, reg[nm])]["bat_pos"] = pos
            pms[(m, reg[nm])]["basis"] = basis

# Compare player_match_stats
got_pms = _to_unique_map(
    "player_match_stats",
    q(
        'SELECT match_id, player_id, runs, balls_faced, fours, sixes, "out", '
        "dot_balls, singles, doubles, triples, innings_number, batting_position, "
        "batting_position_basis, is_shortened_innings FROM player_match_stats"
    ),
    lambda r: (r[0], r[1]),
    lambda r: dict(zip(BAT_FIELDS, r[2:])),
)
pms_bad = len(set(pms) ^ set(got_pms))
for key in set(pms) & set(got_pms):
    e, g = pms[key], got_pms[key]
    if any(e[f] != g[f] for f in BAT_FIELDS):
        pms_bad += 1
report("player_match_stats (incl. batting pos & shortened)", len(pms), pms_bad)

# Compare player_career_stats (incl. highest_score_not_out)
career = {
    p: {"matches": len(a), "innings": 0, "outs": 0, "runs": 0, "balls": 0,
        "ducks": 0, "hs": None, "hs_no": None}
    for p, a in apps.items()
}
for (m, p), r in pms.items():
    c = career[p]
    c["innings"] += 1
    c["outs"] += int(r["out"])
    c["runs"] += r["runs"]
    c["balls"] += r["balls"]
    c["ducks"] += int(r["out"] and r["runs"] == 0)
    if c["hs"] is None or r["runs"] > c["hs"]:
        c["hs"] = r["runs"]
        c["hs_no"] = not r["out"]
    elif r["runs"] == c["hs"] and not r["out"]:
        c["hs_no"] = True

got_pcs = _to_unique_map(
    "player_career_stats",
    q(
        "SELECT player_id, matches, innings, runs, balls_faced, ducks, highest_score, "
        "highest_score_not_out, average, strike_rate FROM player_career_stats"
    ),
    lambda r: r[0],
    lambda r: r[1:],
)
pcs_bad = len(set(career) ^ set(got_pcs))
for p in set(career) & set(got_pcs):
    c, g = career[p], got_pcs[p]
    if (
        (c["matches"], c["innings"], c["runs"], c["balls"], c["ducks"], c["hs"], c["hs_no"]) != g[:7]
        or not ref_close(g[7], ref_ratio(c["runs"], c["outs"]))
        or not ref_close(g[8], ref_ratio(100 * c["runs"], c["balls"]))
    ):
        pcs_bad += 1
report("player_career_stats (incl. highest_score_not_out)", len(career), pcs_bad)

# ---- 6. independent bowling match & career checks
got_pbms = _to_unique_map(
    "player_bowling_match_stats",
    q(
        "SELECT match_id, player_id, innings_number, opponent, is_shortened_innings, "
        "legal_balls, total_deliveries, runs_conceded, wickets, maidens, dot_balls, "
        "strict_dot_balls, fours_conceded, sixes_conceded, wides_balls, wides_runs, "
        "noballs_balls, noballs_runs, economy, strike_rate, average "
        "FROM player_bowling_match_stats"
    ),
    lambda r: (r[0], r[1]),
    lambda r: r[2:],
)
pbms_bad = len(set(bowl_match) ^ set(got_pbms))
for key in set(bowl_match) & set(got_pbms):
    e, g = bowl_match[key], got_pbms[key]
    exp_counts = (
        e["inn"], e["opp"], e["shortened"], e["legal"], e["total"], e["runs"],
        e["wkts"], e["maidens"], e["dots"], e["sdots"], e["fours"], e["sixes"],
        e["wb"], e["wr"], e["nbb"], e["nbr"],
    )
    if (
        exp_counts != g[:16]
        or not ref_close(g[16], ref_ratio(6 * e["runs"], e["legal"]))
        or not ref_close(g[17], ref_ratio(e["legal"], e["wkts"]))
        or not ref_close(g[18], ref_ratio(e["runs"], e["wkts"]))
    ):
        pbms_bad += 1
report("player_bowling_match_stats", len(bowl_match), pbms_bad)

bowl_career = defaultdict(lambda: {
    "m": 0, "leg": 0, "tot": 0, "runs": 0, "wkts": 0, "maidens": 0, "dots": 0, "sdots": 0,
    "fours": 0, "sixes": 0, "wb": 0, "wr": 0, "nbb": 0, "nbr": 0, "w4": 0, "w5": 0, "best": None,
})
for (m, p), e in bowl_match.items():
    bc = bowl_career[p]
    bc["m"] += 1
    for k in ("leg", "tot", "runs", "wkts", "maidens", "dots", "sdots", "fours", "sixes", "wb", "wr", "nbb", "nbr"):
        bc[k] += e["total" if k == "tot" else ("legal" if k == "leg" else k)]
    if e["wkts"] == 4:
        bc["w4"] += 1
    elif e["wkts"] >= 5:
        bc["w5"] += 1
    mdate = raw[m]["info"]["dates"][0]
    rank = (e["wkts"], -e["runs"], -e["legal"], mdate, m)
    if bc["best"] is None or rank > bc["best"][0]:
        bc["best"] = (rank, (e["wkts"], e["runs"], e["legal"], m))

got_pbcs = _to_unique_map(
    "player_bowling_career_stats",
    q(
        "SELECT player_id, matches_bowled, legal_balls, total_deliveries, runs_conceded, "
        "wickets, maidens, dot_balls, strict_dot_balls, fours_conceded, sixes_conceded, "
        "wides_balls, wides_runs, noballs_balls, noballs_runs, four_wicket_hauls, five_wicket_hauls, "
        "best_wickets, best_runs_conceded, best_legal_balls, best_match_id, "
        "economy, average, strike_rate, boundary_ball_pct_conceded "
        "FROM player_bowling_career_stats"
    ),
    lambda r: r[0],
    lambda r: r[1:],
)
pbcs_bad = len(set(bowl_career) ^ set(got_pbcs))
for p in set(bowl_career) & set(got_pbcs):
    e, g = bowl_career[p], got_pbcs[p]
    exp_counts = (
        e["m"], e["leg"], e["tot"], e["runs"], e["wkts"], e["maidens"], e["dots"], e["sdots"],
        e["fours"], e["sixes"], e["wb"], e["wr"], e["nbb"], e["nbr"], e["w4"], e["w5"], *e["best"][1],
    )
    if (
        exp_counts != g[:20]
        or not ref_close(g[20], ref_ratio(6 * e["runs"], e["leg"]))
        or not ref_close(g[21], ref_ratio(e["runs"], e["wkts"]))
        or not ref_close(g[22], ref_ratio(e["leg"], e["wkts"]))
        or not ref_close(g[23], ref_ratio(100 * (e["fours"] + e["sixes"]), e["leg"] + e["nbb"]))
    ):
        pbcs_bad += 1
report("player_bowling_career_stats", len(bowl_career), pbcs_bad)

# ---- 7. independent fielding career checks
got_pfcs = _to_unique_map(
    "player_fielding_career_stats",
    q(
        "SELECT player_id, catches_primary, catches_substitute, catches_cnb, catches_total, "
        "stumpings_primary, stumpings_substitute, stumpings_total, "
        "run_outs_solo_primary, run_outs_solo_substitute, "
        "run_outs_assisted_primary, run_outs_assisted_substitute, "
        "run_outs_total_primary, run_outs_total_substitute, run_outs_total, involvements_total "
        "FROM player_fielding_career_stats"
    ),
    lambda r: r[0],
    lambda r: r[1:],
)
pfcs_bad = len(set(field_career) ^ set(got_pfcs))
for p in set(field_career) & set(got_pfcs):
    cp, cs, ccnb, sp, ss, r_sp, r_ss, r_ap, r_as = field_career[p]
    ct = cp + ccnb + cs
    st = sp + ss
    rp = r_sp + r_ap
    rs = r_ss + r_as
    rt = rp + rs
    exp = (cp, cs, ccnb, ct, sp, ss, st, r_sp, r_ss, r_ap, r_as, rp, rs, rt, ct + st + rt)
    if exp != got_pfcs[p]:
        pfcs_bad += 1
report("player_fielding_career_stats", len(field_career), pfcs_bad)

# Verify materialized player_stats view matches batters with >= 1 regular innings (no missing/extra/dups)
ps_rows = q("SELECT player_id, runs, balls_faced, fours, sixes FROM player_stats")
ps_db = _to_unique_map("player_stats", ps_rows, lambda r: r[0], lambda r: r[1:])
ps_exp = {
    p: (
        sum(v["runs"] for (m, pid), v in pms.items() if pid == p),
        sum(v["balls"] for (m, pid), v in pms.items() if pid == p),
        sum(v["fours"] for (m, pid), v in pms.items() if pid == p),
        sum(v["sixes"] for (m, pid), v in pms.items() if pid == p),
    )
    for p in {pid for (_m, pid) in pms}
}
ps_bad = len(set(ps_exp) ^ set(ps_db)) + sum(ps_exp[k] != ps_db.get(k) for k in set(ps_exp) & set(ps_db))
report("player_stats materialized view", len(ps_exp), ps_bad)

# ---- 8. printed benchmark totals & key player benchmarks
print("regular totals:", dict(reg_totals),
      "4w:", sum(v["w4"] for v in bowl_career.values()),
      "5w+:", sum(v["w5"] for v in bowl_career.values()))
print("YS Chahal DB:", q(
    "SELECT matches_bowled, legal_balls, runs_conceded, wickets, maidens, best_wickets, "
    "best_runs_conceded, average::float, economy::float, strike_rate::float "
    "FROM player_bowling_career_stats WHERE player_id = '57ee1fde'"
)[0])
print("V Kohli DB:", q(
    "SELECT runs, balls_faced, fours, sixes, highest_score, highest_score_not_out "
    "FROM player_career_stats WHERE player_id = 'ba607b88'"
)[0])

# ---- 9. existing API regression checks (preserved contracts)
engine.dispose()
client = TestClient(app)


def get(url, **params):
    response = client.get(url, params=params)
    assert response.status_code == 200, (url, response.status_code)
    return response.json()


bad_api = 0
for p, c in career.items():
    a = get(f"/players/{p}/career")
    bad_api += not (
        a["matches"] == c["matches"] and a["innings"] == c["innings"]
        and a["runs"] == c["runs"] and a["balls_faced"] == c["balls"]
        and a["ducks"] == c["ducks"] and a["highest_score"] == c["hs"]
        and ref_close(a["average"], ref_ratio(c["runs"], c["outs"]))
        and ref_close(a["strike_rate"], ref_ratio(100 * c["runs"], c["balls"]))
    )
report("API /players/{id}/career", len(career), bad_api)

names = dict(q("SELECT player_id, player_name FROM players"))
with Session(create_engine(URL.replace("postgresql://", "postgresql+psycopg2://"))) as db:
    table = _bowler_table(db, limit=100000)
want = Counter((names[p], bc["wkts"], bc["m"]) for p, bc in bowl_career.items() if bc["wkts"] > 0)
have = Counter((r["bowler"], r["wickets"], r["matches"]) for r in table)
report("API _bowler_table wickets and matches", sum(want.values()), sum(((want - have) + (have - want)).values()))

# Random vs-bowler API spot check
pairs = defaultdict(lambda: [0, 0, 0])
for m, data in raw.items():
    reg = data["info"]["registry"]["people"]
    for inn in data["innings"]:
        if inn.get("super_over", False):
            continue
        for o in inn["overs"]:
            for b in o["deliveries"]:
                e = pairs[(reg[b["batter"]], reg[b["bowler"]])]
                e[0] += "wides" not in b.get("extras", {})
                e[1] += b["runs"]["batter"]
                for w in b.get("wickets", []):
                    if w["kind"] in CREDITED:
                        pairs[(reg[w["player_out"]], reg[b["bowler"]])][2] += 1
sample = random.Random(1).sample(sorted(pairs), 200)
wrong_vs = sum(
    [get(f"/players/{bat}/vs-bowler", bowler=bw)[k] for k in ("balls", "runs", "dismissals")] != pairs[(bat, bw)]
    for bat, bw in sample
)
report("API vs-bowler 200-pair sample", len(sample), wrong_vs)

print("\nRESULT:", "PASS" if not FAILURES else f"FAIL {sorted(set(FAILURES))}")
sys.exit(bool(FAILURES))
