"""Reading and validation rules for Cricsheet JSON, shared by extractors and backfills.

A delivery's identity is its position: (match, innings, sequence within the innings).
The ball number is only a label, because wides and no-balls repeat it.

Use load_match_json() so decimal JSON tokens (for example powerplay "to": 5.1 or
target "overs": 9.2) are preserved losslessly as strings instead of binary floats.
"""
import csv
import json
import os
import re
import tempfile

EXTRAS_KEYS = ("wides", "noballs", "byes", "legbyes", "penalty")
NOT_A_DISMISSAL = frozenset({"retired hurt", "retired not out"})
_WHOLE_OVERS_RE = re.compile(r"^\d+$")
_CRICKET_OVERS_RE = re.compile(r"^(\d+)\.([0-5])$")
_DECIMAL_TOKEN_RE = re.compile(r"^(\d+)\.(\d+)$")


def _is_strict_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def load_match_json(path):
    """Load a Cricsheet JSON file preserving decimal numeric literals as exact strings."""
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle, parse_float=str)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected top-level JSON object")
    if not isinstance(data.get("info"), dict):
        raise ValueError(f"{path}: missing or invalid 'info' object")
    if not isinstance(data.get("innings"), list):
        raise ValueError(f"{path}: missing or invalid 'innings' list")
    return data


def resolve_registry_id(match_id, player_name, registry_people):
    """Resolve a player/fielder name to a validated match-scoped registry ID."""
    if not isinstance(player_name, str) or not player_name.strip():
        raise ValueError(f"Match {match_id}: invalid blank player name {player_name!r}")
    if player_name not in registry_people:
        raise ValueError(f"Match {match_id}: missing registry ID for player {player_name!r}")
    player_id = registry_people[player_name]
    if (
        not isinstance(player_id, str)
        or not player_id
        or player_id != player_id.strip()
        or any(ch.isspace() for ch in player_id)
    ):
        raise ValueError(
            f"Match {match_id}: invalid registry ID {player_id!r} for player {player_name!r}"
        )
    return player_id


def write_csv_atomic(output_file, fieldnames, rows, prefix=".cricketiq_"):
    """Write CSV rows atomically so a failure never overwrites an existing artifact."""
    output_dir = os.path.dirname(os.path.abspath(output_file))
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    fd, tmp_path = tempfile.mkstemp(prefix=prefix, suffix=".csv", dir=output_dir)
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(tmp_path, output_file)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def ball_number(delivery, legal_balls_before):
    """Ball label within the over.

    actual_delivery is required from data version 1.2.0. For older files it is derived
    the way Cricsheet defines it: one more than the legal balls already bowled.
    """
    label = delivery.get("actual_delivery")
    if label is None:
        return legal_balls_before + 1
    return int(str(label).split(".")[1])


def is_legal_delivery(delivery):
    """Return True iff the delivery is neither a wide nor a no-ball."""
    extras = delivery.get("extras", {})
    return "wides" not in extras and "noballs" not in extras


def iter_deliveries(data):
    """Yield (innings_number, over_number, sequence, ball_number, innings, delivery)."""
    for innings_number, innings in enumerate(data.get("innings", []), start=1):
        sequence = 0
        for over in innings.get("overs", []):
            legal = 0
            for delivery in over["deliveries"]:
                sequence += 1
                yield (
                    innings_number,
                    over["over"],
                    sequence,
                    ball_number(delivery, legal),
                    innings,
                    delivery,
                )
                if is_legal_delivery(delivery):
                    legal += 1


