import { ArrowLeft } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge, Card, TeamBadge } from "../ui";
import { formatStat } from "../../utils/errors";
import { getTeamAccentVar } from "../../utils/identity";
import { formatMatchDate, formatToss } from "../../utils/matchFormat";

function MatchScorecardHeader({ match, hasSuperOver }) {
  const team1 = formatStat(match.team_1);
  const team2 = formatStat(match.team_2);
  const accent1 = getTeamAccentVar(match.team_1);
  const accent2 = getTeamAccentVar(match.team_2);
  const hasAccentBar = Boolean(accent1 && accent2);
  const formattedDate = formatMatchDate(match.match_date);
  const cityText =
    typeof match.city === "string" && match.city.trim().length > 0
      ? match.city.trim()
      : null;
  const tossText = formatToss(match.toss_winner, match.toss_decision);
  const matchIdText = formatStat(match.match_id);

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-4 gap-y-2 text-sm">
        <Link
          to="/matches"
          className="inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-full border border-border-subtle bg-surface px-3.5 py-1.5 text-xs font-semibold text-on-surface transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-low sm:min-h-9"
        >
          <ArrowLeft size={14} aria-hidden="true" />
          <span>Back to Matches</span>
        </Link>

        <nav aria-label="Breadcrumb" className="min-w-0 max-w-full">
          <ol className="flex min-w-0 list-none flex-wrap items-center gap-x-1.5 gap-y-1 p-0 font-mono text-xs text-muted">
            <li className="inline-flex items-center">
              <Link
                to="/"
                className="inline-flex min-h-7 items-center rounded-sm px-0.5 hover:text-primary hover:underline"
              >
                Dashboard
              </Link>
            </li>
            <li aria-hidden="true" className="select-none">/</li>
            <li className="inline-flex items-center">
              <Link
                to="/matches"
                className="inline-flex min-h-7 items-center rounded-sm px-0.5 hover:text-primary hover:underline"
              >
                Matches
              </Link>
            </li>
            <li aria-hidden="true" className="select-none">/</li>
            <li
              aria-current="page"
              className="min-w-0 break-words font-medium text-on-surface"
            >
              Match #{matchIdText}
            </li>
          </ol>
        </nav>
      </div>

      <h1 className="font-display text-3xl font-extrabold tracking-tight text-on-surface sm:text-4xl">
        Match Scorecard
      </h1>

      <Card as="section" padding="none" className="overflow-hidden">
        {hasAccentBar && (
          <div
            aria-hidden="true"
            className="h-1 w-full"
            style={{
              background: `linear-gradient(90deg, ${accent1} 0%, ${accent1} 50%, ${accent2} 50%, ${accent2} 100%)`,
            }}
          />
        )}

        <div className="flex flex-col gap-5 p-4 sm:p-6 lg:p-8">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2 font-mono text-xs text-muted">
              <span className="font-semibold text-primary">
                Match #{matchIdText}
              </span>
              <span aria-hidden="true">·</span>
              <span>{formattedDate}</span>
            </div>

            {hasSuperOver && (
              <Badge variant="primary">Includes Super Over</Badge>
            )}
          </div>

          <div className="flex flex-col items-start gap-4 sm:flex-row sm:items-center">
            <div className="flex shrink-0 items-center gap-2">
              <TeamBadge teamName={match.team_1} size="lg" />
              <TeamBadge teamName={match.team_2} size="lg" />
            </div>

            <h2 className="min-w-0 font-display text-2xl font-extrabold tracking-tight text-on-surface sm:text-3xl">
              {team1} vs {team2}
            </h2>
          </div>

          <dl className="grid grid-cols-1 gap-3 border-t border-border-subtle pt-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="min-w-0 rounded-lg border border-border-subtle bg-surface-low p-3">
              <dt className="text-[11px] font-semibold uppercase tracking-wider text-muted">
                Winner
              </dt>
              <dd className="mt-1 break-words text-sm font-semibold text-on-surface">
                {formatStat(match.match_winner)}
              </dd>
            </div>

            <div className="min-w-0 rounded-lg border border-border-subtle bg-surface-low p-3">
              <dt className="text-[11px] font-semibold uppercase tracking-wider text-muted">
                Venue
              </dt>
              <dd className="mt-1 break-words text-sm font-medium text-on-surface">
                <span>{formatStat(match.venue)}</span>
                {cityText && (
                  <span className="mt-0.5 block text-xs text-muted">
                    {cityText}
                  </span>
                )}
              </dd>
            </div>

            <div className="min-w-0 rounded-lg border border-border-subtle bg-surface-low p-3">
              <dt className="text-[11px] font-semibold uppercase tracking-wider text-muted">
                Season
              </dt>
              <dd className="mt-1 font-mono text-sm font-semibold tabular-nums text-on-surface">
                {formatStat(match.season)}
              </dd>
            </div>

            <div className="min-w-0 rounded-lg border border-border-subtle bg-surface-low p-3">
              <dt className="text-[11px] font-semibold uppercase tracking-wider text-muted">
                Toss
              </dt>
              <dd className="mt-1 break-words text-sm font-medium text-on-surface">
                {tossText}
              </dd>
            </div>
          </dl>
        </div>
      </Card>
    </div>
  );
}

export default MatchScorecardHeader;
