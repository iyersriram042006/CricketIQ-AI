import { Link } from "react-router-dom";
import ErrorBanner from "../ErrorBanner";
import {
  Badge,
  Card,
  EmptyState,
  LoadingSkeleton,
  ResponsiveTable,
  SectionHeader,
  TeamBadge,
} from "../ui";
import { MISSING_VALUE, formatNumber, formatStat } from "../../utils/errors";

function PlayerRecentInningsCard({ section, onRetry }) {
  return (
    <Card as="section" padding="md" className="flex flex-col gap-4">
      <SectionHeader
        title="Recent Innings"
        description="Latest recorded batting appearances"
      />

      {section.loading && (
        <LoadingSkeleton variant="table" rows={5} label="Loading recent innings..." />
      )}

      {!section.loading && section.error && (
        <ErrorBanner message={section.error} onRetry={onRetry} />
      )}

      {!section.loading && !section.error && section.data.length === 0 && (
        <EmptyState title="No recent innings available." />
      )}

      {!section.loading && !section.error && section.data.length > 0 && (
        <ResponsiveTable label="Recent innings">
          <table className="w-full min-w-[560px] border-collapse text-sm">
            <thead>
              <tr className="border-b border-border-subtle bg-surface-low text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
                <th scope="col" className="px-3 py-2.5 text-left">Season</th>
                <th scope="col" className="px-3 py-2.5 text-left">Opponent</th>
                <th scope="col" className="px-3 py-2.5 text-right">Runs</th>
                <th scope="col" className="px-3 py-2.5 text-right">Balls</th>
                <th scope="col" className="px-3 py-2.5 text-right">Strike Rate</th>
                <th scope="col" className="px-3 py-2.5 text-center">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle">
              {section.data.map((inning, index) => {
                const hasOpponent =
                  typeof inning.opponent === "string" && inning.opponent.trim().length > 0;
                const runsText =
                  typeof inning.runs === "number" && Number.isFinite(inning.runs)
                    ? `${formatNumber(inning.runs)}${inning.out === false ? "*" : ""}`
                    : MISSING_VALUE;

                return (
                  <tr
                    key={`${inning.season ?? "unknown"}-${inning.opponent ?? "unknown"}-${index}`}
                    className="transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-low"
                  >
                    <td className="px-3 py-3 font-mono text-xs font-medium tabular-nums text-on-surface-variant">
                      {formatStat(inning.season)}
                    </td>
                    <td className="px-3 py-3">
                      {hasOpponent ? (
                        <Link
                          to={`/teams/${encodeURIComponent(inning.opponent)}`}
                          className="inline-flex min-w-0 items-center gap-2 font-medium text-on-surface transition-colors duration-[var(--ciq-duration-state)] hover:text-primary hover:underline"
                        >
                          <TeamBadge teamName={inning.opponent} size="xs" />
                          <span className="truncate">{inning.opponent}</span>
                        </Link>
                      ) : (
                        <span className="text-on-surface">{MISSING_VALUE}</span>
                      )}
                    </td>
                    <td className="px-3 py-3 text-right font-mono font-bold tabular-nums text-on-surface">
                      {runsText}
                    </td>
                    <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                      {formatNumber(inning.balls_faced)}
                    </td>
                    <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                      {formatStat(inning.strike_rate)}
                    </td>
                    <td className="px-3 py-3 text-center">
                      {inning.out === true ? (
                        <Badge variant="error">Out</Badge>
                      ) : inning.out === false ? (
                        <Badge variant="success">Not Out</Badge>
                      ) : (
                        <span className="text-muted">{MISSING_VALUE}</span>
                      )}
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

export default PlayerRecentInningsCard;
