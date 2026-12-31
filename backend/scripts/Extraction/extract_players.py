# extract_players.py
# CricketIQ AI - Read IPL match JSON files, extract every unique playing squad
# member AND fielder (including substitute-only fielders) using match-scoped
# Cricsheet registry IDs while excluding officials-only IDs, and save atomically.

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cricsheet import (  # noqa: E402
    iter_deliveries,
    load_match_json,
    resolve_registry_id,
    write_csv_atomic,
)

CSV_HEADERS = ["Player ID", "Player Name"]


def extract_players(input_folder, output_file):
    json_files = sorted(f for f in os.listdir(input_folder) if f.endswith(".json"))
    all_players = {}

    for filename in json_files:
        file_path = os.path.join(input_folder, filename)
        match_id = os.path.splitext(filename)[0]
        data = load_match_json(file_path)

        info = data["info"]
        registry = info.get("registry")
        if not isinstance(registry, dict) or not isinstance(registry.get("people"), dict):
            raise ValueError(f"Match {match_id}: missing or invalid 'info.registry.people' mapping")
        registry_people = registry["people"]

        # Squad members (starting XI + match/impact substitutes listed in info.players)
        players_by_team = info.get("players")
        if not isinstance(players_by_team, dict):
            raise ValueError(f"Match {match_id}: missing or invalid 'info.players' mapping")
        for team_name, names in players_by_team.items():
            if not isinstance(names, list):
                raise ValueError(f"Match {match_id}: invalid player list for team {team_name!r}")
            for player_name in names:
                player_id = resolve_registry_id(match_id, player_name, registry_people)
                all_players[player_id] = player_name

        # Retain substitute-only fielders referenced in wickets[].fielders[]
        # while keeping officials-only registry entries excluded.
        for _inn, _ov, _seq, _ball, _innings, delivery in iter_deliveries(data):
            for wicket in delivery.get("wickets", []):
                for fielder in wicket.get("fielders", []):
                    if not isinstance(fielder, dict):
                        raise ValueError(f"Match {match_id}: invalid fielder object {fielder!r}")
                    fielder_name = fielder.get("name")
                    fielder_id = resolve_registry_id(match_id, fielder_name, registry_people)
                    all_players.setdefault(fielder_id, fielder_name)

    final_rows = [
        {"Player ID": player_id, "Player Name": player_name}
        for player_id, player_name in sorted(all_players.items())
    ]
    write_csv_atomic(output_file, CSV_HEADERS, final_rows, prefix=".players_")
    return {"files": len(json_files), "rows": len(final_rows)}


if __name__ == "__main__":
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(script_dir)))
    default_input_folder = os.path.join(project_root, "data", "raw")
    default_output_file = os.path.join(project_root, "data", "processed", "players.csv")
    result = extract_players(default_input_folder, default_output_file)
    print()
    print("Total unique players extracted:", result["rows"])
    print("Saved to:", default_output_file)
