import { isObjectArray } from "../utils/errors";
import SearchCombobox from "./ui/SearchCombobox";

const validateTeams = (data) =>
  isObjectArray(data) &&
  data.every((team) => typeof team.team_name === "string");

const getTeamValue = (team) => team.team_name;
const getTeamLabel = (team) => team.team_name;
const getTeamKey = (team, index) => `${team.team_name ?? "unknown"}-${index}`;

function TeamSearch({
  onSelect,
  onSelectItem = null,
  externalDisplay = null,
  label = "Search team",
  placeholder = "Search team...",
}) {
  return (
    <SearchCombobox
      label={label}
      placeholder={placeholder}
      searchPath="/teams/search"
      validateItems={validateTeams}
      getItemValue={getTeamValue}
      getItemLabel={getTeamLabel}
      getItemKey={getTeamKey}
      onSelect={onSelect}
      onSelectItem={onSelectItem}
      externalDisplay={externalDisplay}
      emptyText="No teams found."
      resourceLabel="Teams"
    />
  );
}

export default TeamSearch;