def validate_delivery_extras(match_id, innings_number, sequence, delivery):
    """Validate and return (wides, noballs, byes, legbyes, penalty) for a delivery."""
    runs = delivery.get("runs")
    if not isinstance(runs, dict):
        raise ValueError(f"Match {match_id} inn {innings_number} seq {sequence}: missing runs object")
    batter_runs = runs.get("batter")
    extras_runs = runs.get("extras")
    total_runs = runs.get("total")
    for key, val in (("batter", batter_runs), ("extras", extras_runs), ("total", total_runs)):
        if not _is_strict_int(val) or val < 0:
            raise ValueError(
                f"Match {match_id} inn {innings_number} seq {sequence}: invalid runs.{key}={val!r}"
            )

    extras = delivery.get("extras", {})
    if not isinstance(extras, dict):
        raise ValueError(f"Match {match_id} inn {innings_number} seq {sequence}: invalid extras object")
    unknown = sorted(set(extras) - set(EXTRAS_KEYS))
    if unknown:
        raise ValueError(
            f"Match {match_id} inn {innings_number} seq {sequence}: unsupported extras key(s) {unknown}"
        )

    values = {}
    for key in EXTRAS_KEYS:
        raw_val = extras.get(key, 0)
        if not _is_strict_int(raw_val) or raw_val < 0:
            raise ValueError(
                f"Match {match_id} inn {innings_number} seq {sequence}: invalid extras.{key}={raw_val!r}"
            )
        values[key] = raw_val

    extras_sum = sum(values.values())
    if extras_sum != extras_runs:
        raise ValueError(
            f"Match {match_id} inn {innings_number} seq {sequence}: "
            f"extras sum {extras_sum} != runs.extras {extras_runs}"
        )
    if batter_runs + extras_runs != total_runs:
        raise ValueError(
            f"Match {match_id} inn {innings_number} seq {sequence}: "
            f"batter ({batter_runs}) + extras ({extras_runs}) != total ({total_runs})"
        )
    return (
        values["wides"],
        values["noballs"],
        values["byes"],
        values["legbyes"],
        values["penalty"],
    )


def parse_target_overs(match_id, innings_number, raw_value):
    """Convert a lossless target.overs token into (raw_token, legal_balls)."""
    if isinstance(raw_value, bool) or isinstance(raw_value, float) or raw_value is None:
        raise ValueError(
            f"Match {match_id} inn {innings_number}: target.overs must be int or lossless string, got {raw_value!r}"
        )
    token = str(raw_value).strip()
    if _WHOLE_OVERS_RE.fullmatch(token):
        overs = int(token)
        if overs <= 0:
            raise ValueError(f"Match {match_id} inn {innings_number}: non-positive target.overs {token!r}")
        return token, overs * 6
    match = _CRICKET_OVERS_RE.fullmatch(token)
    if match:
        overs = int(match.group(1))
        balls = int(match.group(2))
        legal_balls = overs * 6 + balls
        if legal_balls <= 0:
            raise ValueError(f"Match {match_id} inn {innings_number}: non-positive target.overs {token!r}")
        return token, legal_balls
    raise ValueError(f"Match {match_id} inn {innings_number}: invalid cricket target.overs token {token!r}")


def _to_raw_token(match_id, innings_number, field_name, raw_value):
    if isinstance(raw_value, bool) or isinstance(raw_value, float) or raw_value is None:
        raise ValueError(
            f"Match {match_id} inn {innings_number}: powerplay.{field_name} must be str/int via "
            f"lossless parsing, got {type(raw_value).__name__} ({raw_value!r})"
        )
    token = str(raw_value).strip()
    if not _DECIMAL_TOKEN_RE.fullmatch(token):
        raise ValueError(
            f"Match {match_id} inn {innings_number}: malformed powerplay.{field_name} token {token!r}"
        )
    return token


