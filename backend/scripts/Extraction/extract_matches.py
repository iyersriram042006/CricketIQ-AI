# extract_matches.py
# CricketIQ AI - Read IPL match JSON files using lossless numeric token parsing,
# emit matches.csv (with outcome & scheduled_overs columns) AND match_innings.csv,
# failing loudly on malformed/unsupported records and writing atomically.

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cricsheet import (  # noqa: E402
    classify_match_outcome,
    extract_innings_metadata,
    load_match_json,
    write_csv_atomic,
)

MATCH_HEADERS = [
    "Match ID",
    "Team 1",
    "Team 2",
    "Venue",
    "City",
    "Season",
    "Toss Winner",
    "Toss Decision",
    "Match Winner",
    "Match Date",
    "Scheduled Overs",
    "Outcome Type",
    "Result Method",
    "Eliminator Team",
]

INNINGS_HEADERS = [
    "Match ID",
    "Innings Number",
    "Batting Team",
    "Is Super Over",
    "Target Runs",
    "Target Overs Raw",
    "Target Legal Balls",
    "Completed Legal Balls",
    "Wickets Fallen",
    "Is All Out",
    "Has Miscounted Overs",
    "Miscounted Over Numbers",
    "PP Type",
    "PP From Raw Token",
    "PP To Raw Token",
    "PP From Over Num",
    "PP From Ball Seq",
    "PP To Over Num",
    "PP To Ball Seq",
    "PP To Resolution",
    "Phase Eligibility",
]


def _blank_if_none(val):
    return "" if val is None else val


def extract_matches(input_folder, output_file, innings_output_file=None):
    if innings_output_file is None:
        innings_output_file = os.path.join(
            os.path.dirname(os.path.abspath(output_file)),
            "match_innings.csv",
        )

    json_files = sorted(f for f in os.listdir(input_folder) if f.endswith(".json"))
    all_match_rows = []
    all_innings_rows = []

    for filename in json_files:
        file_path = os.path.join(input_folder, filename)
        match_id = os.path.splitext(filename)[0]
        data = load_match_json(file_path)
        info = data["info"]
        outcome = classify_match_outcome(match_id, info)

        toss = info.get("toss", {})
        if not isinstance(toss, dict):
            raise ValueError(f"Match {match_id}: invalid info.toss={toss!r}")

        all_match_rows.append({
            "Match ID": match_id,
            "Team 1": outcome["team_1"],
            "Team 2": outcome["team_2"],
            "Venue": info.get("venue", ""),
            "City": info.get("city", ""),
            "Season": info.get("season", ""),
            "Toss Winner": toss.get("winner", ""),
            "Toss Decision": toss.get("decision", ""),
            "Match Winner": outcome["match_winner"],
            "Match Date": outcome["match_date"],
            "Scheduled Overs": outcome["scheduled_overs"],
            "Outcome Type": outcome["outcome_type"],
            "Result Method": _blank_if_none(outcome["result_method"]),
            "Eliminator Team": _blank_if_none(outcome["eliminator_team"]),
        })

        for innings_number, innings in enumerate(data["innings"], start=1):
            meta = extract_innings_metadata(
                match_id,
                innings_number,
                innings,
                outcome["scheduled_overs"],
                outcome["outcome_type"],
            )
            all_innings_rows.append({
                "Match ID": match_id,
                "Innings Number": meta["innings_number"],
                "Batting Team": meta["batting_team"],
                "Is Super Over": meta["is_super_over"],
                "Target Runs": _blank_if_none(meta["target_runs"]),
                "Target Overs Raw": _blank_if_none(meta["target_overs_raw"]),
                "Target Legal Balls": _blank_if_none(meta["target_legal_balls"]),
                "Completed Legal Balls": meta["completed_legal_balls"],
                "Wickets Fallen": meta["wickets_fallen"],
                "Is All Out": meta["is_all_out"],
                "Has Miscounted Overs": meta["has_miscounted_overs"],
                "Miscounted Over Numbers": ",".join(str(x) for x in meta["miscounted_over_numbers"]),
                "PP Type": _blank_if_none(meta["pp_type"]),
                "PP From Raw Token": _blank_if_none(meta["pp_from_raw_token"]),
                "PP To Raw Token": _blank_if_none(meta["pp_to_raw_token"]),
                "PP From Over Num": _blank_if_none(meta["pp_from_over_num"]),
                "PP From Ball Seq": _blank_if_none(meta["pp_from_ball_seq"]),
                "PP To Over Num": _blank_if_none(meta["pp_to_over_num"]),
                "PP To Ball Seq": _blank_if_none(meta["pp_to_ball_seq"]),
                "PP To Resolution": _blank_if_none(meta["pp_to_resolution"]),
                "Phase Eligibility": _blank_if_none(meta["phase_eligibility"]),
            })

    write_csv_atomic(output_file, MATCH_HEADERS, all_match_rows, prefix=".matches_")
    write_csv_atomic(innings_output_file, INNINGS_HEADERS, all_innings_rows, prefix=".match_innings_")
    return {"files": len(json_files), "matches": len(all_match_rows), "innings": len(all_innings_rows)}


if __name__ == "__main__":
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(script_dir)))
    default_input_folder = os.path.join(project_root, "data", "raw")
    default_output_file = os.path.join(project_root, "data", "processed", "matches.csv")
    result = extract_matches(default_input_folder, default_output_file)
    print()
    print("Total matches successfully exported:", result["matches"])
    print("Total match innings exported:", result["innings"])
    print("Saved to:", default_output_file)
