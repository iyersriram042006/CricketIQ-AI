# extract_match_squads.py
# CricketIQ AI - Read IPL match JSON files, pull out the playing XI / listed
# players for both teams in every match, validate registry IDs and uniqueness,
# and atomically save one row per player per match to CSV.

import csv
import json
import os
import tempfile

CSV_HEADERS = ["Match ID", "Team Name", "Player ID", "Player Name"]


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

    fd, tmp_path = tempfile.mkstemp(prefix=".match_squads_", suffix=".csv", dir=output_dir)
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


def extract_match_squads(input_folder, output_file):
    json_files = sorted(f for f in os.listdir(input_folder) if f.endswith(".json"))

    seen_by_id = {}
    seen_by_name = {}
    all_squad_rows = []
    deduped_count = 0

    for filename in json_files:
        file_path = os.path.join(input_folder, filename)
        match_id = os.path.splitext(filename)[0]

        with open(file_path, "r") as f:
            data = json.load(f)

        info = data.get("info")
        if not isinstance(info, dict):
            raise ValueError(f"Match {match_id}: missing or invalid 'info' object")

        players_by_team = info.get("players")
        if players_by_team is None:
            players_by_team = {}
        if not isinstance(players_by_team, dict):
            raise ValueError(f"Match {match_id}: invalid 'info.players' mapping")

        registry = info.get("registry")
        if not isinstance(registry, dict) or not isinstance(registry.get("people"), dict):
            if players_by_team:
                raise ValueError(f"Match {match_id}: missing or invalid 'info.registry.people' mapping")
            registry_people = {}
        else:
            registry_people = registry["people"]

        for team_name, player_names in players_by_team.items():
            if not isinstance(team_name, str) or not team_name.strip():
                raise ValueError(f"Match {match_id}: invalid blank team name {team_name!r}")
            if not isinstance(player_names, list):
                raise ValueError(
                    f"Match {match_id}: invalid player list for team {team_name!r}"
                )

            for player_name in player_names:
                player_id = _resolve_registry_id(match_id, player_name, registry_people)

                id_key = (match_id, player_id)
                name_key = (match_id, player_name)
                existing_by_id = seen_by_id.get(id_key)
                existing_by_name = seen_by_name.get(name_key)

                if existing_by_id is not None:
                    if existing_by_id != (team_name, player_name):
                        raise ValueError(
                            f"Match {match_id}: conflicting squad record for player ID "
                            f"{player_id!r}: existing={existing_by_id!r}, "
                            f"new={(team_name, player_name)!r}"
                        )
                    deduped_count += 1
                    continue

                if existing_by_name is not None:
                    raise ValueError(
                        f"Match {match_id}: conflicting squad record for player name "
                        f"{player_name!r}: existing={existing_by_name!r}, "
                        f"new={(team_name, player_id)!r}"
                    )

                seen_by_id[id_key] = (team_name, player_name)
                seen_by_name[name_key] = (team_name, player_id)

                all_squad_rows.append({
                    "Match ID": match_id,
                    "Team Name": team_name,
                    "Player ID": player_id,
                    "Player Name": player_name,
                })

    _write_csv_atomic(output_file, CSV_HEADERS, all_squad_rows)
    return {"files": len(json_files), "rows": len(all_squad_rows), "deduped": deduped_count}


if __name__ == "__main__":
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(script_dir)))
    default_input_folder = os.path.join(project_root, "data", "raw")
    default_output_file = os.path.join(project_root, "data", "processed", "match_squads.csv")

    result = extract_match_squads(default_input_folder, default_output_file)
    print()
    print("Total squads extracted:", result["rows"])
    print("Saved to:", default_output_file)
