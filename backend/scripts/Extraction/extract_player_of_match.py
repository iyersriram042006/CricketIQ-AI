# extract_player_of_match.py
# CricketIQ AI - Read IPL match JSON files, pull out Player of the Match
# award(s) from every match, validate registry IDs and (match_id, player_id)
# uniqueness (preserving joint awards), and atomically save to CSV.

import csv
import json
import os
import tempfile

CSV_HEADERS = ["Match ID", "Player ID", "Player Name"]


def _resolve_registry_id(match_id, player_name, registry_people):
    if not isinstance(player_name, str) or not player_name.strip():
        raise ValueError(f"Match {match_id}: invalid blank player name {player_name!r}")

    if player_name not in registry_people:
        raise ValueError(
            f"Match {match_id}: missing registry ID for player {player_name!r}"
        )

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


def _write_csv_atomic(output_file, fieldnames, rows):
    output_dir = os.path.dirname(os.path.abspath(output_file))
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    fd, tmp_path = tempfile.mkstemp(prefix=".player_of_match_", suffix=".csv", dir=output_dir)
    try:
        with os.fdopen(fd, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(tmp_path, output_file)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def extract_player_of_match(input_folder, output_file):
    json_files = sorted(f for f in os.listdir(input_folder) if f.endswith(".json"))

    seen_by_id = {}
    all_potm_rows = []
    deduped_count = 0

    for filename in json_files:
        file_path = os.path.join(input_folder, filename)
        match_id = os.path.splitext(filename)[0]

        with open(file_path, "r") as f:
            data = json.load(f)

        info = data.get("info")
        if not isinstance(info, dict):
            raise ValueError(f"Match {match_id}: missing or invalid 'info' object")

        if "player_of_match" not in info:
            continue

        potm_list = info["player_of_match"]
        if not isinstance(potm_list, list):
            raise ValueError(f"Match {match_id}: invalid 'info.player_of_match' list")

        if not potm_list:
            continue

        registry = info.get("registry")
        if not isinstance(registry, dict) or not isinstance(registry.get("people"), dict):
            raise ValueError(f"Match {match_id}: missing or invalid 'info.registry.people' mapping")
        registry_people = registry["people"]

        for player_name in potm_list:
            player_id = _resolve_registry_id(match_id, player_name, registry_people)

            id_key = (match_id, player_id)
            existing_name = seen_by_id.get(id_key)
            if existing_name is not None:
                if existing_name != player_name:
                    raise ValueError(
                        f"Match {match_id}: conflicting Player of the Match record for player ID "
                        f"{player_id!r}: existing={existing_name!r}, new={player_name!r}"
                    )
                deduped_count += 1
                continue

            seen_by_id[id_key] = player_name
            all_potm_rows.append({
                "Match ID": match_id,
                "Player ID": player_id,
                "Player Name": player_name,
            })

    _write_csv_atomic(output_file, CSV_HEADERS, all_potm_rows)
    return {"files": len(json_files), "rows": len(all_potm_rows), "deduped": deduped_count}


if __name__ == "__main__":
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(script_dir)))
    default_input_folder = os.path.join(project_root, "data", "raw")
    default_output_file = os.path.join(project_root, "data", "processed", "player_of_match.csv")

    result = extract_player_of_match(default_input_folder, default_output_file)
    print()
    print("Total records extracted:", result["rows"])
    print("Saved to:", default_output_file)
