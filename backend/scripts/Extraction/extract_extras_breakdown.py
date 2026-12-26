# extract_extras_breakdown.py
# CricketIQ AI - Beginner script to read ALL IPL match JSON files
# inside a folder, pull out every extra (wide, no-ball, bye, leg-bye,
# penalty) recorded on any delivery, and save one row PER EXTRA TYPE
# into a single CSV file.

import json  # built-in module used to read and parse JSON files
import os    # built-in module used to work with file paths and folders
import csv   # built-in module used to write data out in CSV format
import sys   # used to import the shared reading rules

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cricsheet import iter_deliveries  # noqa: E402

# This is the folder where all our match JSON files live.
# We build this path based on WHERE THIS SCRIPT FILE ITSELF is located,
# instead of relying on the folder the terminal happens to be in when
# you run the script. This way, the script works correctly no matter
# which directory you run "python extract_extras_breakdown.py" from.
#
# Your folder layout is:
#   CricketIQ-AI/                         <- project_root (this is where "data/" lives)
#     backend/
#       scripts/
#         Extraction/
#           extract_extras_breakdown.py   <- script_dir (this file)
#
# So we go up 3 levels from this script's folder: out of "Extraction",
# out of "scripts", out of "backend" - to land on "CricketIQ-AI".
script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(os.path.dirname(os.path.dirname(script_dir)))
input_folder = os.path.join(project_root, "data", "raw")

# This is the folder + filename where we want to save our results.
output_folder = os.path.join(project_root, "data", "processed")
output_file = os.path.join(output_folder, "extras_breakdown.csv")

# If the "processed" folder doesn't exist yet, create it now.
# Without this, trying to open a file inside a missing folder would crash.
if not os.path.exists(output_folder):
    os.makedirs(output_folder)

# These are the column headers we want in our CSV file, in order.
csv_headers = [
    "Match ID",
    "Innings Number",
    "Over",
    "Ball Number",
    "Extra Type",
    "Extra Runs",
]

# These are the ONLY extra types we care about, in the exact spelling
# used inside the JSON's "extras" dictionary. We loop through this
# fixed list on every delivery instead of guessing at whatever keys
# might be present, so our output stays consistent and predictable.
extra_type_names = ["wides", "noballs", "byes", "legbyes", "penalty"]

# Get a list of every file in the input folder, then keep only the
# ones that end in ".json" (in case other file types are in there too).
all_files = os.listdir(input_folder)
json_files = [f for f in all_files if f.endswith(".json")]

# This list will hold one row (as a dictionary) per extra that we
# successfully process. We will write all of these to the CSV at the end.
all_extra_rows = []

# This variable keeps count of how many extras we successfully export.
success_count = 0

# Loop through every JSON filename we found, one match file at a time.
for filename in json_files:

    # Build the full path to this specific file.
    file_path = os.path.join(input_folder, filename)

    # Try to open and load the file as JSON. If the file is broken or
    # not valid JSON at all, skip the whole file safely.
    try:
        with open(file_path, "r") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        print("Skipping", filename, "- could not read/parse this file.")
        continue

    # Match ID comes from the filename, not from inside the JSON.
    match_id = os.path.splitext(filename)[0]

    for innings_number, over_number, sequence, ball_number, innings, delivery in iter_deliveries(data):
        extras_dict = delivery.get("extras", {})
        # One row per extra type: a no-ball can also carry byes.
        for extra_type in extra_type_names:
            if extra_type in extras_dict:
                all_extra_rows.append({
                    "Match ID": match_id,
                    "Innings Number": innings_number,
                    "Over": over_number,
                    "Ball Number": ball_number,
                    "Extra Type": extra_type,
                    "Extra Runs": extras_dict[extra_type],
                })
                success_count = success_count + 1

# Now we write all the collected extra rows into our output CSV file.
# newline="" is recommended when writing CSVs to avoid extra blank lines.
with open(output_file, "w", newline="") as f:

    # DictWriter lets us write dictionaries directly as CSV rows, matching
    # each dictionary's keys to the column headers we defined earlier.
    writer = csv.DictWriter(f, fieldnames=csv_headers)

    # This writes the header row (the column names) as the first line.
    writer.writeheader()

    # This writes one CSV row for every extra we collected.
    writer.writerows(all_extra_rows)

# Finally, print a summary of how many records were exported.
print()
print("Total records extracted:", success_count)
print("Saved to:", output_file)