def resolve_powerplay_bounds(
    match_id,
    innings_number,
    powerplay,
    overs_by_num,
    overs_order,
    delivery_seq_by_pos,
    scheduled_overs,
    target_overs_raw,
):
    """Resolve powerplay raw tokens to authoritative integer (over_num, ball_seq) bounds.

    Disambiguates JSON-collapsed trailing-zero tokens (for example 5.10 emitted as 5.1)
    using multiple structural signals rather than over length alone, and validates that
    both boundary delivery positions exist in the innings in chronological order.
    """
    if not isinstance(powerplay, dict):
        raise ValueError(f"Match {match_id} inn {innings_number}: invalid powerplay object")
    pp_type = powerplay.get("type")
    if pp_type != "mandatory":
        raise ValueError(f"Match {match_id} inn {innings_number}: unsupported powerplay type {pp_type!r}")

    from_token = _to_raw_token(match_id, innings_number, "from", powerplay.get("from"))
    to_token = _to_raw_token(match_id, innings_number, "to", powerplay.get("to"))

    from_match = _DECIMAL_TOKEN_RE.fullmatch(from_token)
    from_over_num = int(from_match.group(1))
    from_ball_seq = int(from_match.group(2))
    if from_over_num not in overs_by_num:
        raise ValueError(f"Match {match_id} inn {innings_number}: powerplay from over {from_over_num} missing")
    if from_ball_seq < 1 or from_ball_seq > len(overs_by_num[from_over_num]):
        raise ValueError(
            f"Match {match_id} inn {innings_number}: powerplay from position {from_token} out of range "
            f"(over {from_over_num} has {len(overs_by_num[from_over_num])} deliveries)"
        )

    to_match = _DECIMAL_TOKEN_RE.fullmatch(to_token)
    to_over_num = int(to_match.group(1))
    to_frac = to_match.group(2)
    if to_over_num not in overs_by_num:
        raise ValueError(f"Match {match_id} inn {innings_number}: powerplay to over {to_over_num} missing")
    over_deliveries = overs_by_num[to_over_num]
    over_len = len(over_deliveries)
    over_legal = sum(1 for d in over_deliveries if is_legal_delivery(d))
    to_pos_idx = overs_order.index(to_over_num)
    has_next_over = to_pos_idx + 1 < len(overs_order)

    if to_frac == "1":
        expected_mandatory_end = (
            pp_type == "mandatory"
            and scheduled_overs == 20
            and to_over_num == 5
            and (target_overs_raw is None or target_overs_raw == "20")
        )
        if over_len == 10 and over_legal == 6 and has_next_over and expected_mandatory_end:
            to_ball_seq = 10
            resolution = "expanded_trailing_zero"
        elif over_len >= 10:
            raise ValueError(
                f"Match {match_id} inn {innings_number}: ambiguous powerplay to token {to_token!r} "
                f"(over {to_over_num}: len={over_len}, legal={over_legal}, has_next={has_next_over}, "
                f"scheduled={scheduled_overs}, target={target_overs_raw!r})"
            )
        else:
            if over_len < 1:
                raise ValueError(f"Match {match_id} inn {innings_number}: empty over {to_over_num}")
            to_ball_seq = 1
            resolution = "exact_token"
    elif to_frac == "2" and over_len >= 20:
        raise ValueError(
            f"Match {match_id} inn {innings_number}: ambiguous powerplay to token {to_token!r} "
            f"(over {to_over_num} has {over_len} deliveries)"
        )
    else:
        to_ball_seq = int(to_frac)
        if to_ball_seq < 1 or to_ball_seq > over_len:
            raise ValueError(
                f"Match {match_id} inn {innings_number}: powerplay to position {to_token} out of range "
                f"(over {to_over_num} has {over_len} deliveries)"
            )
        resolution = "exact_token"

    start_seq = delivery_seq_by_pos.get((from_over_num, from_ball_seq))
    end_seq = delivery_seq_by_pos.get((to_over_num, to_ball_seq))
    if start_seq is None or end_seq is None or start_seq > end_seq:
        raise ValueError(
            f"Match {match_id} inn {innings_number}: invalid powerplay delivery span "
            f"({from_over_num}, {from_ball_seq})..({to_over_num}, {to_ball_seq})"
        )

    return {
        "pp_type": pp_type,
        "pp_from_raw_token": from_token,
        "pp_to_raw_token": to_token,
        "pp_from_over_num": from_over_num,
        "pp_from_ball_seq": from_ball_seq,
        "pp_to_over_num": to_over_num,
        "pp_to_ball_seq": to_ball_seq,
        "pp_to_resolution": resolution,
    }


