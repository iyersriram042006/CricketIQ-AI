import { Link } from "react-router-dom";
import ErrorBanner from "../ErrorBanner";
import {
  Card,
  EmptyState,
  LoadingSkeleton,
  ResponsiveTable,
  SectionHeader,
  TeamBadge,
} from "../ui";
import { MISSING_VALUE, formatNumber, formatStat } from "../../utils/errors";

export function PlayerSeasonStatsCard({ section, onRetry }) {
  return (
    <Card as="section" padding="md" className="flex flex-col gap-4">
      <SectionHeader
        title="Season-wise Performance"
        description="Season-by-season batting record"
      />

      {section.loading && (
        <LoadingSkeleton variant="table" rows={5} label="Loading season statistics..." />
      )}

      {!section.loading && section.error && (
        <ErrorBanner message={section.error} onRetry={onRetry} />
      )}

      {!section.loading && !section.error && section.data.length === 0 && (
        <EmptyState title="No season statistics available." />
      )}

      {!section.loading && !section.error && section.data.length > 0 && (
        <ResponsiveTable label="Season-wise batting statistics">
          <table className="w-full min-w-[600px] border-collapse text-sm">
            <thead>
              <tr className="border-b border-border-subtle bg-surface-low text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
                <th scope="col" className="px-3 py-2.5 text-left">Season</th>
                <th scope="col" className="px-3 py-2.5 text-right">Innings</th>
                <th scope="col" className="px-3 py-2.5 text-right">Runs</th>
                <th scope="col" className="px-3 py-2.5 text-right">HS</th>
                <th scope="col" className="px-3 py-2.5 text-right">Avg</th>
                <th scope="col" className="px-3 py-2.5 text-right">SR</th>
                <th scope="col" className="px-3 py-2.5 text-right">100s</th>
                <th scope="col" className="px-3 py-2.5 text-right">50s</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle">
              {section.data.map((season, index) => (
                <tr
                  key={`${season.season ?? "unknown"}-${index}`}
                  className="transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-low"
                >
                  <td className="px-3 py-3 font-mono font-semibold tabular-nums text-on-surface">
                    {formatStat(season.season)}
                  </td>
                  <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                    {formatNumber(season.innings)}
                  </td>
                  <td className="px-3 py-3 text-right font-mono font-bold tabular-nums text-on-surface">
                    {formatNumber(season.runs)}
                  </td>
                  <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                    {formatNumber(season.highest_score)}
                  </td>
                  <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                    {formatStat(season.average)}
                  </td>
                  <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                    {formatStat(season.strike_rate)}
                  </td>
                  <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                    {formatNumber(season.hundreds)}
                  </td>
                  <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                    {formatNumber(season.fifties)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ResponsiveTable>
      )}
    </Card>
  );
}

export function PlayerOpponentsCard({ section, onRetry }) {
  return (
    <Card as="section" padding="md" className="flex flex-col gap-4">
      <SectionHeader
        title="Opponent Statistics"
        description="All-time batting splits by opposition team"
      />

      {section.loading && (
        <LoadingSkeleton variant="table" rows={5} label="Loading opponent statistics..." />
      )}

      {!section.loading && section.error && (
        <ErrorBanner message={section.error} onRetry={onRetry} />
      )}

      {!section.loading && !section.error && section.data.length === 0 && (
        <EmptyState title="No opponent statistics available." />
      )}

      {!section.loading && !section.error && section.data.length > 0 && (
        <ResponsiveTable label="Opponent batting statistics">
          <table className="w-full min-w-[480px] border-collapse text-sm">
            <thead>
              <tr className="border-b border-border-subtle bg-surface-low text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
                <th scope="col" className="px-3 py-2.5 text-left">Opponent</th>
                <th scope="col" className="px-3 py-2.5 text-right">Innings</th>
                <th scope="col" className="px-3 py-2.5 text-right">Runs</th>
                <th scope="col" className="px-3 py-2.5 text-right">Average</th>
                <th scope="col" className="px-3 py-2.5 text-right">Strike Rate</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle">
              {section.data.map((team, index) => {
                const hasOpponent =
                  typeof team.opponent === "string" && team.opponent.trim().length > 0;

                return (
                  <tr
                    key={`${team.opponent ?? "unknown"}-${index}`}
                    className="transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-low"
                  >
                    <td className="px-3 py-3">
                      {hasOpponent ? (
                        <Link
                          to={`/teams/${encodeURIComponent(team.opponent)}`}
                          className="inline-flex min-w-0 items-center gap-2 font-medium text-on-surface transition-colors duration-[var(--ciq-duration-state)] hover:text-primary hover:underline"
                        >
                          <TeamBadge teamName={team.opponent} size="xs" />
                          <span className="truncate">{team.opponent}</span>
                        </Link>
                      ) : (
                        <span className="text-on-surface">{MISSING_VALUE}</span>
                      )}
                    </td>
                    <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                      {formatNumber(team.innings)}
                    </td>
                    <td className="px-3 py-3 text-right font-mono font-bold tabular-nums text-on-surface">
                      {formatNumber(team.runs)}
                    </td>
                    <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                      {formatStat(team.average)}
                    </td>
                    <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                      {formatStat(team.strike_rate)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ResponsiveTable>
      )}
    </Card>
  );
}

export function PlayerVenuesCard({ section, onRetry }) {
  return (
    <Card as="section" padding="md" className="flex flex-col gap-4">
      <SectionHeader
        title="Venue Statistics"
        description="All-time batting splits by ground"
      />

      {section.loading && (
        <LoadingSkeleton variant="table" rows={5} label="Loading venue statistics..." />
      )}

      {!section.loading && section.error && (
        <ErrorBanner message={section.error} onRetry={onRetry} />
      )}

      {!section.loading && !section.error && section.data.length === 0 && (
        <EmptyState title="No venue statistics available." />
      )}

      {!section.loading && !section.error && section.data.length > 0 && (
        <ResponsiveTable label="Venue batting statistics">
          <table className="w-full min-w-[540px] border-collapse text-sm">
            <thead>
              <tr className="border-b border-border-subtle bg-surface-low text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
                <th scope="col" className="px-3 py-2.5 text-left">Venue</th>
                <th scope="col" className="px-3 py-2.5 text-right">Innings</th>
                <th scope="col" className="px-3 py-2.5 text-right">Runs</th>
                <th scope="col" className="px-3 py-2.5 text-right">HS</th>
                <th scope="col" className="px-3 py-2.5 text-right">Avg</th>
                <th scope="col" className="px-3 py-2.5 text-right">SR</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle">
              {section.data.map((venue, index) => (
                <tr
                  key={`${venue.venue ?? "unknown"}-${index}`}
                  className="transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-low"
                >
                  <td className="px-3 py-3 font-medium text-on-surface">
                    {formatStat(venue.venue)}
                  </td>
                  <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                    {formatNumber(venue.innings)}
                  </td>
                  <td className="px-3 py-3 text-right font-mono font-bold tabular-nums text-on-surface">
                    {formatNumber(venue.runs)}
                  </td>
                  <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                    {formatNumber(venue.highest_score)}
                  </td>
                  <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                    {formatStat(venue.average)}
                  </td>
                  <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                    {formatStat(venue.strike_rate)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ResponsiveTable>
      )}
    </Card>
  );
}
