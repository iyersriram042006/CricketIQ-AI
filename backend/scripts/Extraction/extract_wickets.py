# extract_wickets.py
# CricketIQ AI - Read IPL match JSON files, emit validated wickets.csv AND
# normalized wicket_fielders.csv (linked by exact wicket-event identity),
# resolving fielder IDs through match-scoped Cricsheet registry mappings.

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cricsheet import (  # noqa: E402
    iter_deliveries,
    load_match_json,
    resolve_registry_id,
    write_csv_atomic,
)

WICKET_HEADERS = [
    "Match ID",
    "Innings Number",
    "Batting Team",
    "Over",
    "Ball Number",
    "Batter Out",
    "Bowler",
    "Fielder",
    "Kind of Wicket",
    "Delivery Sequence",
    "Wicket Event Sequence",
]

FIELDER_HEADERS = [
    "Match ID",
    "Innings Number",
    "Over",
    "Ball Number",
    "Batter Out",
    "Bowler",
    "Kind of Wicket",
    "Delivery Sequence",
    "Wicket Event Sequence",
    "Fielder Seq",
    "Fielder ID",
    "Fielder Name",
    "Is Substitute",
]


def extract_wickets(input_folder, output_file, fielders_output_file=None):
    if fielders_output_file is None:
        fielders_output_file = os.path.join(
            os.path.dirname(os.path.abspath(output_file)),
            "wicket_fielders.csv",
        )

    json_files = sorted(f for f in os.listdir(input_folder) if f.endswith(".json"))
    all_wicket_rows = []
    all_fielder_rows = []
    seen_wicket_keys = set()

    for filename in json_files:
        file_path = os.path.join(input_folder, filename)
        match_id = os.path.splitext(filename)[0]
        data = load_match_json(file_path)

        info = data["info"]
        registry = info.get("registry")
        if not isinstance(registry, dict) or not isinstance(registry.get("people"), dict):
            raise ValueError(f"Match {match_id}: missing or invalid 'info.registry.people' mapping")
        registry_people = registry["people"]

        players_by_team = info.get("players", {})
        if not isinstance(players_by_team, dict):
            raise ValueError(f"Match {match_id}: invalid 'info.players' mapping")
        squad_ids = {
            resolve_registry_id(match_id, name, registry_people)
            for names in players_by_team.values()
            for name in names
        }

        for innings_number, over_number, sequence, ball_num, innings, delivery in iter_deliveries(data):
            wickets = delivery.get("wickets", [])
            if not isinstance(wickets, list):
                raise ValueError(f"Match {match_id} inn {innings_number} seq {sequence}: invalid wickets list")
            for event_seq, wicket in enumerate(wickets, start=1):
                if sequence < 1 or event_seq > 32767 or not isinstance(wicket, dict):
                    raise ValueError(f"Match {match_id} inn {innings_number} seq {sequence}: invalid wicket event")
                batter_out = wicket["player_out"]
                bowler = delivery["bowler"]
                kind = wicket["kind"]
                wkt_key = (match_id, innings_number, sequence, event_seq)
                if wkt_key in seen_wicket_keys:
                    raise ValueError(f"Duplicate wicket event identity encountered: {wkt_key}")
                seen_wicket_keys.add(wkt_key)
                if resolve_registry_id(match_id, batter_out, registry_people) not in squad_ids:
                    raise ValueError(f"Match {match_id}: batter out {batter_out!r} absent from match squads")
                resolve_registry_id(match_id, bowler, registry_people)

                raw_fielders = wicket.get("fielders", [])
                if not isinstance(raw_fielders, list):
                    raise ValueError(f"Match {match_id}: invalid fielders list on wicket {wkt_key}")

                fielder_names = []
                seen_fielder_ids = set()
                for fielder_seq, fielder in enumerate(raw_fielders, start=1):
                    if not isinstance(fielder, dict):
                        raise ValueError(f"Match {match_id}: invalid fielder entry {fielder!r}")
                    fielder_name = fielder.get("name")
                    fielder_id = resolve_registry_id(match_id, fielder_name, registry_people)
                    if fielder_id in seen_fielder_ids:
                        raise ValueError(
                            f"Match {match_id}: duplicate fielder ID {fielder_id!r} on wicket {wkt_key}"
                        )
                    seen_fielder_ids.add(fielder_id)
                    if "substitute" in fielder and not isinstance(fielder["substitute"], bool):
                        raise ValueError(
                            f"Match {match_id}: non-boolean substitute flag on wicket {wkt_key}: {fielder!r}"
                        )
                    is_sub = bool(fielder.get("substitute", False))
                    if not is_sub and fielder_id not in squad_ids:
                        raise ValueError(
                            f"Match {match_id}: non-substitute fielder {fielder_name!r} "
                            f"({fielder_id}) absent from match squads"
                        )
                    fielder_names.append(fielder_name)
                    all_fielder_rows.append({
                        "Match ID": match_id,
                        "Innings Number": innings_number,
                        "Over": over_number,
                        "Ball Number": ball_num,
                        "Batter Out": batter_out,
                        "Bowler": bowler,
                        "Kind of Wicket": kind,
                        "Delivery Sequence": sequence,
                        "Wicket Event Sequence": event_seq,
                        "Fielder Seq": fielder_seq,
                        "Fielder ID": fielder_id,
                        "Fielder Name": fielder_name,
                        "Is Substitute": is_sub,
                    })

                all_wicket_rows.append({
                    "Match ID": match_id,
                    "Innings Number": innings_number,
                    "Batting Team": innings["team"],
                    "Over": over_number,
                    "Ball Number": ball_num,
                    "Batter Out": batter_out,
                    "Bowler": bowler,
                    "Fielder": ", ".join(fielder_names),
                    "Kind of Wicket": kind,
                    "Delivery Sequence": sequence,
                    "Wicket Event Sequence": event_seq,
                })

    write_csv_atomic(output_file, WICKET_HEADERS, all_wicket_rows, prefix=".wickets_")
    write_csv_atomic(fielders_output_file, FIELDER_HEADERS, all_fielder_rows, prefix=".wicket_fielders_")
    return {
        "files": len(json_files),
        "wickets": len(all_wicket_rows),
        "fielders": len(all_fielder_rows),
    }


if __name__ == "__main__":
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(script_dir)))
    default_input_folder = os.path.join(project_root, "data", "raw")
    default_output_file = os.path.join(project_root, "data", "processed", "wickets.csv")
    result = extract_wickets(default_input_folder, default_output_file)
    print()
    print("Total wickets successfully exported:", result["wickets"])
    print("Total wicket fielders exported:", result["fielders"])
    print("Saved to:", default_output_file)