def classify_match_outcome(match_id, info):
    """Validate match-level outcome & overs; return dict with match metadata columns."""
    teams = info.get("teams")
    if (
        not isinstance(teams, list)
        or len(teams) != 2
        or not all(isinstance(t, str) and t.strip() for t in teams)
        or teams[0] == teams[1]
    ):
        raise ValueError(f"Match {match_id}: invalid info.teams={teams!r}")

    scheduled_overs = info.get("overs")
    if not _is_strict_int(scheduled_overs) or scheduled_overs <= 0:
        raise ValueError(f"Match {match_id}: missing or invalid info.overs={scheduled_overs!r}")

    outcome = info.get("outcome")
    if not isinstance(outcome, dict) or not outcome:
        raise ValueError(f"Match {match_id}: missing or invalid info.outcome={outcome!r}")

    method = outcome.get("method")
    if method is not None and method != "D/L":
        raise ValueError(f"Match {match_id}: unsupported outcome.method={method!r}")

    has_winner = "winner" in outcome
    has_eliminator = "eliminator" in outcome
    result_str = outcome.get("result")

    if has_winner and not has_eliminator and result_str is None:
        winner = outcome["winner"]
        if winner not in teams:
            raise ValueError(f"Match {match_id}: outcome.winner {winner!r} not in teams {teams!r}")
        outcome_type = "winner"
        match_winner = winner
        eliminator_team = None
    elif has_eliminator and not has_winner and result_str in (None, "tie"):
        eliminator = outcome["eliminator"]
        if eliminator not in teams:
            raise ValueError(f"Match {match_id}: outcome.eliminator {eliminator!r} not in teams {teams!r}")
        outcome_type = "tie_eliminator"
        match_winner = eliminator
        eliminator_team = eliminator
    elif result_str == "no result" and not has_winner and not has_eliminator:
        outcome_type = "no_result"
        match_winner = "No Result"
        eliminator_team = None
    else:
        raise ValueError(f"Match {match_id}: unsupported outcome shape {outcome!r}")

    dates = info.get("dates")
    if not isinstance(dates, list) or not dates or not isinstance(dates[0], str):
        raise ValueError(f"Match {match_id}: missing or invalid info.dates={dates!r}")

    return {
        "match_date": dates[0],
        "team_1": teams[0],
        "team_2": teams[1],
        "match_winner": match_winner,
        "scheduled_overs": scheduled_overs,
        "outcome_type": outcome_type,
        "result_method": method,
        "eliminator_team": eliminator_team,
    }


