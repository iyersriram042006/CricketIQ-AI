import { getPlayerRowKey, isObjectArray } from "../utils/errors";
import SearchCombobox from "./ui/SearchCombobox";

const validatePlayers = (data) =>
  isObjectArray(data) &&
  data.every(
    (player) =>
      player.player_id !== null &&
      player.player_id !== undefined &&
      player.player_id !== "" &&
      typeof player.player_name === "string",
  );

const getPlayerValue = (player) => player.player_id;
const getPlayerLabel = (player) => player.player_name;
const getPlayerKey = (player, index) =>
  getPlayerRowKey(player.player_id, player.player_name, index);

function PlayerSearch({
  onSelect,
  onSelectItem = null,
  externalDisplay = null,
  label = "Search player",
  placeholder = "Search player...",
}) {
  return (
    <SearchCombobox
      label={label}
      placeholder={placeholder}
      searchPath="/players/search"
      validateItems={validatePlayers}
      getItemValue={getPlayerValue}
      getItemLabel={getPlayerLabel}
      getItemKey={getPlayerKey}
      onSelect={onSelect}
      onSelectItem={onSelectItem}
      externalDisplay={externalDisplay}
      emptyText="No players found."
      resourceLabel="Players"
    />
  );
}

export default PlayerSearch;
