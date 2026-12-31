import { ArrowUpRight } from "lucide-react";
import { Link } from "react-router-dom";
import { TeamBadge } from "../ui";
import { formatStat } from "../../utils/errors";
import { getTeamAccentVar } from "../../utils/identity";

function TeamCardGrid({ teams }) {
  return (
    <ul
      aria-label="Teams directory"
      className="grid list-none grid-cols-1 gap-4 p-0 sm:grid-cols-2 lg:grid-cols-3"
    >
      {teams.map((team) => {
        const teamName = formatStat(team.team_name);
        const accentVar = getTeamAccentVar(team.team_name);

        return (
          <li key={team.team_id} className="min-w-0">
            <Link
              to={`/teams/${encodeURIComponent(team.team_name)}`}
              className="group flex min-h-[96px] min-w-0 items-center justify-between gap-4 rounded-lg border border-border-subtle bg-surface p-5 transition-colors duration-[var(--ciq-duration-state)] hover:border-primary/50 hover:bg-surface-low"
              style={accentVar ? { borderTopColor: accentVar, borderTopWidth: "3px" } : undefined}
            >
              <div className="flex min-w-0 items-center gap-4">
                <TeamBadge teamName={team.team_name} size="lg" />
                <div className="min-w-0">
                  <p className="font-display text-base font-bold leading-snug text-on-surface transition-colors duration-[var(--ciq-duration-state)] group-hover:text-primary sm:text-lg">
                    {teamName}
                  </p>
                  <p className="mt-1 text-xs font-medium text-muted">
                    View franchise profile
                  </p>
                </div>
              </div>

              <ArrowUpRight
                size={18}
                aria-hidden="true"
                className="shrink-0 text-muted transition-transform duration-[var(--ciq-duration-state)] group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-primary"
              />
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

export default TeamCardGrid;
