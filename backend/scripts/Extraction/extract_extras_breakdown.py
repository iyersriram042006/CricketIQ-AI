# extract_extras_breakdown.py
# CricketIQ AI - Read IPL match JSON files, validate every delivery's extras
# components, emit one row per recorded extra type, fail loudly on malformed
# raw records, and write extras_breakdown.csv atomically.

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cricsheet import (  # noqa: E402
    EXTRAS_KEYS,
    iter_deliveries,
    load_match_json,
    validate_delivery_extras,
    write_csv_atomic,
)

CSV_HEADERS = [
    "Match ID",
    "Innings Number",
    "Over",
    "Ball Number",
    "Extra Type",
    "Extra Runs",
]


def extract_extras_breakdown(input_folder, output_file):
    json_files = sorted(f for f in os.listdir(input_folder) if f.endswith(".json"))
    all_extra_rows = []

    for filename in json_files:
        file_path = os.path.join(input_folder, filename)
        match_id = os.path.splitext(filename)[0]
        data = load_match_json(file_path)

        for innings_number, over_number, sequence, ball_num, _innings, delivery in iter_deliveries(data):
            validated = dict(
                zip(EXTRAS_KEYS, validate_delivery_extras(match_id, innings_number, sequence, delivery))
            )
            extras_dict = delivery.get("extras", {})
            for extra_type in EXTRAS_KEYS:
                if extra_type in extras_dict:
                    all_extra_rows.append({
                        "Match ID": match_id,
                        "Innings Number": innings_number,
                        "Over": over_number,
                        "Ball Number": ball_num,
                        "Extra Type": extra_type,
                        "Extra Runs": validated[extra_type],
                    })

    write_csv_atomic(output_file, CSV_HEADERS, all_extra_rows, prefix=".extras_breakdown_")
    return {"files": len(json_files), "rows": len(all_extra_rows)}


if __name__ == "__main__":
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(script_dir)))
    default_input_folder = os.path.join(project_root, "data", "raw")
    default_output_file = os.path.join(project_root, "data", "processed", "extras_breakdown.csv")
    result = extract_extras_breakdown(default_input_folder, default_output_file)
    print()
    print("Total records extracted:", result["rows"])
    print("Saved to:", default_output_file)
