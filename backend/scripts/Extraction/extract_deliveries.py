# extract_deliveries.py
# CricketIQ AI - Read IPL match JSON files, validate and emit one row per
# delivery including all five explicit extras components, and save atomically.

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cricsheet import (  # noqa: E402
    iter_deliveries,
    load_match_json,
    validate_delivery_extras,
    write_csv_atomic,
)

CSV_HEADERS = [
    "Match ID",
    "Innings Number",
    "Batting Team",
    "Over",
    "Ball Number",
    "Batter",
    "Non Striker",
    "Bowler",
    "Batter Runs",
    "Extras Runs",
    "Total Runs",
    "Wides",
    "Noballs",
    "Byes",
    "Legbyes",
    "Penalty",
    "Non Boundary",
    "Delivery Sequence",
]


def extract_deliveries(input_folder, output_file):
    json_files = sorted(f for f in os.listdir(input_folder) if f.endswith(".json"))
    all_delivery_rows = []

    for filename in json_files:
        file_path = os.path.join(input_folder, filename)
        match_id = os.path.splitext(filename)[0]
        data = load_match_json(file_path)

        # Fail loudly on malformed JSON or missing/invalid delivery fields so a
        # bad ball can never shift delivery_seq or emit incomplete extras.
        for innings_number, over_number, sequence, ball_num, innings, delivery in iter_deliveries(data):
            wides, noballs, byes, legbyes, penalty = validate_delivery_extras(
                match_id, innings_number, sequence, delivery
            )
            non_boundary = delivery["runs"].get("non_boundary", False)
            if not isinstance(non_boundary, bool):
                raise ValueError(
                    f"Match {match_id} inn {innings_number} seq {sequence}: "
                    f"non-boolean non_boundary={non_boundary!r}"
                )
            all_delivery_rows.append({
                "Match ID": match_id,
                "Innings Number": innings_number,
                "Batting Team": innings["team"],
                "Over": over_number,
                "Ball Number": ball_num,
                "Batter": delivery["batter"],
                "Non Striker": delivery["non_striker"],
                "Bowler": delivery["bowler"],
                "Batter Runs": delivery["runs"]["batter"],
                "Extras Runs": delivery["runs"]["extras"],
                "Total Runs": delivery["runs"]["total"],
                "Wides": wides,
                "Noballs": noballs,
                "Byes": byes,
                "Legbyes": legbyes,
                "Penalty": penalty,
                "Non Boundary": non_boundary,
                "Delivery Sequence": sequence,
            })

    write_csv_atomic(output_file, CSV_HEADERS, all_delivery_rows, prefix=".deliveries_")
    return {"files": len(json_files), "rows": len(all_delivery_rows)}


if __name__ == "__main__":
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(script_dir)))
    default_input_folder = os.path.join(project_root, "data", "raw")
    default_output_file = os.path.join(project_root, "data", "processed", "deliveries.csv")
    result = extract_deliveries(default_input_folder, default_output_file)
    print()
    print("Total deliveries successfully exported:", result["rows"])
    print("Saved to:", default_output_file)
