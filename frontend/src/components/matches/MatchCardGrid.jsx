import { ArrowUpRight } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge, TeamBadge } from "../ui";
import { formatStat } from "../../utils/errors";
import { formatToss } from "../../utils/matchFormat";

function MatchCardGrid({ matches }) {
  return (
    <ul
      aria-label="Matches directory"
      className="grid list-none grid-cols-1 gap-4 p-0 lg:grid-cols-2"
    >
      {matches.map((match) => {
        const matchIdText = formatStat(match.match_id);
        const seasonText = formatStat(match.season);
        const team1 = formatStat(match.team_1);
        const team2 = formatStat(match.team_2);
        const venueText = formatStat(match.venue);
        const cityText = formatStat(match.city);
        const winnerText = formatStat(match.match_winner);
        const tossText = formatToss(match.toss_winner, match.toss_decision);

        return (
          <li key={match.match_id} className="min-w-0">
            <Link
              to={`/matches/${encodeURIComponent(String(match.match_id))}`}
              className="group flex h-full min-w-0 flex-col gap-4 rounded-lg border border-border-subtle bg-surface p-4 transition-colors duration-[var(--ciq-duration-state)] hover:border-primary/50 hover:bg-surface-low sm:p-5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex min-w-0 flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-semibold tabular-nums text-muted">
                    Match #{matchIdText}
                  </span>
                  <Badge variant="neutral">Season {seasonText}</Badge>
                </div>

                <ArrowUpRight
                  size={18}
                  aria-hidden="true"
                  className="shrink-0 text-muted transition-transform duration-[var(--ciq-duration-state)] group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-primary"
                />
              </div>

              <div className="flex min-w-0 items-start gap-3">
                <div className="flex shrink-0 items-center gap-1.5 pt-0.5">
                  <TeamBadge teamName={match.team_1} size="sm" loading="lazy" />
                  <TeamBadge teamName={match.team_2} size="sm" loading="lazy" />
                </div>

                <h2 className="min-w-0 font-display text-base font-bold leading-snug text-on-surface transition-colors duration-[var(--ciq-duration-state)] group-hover:text-primary sm:text-lg">
                  {team1} vs {team2}
                </h2>
              </div>

              <dl className="mt-auto grid grid-cols-1 gap-2 border-t border-border-subtle pt-3 text-xs sm:grid-cols-2 sm:gap-x-4 sm:gap-y-2 sm:text-sm">
                <div className="min-w-0">
                  <dt className="inline font-semibold text-on-surface-variant">
                    Venue:{" "}
                  </dt>
                  <dd className="inline break-words text-on-surface">
                    {venueText}
                  </dd>
                </div>

                <div className="min-w-0">
                  <dt className="inline font-semibold text-on-surface-variant">
                    City:{" "}
                  </dt>
                  <dd className="inline break-words text-on-surface-variant">
                    {cityText}
                  </dd>
                </div>

                <div className="min-w-0">
                  <dt className="inline font-semibold text-on-surface-variant">
                    Winner:{" "}
                  </dt>
                  <dd className="inline break-words font-medium text-on-surface">
                    {winnerText}
                  </dd>
                </div>

                <div className="min-w-0">
                  <dt className="inline font-semibold text-on-surface-variant">
                    Toss:{" "}
                  </dt>
                  <dd className="inline break-words text-on-surface-variant">
                    {tossText}
                  </dd>
                </div>
              </dl>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

export default MatchCardGrid;
