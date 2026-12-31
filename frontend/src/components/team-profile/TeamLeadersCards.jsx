import { useId } from "react";
import { Link } from "react-router-dom";
import ErrorBanner from "../ErrorBanner";
import {
  Card,
  EmptyState,
  LoadingSkeleton,
  PlayerAvatar,
  ResponsiveTable,
  SectionHeader,
} from "../ui";
import {
  formatNumber,
  formatStat,
  getPlayerRowKey,
} from "../../utils/errors";

export function TeamTopBattersCard({ section, onRetry }) {
  const headingId = useId();

  return (
    <Card as="section" aria-labelledby={headingId} padding="md" className="flex flex-col gap-4">
      <SectionHeader
        id={headingId}
        title="Top Run Scorers"
        description="Leading batters for this franchise"
      />

      {section.loading && (
        <LoadingSkeleton variant="table" rows={5} label="Loading top run scorers..." />
      )}

      {!section.loading && section.error && (
        <ErrorBanner message={section.error} onRetry={onRetry} />
      )}

      {!section.loading && !section.error && section.data.length === 0 && (
        <EmptyState title="No batting statistics available." />
      )}

      {!section.loading && !section.error && section.data.length > 0 && (
        <ResponsiveTable label="Top run scorers table">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-border-subtle bg-surface-low text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
                <th scope="col" className="w-8 px-2 py-2.5 text-left sm:w-10 sm:px-3">#</th>
                <th scope="col" className="px-2 py-2.5 text-left sm:px-3">Player</th>
                <th scope="col" className="whitespace-nowrap px-2 py-2.5 text-right sm:px-3">Runs</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle">
              {section.data.map((player, index) => {
                const hasPlayerId =
                  player.player_id !== null &&
                  player.player_id !== undefined &&
                  player.player_id !== "";

                return (
                  <tr
                    key={getPlayerRowKey(player.player_id, player.batter, index)}
                    className="transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-low"
                  >
                    <td className="px-2 py-3 font-mono text-xs font-semibold tabular-nums text-muted sm:px-3">
                      {String(index + 1).padStart(2, "0")}
                    </td>
                    <td className="px-2 py-3 sm:px-3">
                      <div className="flex min-w-0 items-center gap-2 sm:gap-2.5">
                        <PlayerAvatar name={player.batter} size="sm" decorative />
                        {hasPlayerId ? (
                          <Link
                            to={`/players/${encodeURIComponent(String(player.player_id))}`}
                            className="truncate font-semibold text-on-surface transition-colors duration-[var(--ciq-duration-state)] hover:text-primary hover:underline"
                          >
                            {formatStat(player.batter)}
                          </Link>
                        ) : (
                          <span className="truncate font-semibold text-on-surface">
                            {formatStat(player.batter)}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="whitespace-nowrap px-2 py-3 text-right font-mono font-bold tabular-nums text-on-surface sm:px-3">
                      {formatNumber(player.runs)}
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

export function TeamTopBowlersCard({ section, onRetry }) {
  const headingId = useId();

  return (
    <Card as="section" aria-labelledby={headingId} padding="md" className="flex flex-col gap-4">
      <SectionHeader
        id={headingId}
        title="Top Wicket Takers"
        description="Leading bowlers for this franchise"
      />

      {section.loading && (
        <LoadingSkeleton variant="table" rows={5} label="Loading top wicket takers..." />
      )}

      {!section.loading && section.error && (
        <ErrorBanner message={section.error} onRetry={onRetry} />
      )}

      {!section.loading && !section.error && section.data.length === 0 && (
        <EmptyState title="No bowling statistics available." />
      )}

      {!section.loading && !section.error && section.data.length > 0 && (
        <ResponsiveTable label="Top wicket takers table">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-border-subtle bg-surface-low text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
                <th scope="col" className="w-8 px-2 py-2.5 text-left sm:w-10 sm:px-3">#</th>
                <th scope="col" className="px-2 py-2.5 text-left sm:px-3">Bowler</th>
                <th scope="col" className="whitespace-nowrap px-2 py-2.5 text-right sm:px-3">Wickets</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle">
              {section.data.map((bowler, index) => {
                const hasPlayerId =
                  bowler.player_id !== null &&
                  bowler.player_id !== undefined &&
                  bowler.player_id !== "";

                return (
                  <tr
                    key={getPlayerRowKey(bowler.player_id, bowler.bowler, index)}
                    className="transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-low"
                  >
                    <td className="px-2 py-3 font-mono text-xs font-semibold tabular-nums text-muted sm:px-3">
                      {String(index + 1).padStart(2, "0")}
                    </td>
                    <td className="px-2 py-3 sm:px-3">
                      <div className="flex min-w-0 items-center gap-2 sm:gap-2.5">
                        <PlayerAvatar name={bowler.bowler} size="sm" decorative />
                        {hasPlayerId ? (
                          <Link
                            to={`/players/${encodeURIComponent(String(bowler.player_id))}`}
                            className="truncate font-semibold text-on-surface transition-colors duration-[var(--ciq-duration-state)] hover:text-secondary hover:underline"
                          >
                            {formatStat(bowler.bowler)}
                          </Link>
                        ) : (
                          <span className="truncate font-semibold text-on-surface">
                            {formatStat(bowler.bowler)}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="whitespace-nowrap px-2 py-3 text-right font-mono font-bold tabular-nums text-on-surface sm:px-3">
                      {formatNumber(bowler.wickets)}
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
