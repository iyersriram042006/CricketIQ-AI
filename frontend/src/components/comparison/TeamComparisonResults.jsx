import { useId } from "react";
import { Link } from "react-router-dom";
import {
  Card,
  SectionHeader,
  StatCard,
  TeamBadge,
} from "../ui";
import { formatNumber } from "../../utils/errors";
import { getTeamAccentVar } from "../../utils/identity";
import { computeBarPercent } from "../../utils/comparison";

function isNonNegativeNumber(value) {
  return typeof value === "number" && Number.isFinite(value) && value >= 0;
}

function TeamComparisonResults({ comparedTeams, result }) {
  const h2hHeadingId = useId();
  const accent1 = getTeamAccentVar(comparedTeams.team1);
  const accent2 = getTeamAccentVar(comparedTeams.team2);
  const hasAccentBar = Boolean(accent1 && accent2);

  const hasValidTotals =
    isNonNegativeNumber(result.matches) &&
    isNonNegativeNumber(result.team1_wins) &&
    isNonNegativeNumber(result.team2_wins);
  const hasConsistentTotals =
    hasValidTotals && result.matches >= result.team1_wins + result.team2_wins;
  const otherOutcomes = hasConsistentTotals
    ? result.matches - result.team1_wins - result.team2_wins
    : null;

  const team1Pct = hasConsistentTotals
    ? computeBarPercent(result.team1_wins, result.matches)
    : 0;
  const team2Pct = hasConsistentTotals
    ? computeBarPercent(result.team2_wins, result.matches)
    : 0;
  const otherPct =
    otherOutcomes !== null && otherOutcomes > 0
      ? computeBarPercent(otherOutcomes, result.matches)
      : 0;

  return (
    <div className="flex min-w-0 flex-col gap-6">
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

        <div className="flex flex-col items-center justify-center gap-6 p-6 sm:flex-row sm:gap-12 sm:p-8">
          <div className="flex min-w-0 flex-1 flex-col items-center gap-3 text-center">
            <TeamBadge teamName={comparedTeams.team1} size="xl" />
            <Link
              to={`/teams/${encodeURIComponent(comparedTeams.team1)}`}
              className="break-words font-display text-lg font-bold text-on-surface transition-colors duration-[var(--ciq-duration-state)] hover:text-primary hover:underline sm:text-xl"
            >
              {comparedTeams.team1}
            </Link>
          </div>

          <span className="shrink-0 rounded-full border border-border-subtle bg-surface-low px-4 py-1.5 font-mono text-sm font-bold uppercase tracking-widest text-muted">
            VS
          </span>

          <div className="flex min-w-0 flex-1 flex-col items-center gap-3 text-center">
            <TeamBadge teamName={comparedTeams.team2} size="xl" />
            <Link
              to={`/teams/${encodeURIComponent(comparedTeams.team2)}`}
              className="break-words font-display text-lg font-bold text-on-surface transition-colors duration-[var(--ciq-duration-state)] hover:text-secondary hover:underline sm:text-xl"
            >
              {comparedTeams.team2}
            </Link>
          </div>
        </div>
      </Card>

      <Card
        as="section"
        aria-labelledby={h2hHeadingId}
        padding="md"
        className="flex flex-col gap-5"
      >
        <SectionHeader
          id={h2hHeadingId}
          title="Head to Head"
          description="Direct IPL encounters returned for the submitted matchup"
        />

        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <StatCard
            label="Matches Played"
            value={result.matches}
            format="number"
            variant="low"
          />
          <StatCard
            label={`${comparedTeams.team1} Wins`}
            value={result.team1_wins}
            format="number"
            variant="low"
          />
          <StatCard
            label={`${comparedTeams.team2} Wins`}
            value={result.team2_wins}
            format="number"
            variant="low"
          />
        </div>

        <div className="flex flex-col gap-3 rounded-lg border border-border-subtle bg-surface-low p-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
            Outcome Distribution
          </p>

          {!hasValidTotals || result.matches === 0 ? (
            <p className="text-sm text-muted">
              No recorded head-to-head matches for this matchup.
            </p>
          ) : !hasConsistentTotals ? (
            <p className="text-sm text-muted">
              Outcome distribution unavailable for inconsistent totals.
            </p>
          ) : (
            <>
              <div
                aria-hidden="true"
                className="flex h-3 w-full overflow-hidden rounded-full bg-surface-container"
              >
                {team1Pct > 0 && (
                  <div
                    className="h-full transition-[width] duration-[var(--ciq-duration-surface)]"
                    style={{
                      width: `${team1Pct}%`,
                      backgroundColor: "var(--ciq-chart-1)",
                    }}
                  />
                )}
                {team2Pct > 0 && (
                  <div
                    className="h-full transition-[width] duration-[var(--ciq-duration-surface)]"
                    style={{
                      width: `${team2Pct}%`,
                      backgroundColor: "var(--ciq-chart-2)",
                    }}
                  />
                )}
                {otherPct > 0 && (
                  <div
                    className="h-full transition-[width] duration-[var(--ciq-duration-surface)]"
                    style={{
                      width: `${otherPct}%`,
                      backgroundColor: "var(--ciq-neutral)",
                    }}
                  />
                )}
              </div>

              <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-on-surface-variant">
                <span className="inline-flex items-center gap-1.5 font-medium text-on-surface">
                  <span
                    aria-hidden="true"
                    className="h-2.5 w-2.5 rounded-full"
                    style={{ backgroundColor: "var(--ciq-chart-1)" }}
                  />
                  {comparedTeams.team1}: {formatNumber(result.team1_wins)}
                </span>
                <span className="inline-flex items-center gap-1.5 font-medium text-on-surface">
                  <span
                    aria-hidden="true"
                    className="h-2.5 w-2.5 rounded-full"
                    style={{ backgroundColor: "var(--ciq-chart-2)" }}
                  />
                  {comparedTeams.team2}: {formatNumber(result.team2_wins)}
                </span>
                {otherOutcomes !== null && otherOutcomes > 0 && (
                  <span className="inline-flex items-center gap-1.5 font-medium text-on-surface">
                    <span
                      aria-hidden="true"
                      className="h-2.5 w-2.5 rounded-full"
                      style={{ backgroundColor: "var(--ciq-neutral)" }}
                    />
                    Other Outcomes: {formatNumber(otherOutcomes)}
                  </span>
                )}
              </div>

              {otherOutcomes !== null && otherOutcomes > 0 && (
                <p className="text-xs text-muted">
                  Other Outcomes represents matches not counted as a win for either team; the comparison endpoint does not distinguish ties and no-results.
                </p>
              )}
            </>
          )}
        </div>
      </Card>
    </div>
  );
}

export default TeamComparisonResults;
