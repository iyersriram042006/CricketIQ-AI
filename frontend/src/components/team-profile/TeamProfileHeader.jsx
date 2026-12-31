import { ArrowLeft } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge, Card, TeamBadge } from "../ui";
import { formatStat } from "../../utils/errors";
import { getTeamAccentVar } from "../../utils/identity";

function TeamProfileHeader({ team, teamName }) {
  const displayName = formatStat(team?.team_name ?? teamName);
  const accentVar = getTeamAccentVar(team?.team_name ?? teamName);

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <Link
          to="/teams"
          className="inline-flex min-h-11 items-center gap-1.5 rounded-full border border-border-subtle bg-surface px-3.5 py-1.5 text-xs font-semibold text-on-surface transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-low sm:min-h-9"
        >
          <ArrowLeft size={14} aria-hidden="true" />
          <span>Back to Teams</span>
        </Link>

        <nav aria-label="Breadcrumb" className="flex flex-wrap items-center gap-1.5 font-mono text-xs text-muted">
          <Link to="/" className="hover:text-primary hover:underline">
            Dashboard
          </Link>
          <span aria-hidden="true">/</span>
          <Link to="/teams" className="hover:text-primary hover:underline">
            Teams
          </Link>
          <span aria-hidden="true">/</span>
          <span className="max-w-[180px] truncate text-on-surface sm:max-w-[300px]">
            {displayName}
          </span>
        </nav>
      </div>

      <h1 className="font-display text-3xl font-extrabold tracking-tight text-on-surface sm:text-4xl">
        Team Profile
      </h1>

      <Card
        as="section"
        padding="lg"
        className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between"
        style={accentVar ? { borderTopColor: accentVar, borderTopWidth: "3px" } : undefined}
      >
        <div className="flex min-w-0 items-center gap-4">
          <TeamBadge teamName={team?.team_name ?? teamName} size="xl" />
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <p className="text-xs font-semibold uppercase tracking-wider text-primary">
                Franchise Profile
              </p>
              <Badge variant="neutral">All-Time</Badge>
            </div>
            <h2 className="mt-1 font-display text-2xl font-extrabold tracking-tight text-on-surface sm:text-3xl">
              {displayName}
            </h2>
          </div>
        </div>

        <p className="max-w-xs text-xs text-on-surface-variant sm:text-right sm:text-sm">
          Canonical franchise record combining historical alias names where mapped by the backend.
        </p>
      </Card>
    </div>
  );
}

export default TeamProfileHeader;
