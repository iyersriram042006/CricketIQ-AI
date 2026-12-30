import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { PlayerAvatar } from "../ui";
import { formatStat, getPlayerRowKey } from "../../utils/errors";

function PlayerCardGrid({ players }) {
  return (
    <ul
      aria-label="Players directory"
      className="grid list-none grid-cols-1 gap-3 p-0 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4"
    >
      {players.map((player, index) => {
        const playerId = String(player.player_id);
        const name = formatStat(player.player_name);

        return (
          <li key={getPlayerRowKey(player.player_id, player.player_name, index)} className="min-w-0">
            <Link
              to={`/players/${encodeURIComponent(playerId)}`}
              className="group flex min-h-[68px] min-w-0 items-center gap-3 rounded-lg border border-border-subtle bg-surface px-4 py-3 transition-colors duration-[var(--ciq-duration-state)] hover:border-primary/50 hover:bg-surface-low"
            >
              <PlayerAvatar name={player.player_name} size="md" decorative />
              <div className="min-w-0 flex-1">
                <p className="truncate font-semibold text-on-surface transition-colors duration-[var(--ciq-duration-state)] group-hover:text-primary">
                  {name}
                </p>
                <p className="truncate font-mono text-xs text-muted">
                  {playerId}
                </p>
              </div>
              <ArrowRight
                size={16}
                aria-hidden="true"
                className="shrink-0 text-muted transition-transform duration-[var(--ciq-duration-state)] group-hover:translate-x-0.5 group-hover:text-primary"
              />
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

export default PlayerCardGrid;
