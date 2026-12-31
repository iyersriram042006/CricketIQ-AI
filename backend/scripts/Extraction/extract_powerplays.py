# extract_powerplays.py
# CricketIQ AI - Read IPL match JSON files using lossless numeric token parsing,
# resolve authoritative integer (over_num, ball_seq) powerplay bounds (avoiding
# float 5.10 -> 5.1 truncation errors), fail loudly on malformed entries, and
# write powerplays.csv atomically.

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cricsheet import (  # noqa: E402
    classify_match_outcome,
    extract_innings_metadata,
    load_match_json,
    write_csv_atomic,
)

CSV_HEADERS = [
    "Match ID",
    "Innings Number",
    "From Over",
    "To Over",
    "Powerplay Type",
    "From Over Num",
    "From Ball Seq",
    "To Over Num",
    "To Ball Seq",
    "To Resolution",
]


def extract_powerplays(input_folder, output_file):
    json_files = sorted(f for f in os.listdir(input_folder) if f.endswith(".json"))
    all_powerplay_rows = []

    for filename in json_files:
        file_path = os.path.join(input_folder, filename)
        match_id = os.path.splitext(filename)[0]
        data = load_match_json(file_path)
        outcome = classify_match_outcome(match_id, data["info"])

        for innings_number, innings in enumerate(data["innings"], start=1):
            meta = extract_innings_metadata(
                match_id,
                innings_number,
                innings,
                outcome["scheduled_overs"],
                outcome["outcome_type"],
            )
            if meta["pp_type"] is None:
                continue
            all_powerplay_rows.append({
                "Match ID": match_id,
                "Innings Number": innings_number,
                "From Over": meta["pp_from_raw_token"],
                "To Over": meta["pp_to_raw_token"],
                "Powerplay Type": meta["pp_type"],
                "From Over Num": meta["pp_from_over_num"],
                "From Ball Seq": meta["pp_from_ball_seq"],
                "To Over Num": meta["pp_to_over_num"],
                "To Ball Seq": meta["pp_to_ball_seq"],
                "To Resolution": meta["pp_to_resolution"],
            })

    write_csv_atomic(output_file, CSV_HEADERS, all_powerplay_rows, prefix=".powerplays_")
    return {"files": len(json_files), "rows": len(all_powerplay_rows)}


if __name__ == "__main__":
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(script_dir)))
    default_input_folder = os.path.join(project_root, "data", "raw")
    default_output_file = os.path.join(project_root, "data", "processed", "powerplays.csv")
    result = extract_powerplays(default_input_folder, default_output_file)
    print()
    print("Total powerplays extracted:", result["rows"])
    print("Saved to:", default_output_file)