def extract_innings_metadata(match_id, innings_number, innings, scheduled_overs, outcome_type):
    """Build validated match_innings row dict from lossless parsed raw JSON."""
    if not isinstance(innings, dict):
        raise ValueError(f"Match {match_id} inn {innings_number}: invalid innings object")
    batting_team = innings.get("team")
    if not isinstance(batting_team, str) or not batting_team.strip():
        raise ValueError(f"Match {match_id} inn {innings_number}: invalid innings.team={batting_team!r}")

    if "super_over" in innings and not isinstance(innings["super_over"], bool):
        raise ValueError(
            f"Match {match_id} inn {innings_number}: non-boolean super_over={innings['super_over']!r}"
        )
    is_super_over = bool(innings.get("super_over", False))

    overs = innings.get("overs")
    if not isinstance(overs, list) or not overs:
        raise ValueError(f"Match {match_id} inn {innings_number}: missing or empty overs list")

    overs_by_num = {}
    overs_order = []
    delivery_seq_by_pos = {}
    completed_legal_balls = 0
    wickets_fallen = 0
    seq = 0
    for over in overs:
        ov_num = over.get("over")
        if not _is_strict_int(ov_num) or ov_num < 0:
            raise ValueError(f"Match {match_id} inn {innings_number}: invalid over number {ov_num!r}")
        if ov_num in overs_by_num:
            raise ValueError(f"Match {match_id} inn {innings_number}: duplicate over number {ov_num}")
        deliveries = over.get("deliveries")
        if not isinstance(deliveries, list) or not deliveries:
            raise ValueError(f"Match {match_id} inn {innings_number} ov {ov_num}: empty deliveries")
        overs_by_num[ov_num] = deliveries
        overs_order.append(ov_num)
        for ball_idx, delivery in enumerate(deliveries, start=1):
            seq += 1
            delivery_seq_by_pos[(ov_num, ball_idx)] = seq
            if is_legal_delivery(delivery):
                completed_legal_balls += 1
            for wicket in delivery.get("wickets", []):
                if wicket["kind"] not in NOT_A_DISMISSAL:
                    wickets_fallen += 1

    if wickets_fallen > 10:
        raise ValueError(f"Match {match_id} inn {innings_number}: wickets_fallen={wickets_fallen} > 10")
    is_all_out = wickets_fallen == 10

    miscounted_raw = innings.get("miscounted_overs", {})
    if not isinstance(miscounted_raw, dict):
        raise ValueError(f"Match {match_id} inn {innings_number}: invalid miscounted_overs")
    miscounted_over_numbers = []
    for k in miscounted_raw:
        if not _WHOLE_OVERS_RE.fullmatch(str(k)):
            raise ValueError(f"Match {match_id} inn {innings_number}: invalid miscounted over key {k!r}")
        ov_k = int(k)
        if ov_k not in overs_by_num:
            raise ValueError(f"Match {match_id} inn {innings_number}: miscounted over {ov_k} missing")
        miscounted_over_numbers.append(ov_k)
    miscounted_over_numbers.sort()
    has_miscounted_overs = bool(miscounted_over_numbers)

    target = innings.get("target")
    if target is None:
        target_runs = None
        target_overs_raw = None
        target_legal_balls = None
    else:
        if not isinstance(target, dict) or "runs" not in target or "overs" not in target:
            raise ValueError(f"Match {match_id} inn {innings_number}: incomplete target object {target!r}")
        target_runs = target["runs"]
        if not _is_strict_int(target_runs) or target_runs < 0:
            raise ValueError(f"Match {match_id} inn {innings_number}: invalid target.runs={target_runs!r}")
        target_overs_raw, target_legal_balls = parse_target_overs(
            match_id, innings_number, target["overs"]
        )

    powerplays = innings.get("powerplays", [])
    if not isinstance(powerplays, list):
        raise ValueError(f"Match {match_id} inn {innings_number}: invalid powerplays list")
    if len(powerplays) > 1:
        raise ValueError(
            f"Match {match_id} inn {innings_number}: multiple powerplay entries ({len(powerplays)}) not yet supported"
        )
    if powerplays:
        pp = resolve_powerplay_bounds(
            match_id,
            innings_number,
            powerplays[0],
            overs_by_num,
            overs_order,
            delivery_seq_by_pos,
            scheduled_overs,
            target_overs_raw,
        )
    else:
        pp = {
            "pp_type": None,
            "pp_from_raw_token": None,
            "pp_to_raw_token": None,
            "pp_from_over_num": None,
            "pp_from_ball_seq": None,
            "pp_to_over_num": None,
            "pp_to_ball_seq": None,
            "pp_to_resolution": None,
        }

    # Structural innings classification (no hardcoded dataset counts).
    if is_super_over:
        phase_eligibility = None
    else:
        last_over_num = overs_order[-1]
        last_over_deliveries = overs_by_num[last_over_num]
        last_over_legal = sum(1 for d in last_over_deliveries if is_legal_delivery(d))
        last_over_complete = (last_over_legal == 6) or (last_over_num in miscounted_over_numbers)
        completed_full_scheduled = (last_over_num == scheduled_overs - 1) and last_over_complete
        is_reduced_target = (
            target_legal_balls is not None and target_legal_balls < scheduled_overs * 6
        )
        pp_to_over_num = pp["pp_to_over_num"]
        pp_to_ball_seq = pp["pp_to_ball_seq"]
        innings_ended_at_pp_end = (
            pp_to_over_num is not None
            and pp_to_over_num == last_over_num
            and pp_to_ball_seq == len(last_over_deliveries)
        )
        is_short_pp = pp_to_over_num is not None and pp_to_over_num < 5
        is_pp_ended_mid_over_5 = (
            pp_to_over_num == 5 and pp_to_ball_seq < 6 and not innings_ended_at_pp_end
        )

        if outcome_type == "no_result" and not (completed_full_scheduled or is_all_out):
            phase_eligibility = "abandoned_no_result"
        elif (
            scheduled_overs != 20
            or is_reduced_target
            or is_pp_ended_mid_over_5
            or (innings_number == 1 and not completed_full_scheduled and not is_all_out)
            or (
                is_short_pp
                and not (
                    innings_number == 2
                    and (outcome_type == "winner" or is_all_out)
                    and not is_reduced_target
                    and innings_ended_at_pp_end
                )
            )
        ):
            phase_eligibility = "shortened"
        else:
            phase_eligibility = "full_20"

    return {
        "match_id": match_id,
        "innings_number": innings_number,
        "batting_team": batting_team,
        "is_super_over": is_super_over,
        "target_runs": target_runs,
        "target_overs_raw": target_overs_raw,
        "target_legal_balls": target_legal_balls,
        "completed_legal_balls": completed_legal_balls,
        "wickets_fallen": wickets_fallen,
        "is_all_out": is_all_out,
        "has_miscounted_overs": has_miscounted_overs,
        "miscounted_over_numbers": miscounted_over_numbers,
        **pp,
        "phase_eligibility": phase_eligibility,
    }
