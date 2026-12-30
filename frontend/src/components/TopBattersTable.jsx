import { useEffect, useId, useState } from "react";
import { Link } from "react-router-dom";
import api from "../services/api";
import ErrorBanner from "./ErrorBanner";
import {
  Badge,
  Card,
  EmptyState,
  LoadingSkeleton,
  PlayerAvatar,
  ResponsiveTable,
  SectionHeader,
} from "./ui";
import {
  formatNumber,
  formatStat,
  getApiErrorMessage,
  getPlayerRowKey,
  isCanceledError,
  isObjectArray,
} from "../utils/errors";

function TopBattersTable({
  data,
  loading: controlledLoading,
  error: controlledError,
  onRetry: controlledRetry,
  heading = "Top 10 Batters",
}) {
  const headingId = useId();
  const isControlled =
    data !== undefined ||
    controlledLoading !== undefined ||
    controlledError !== undefined;

  const [internalBatters, setInternalBatters] = useState([]);
  const [internalLoading, setInternalLoading] = useState(!isControlled);
  const [internalError, setInternalError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (isControlled) return undefined;

    const controller = new AbortController();
    let active = true;

    setInternalBatters([]);
    setInternalLoading(true);
    setInternalError(null);

    api
      .get("/analytics/top-batters", { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isObjectArray(res.data)) {
          setInternalError("Unable to load data. Please try again.");
          return;
        }
        setInternalBatters(res.data);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setInternalError(getApiErrorMessage(err, "Top batters"));
      })
      .finally(() => {
        if (active) setInternalLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [isControlled, reloadKey]);

  const batters = isControlled ? (Array.isArray(data) ? data : []) : internalBatters;
  const loading = isControlled ? Boolean(controlledLoading) : internalLoading;
  const error = isControlled ? controlledError : internalError;
  const handleRetry = isControlled
    ? controlledRetry
    : () => setReloadKey((prev) => prev + 1);

  const maxRuns = batters.reduce((max, item) => {
    if (typeof item?.runs === "number" && Number.isFinite(item.runs) && item.runs > max) {
      return item.runs;
    }
    return max;
  }, 0);

  return (
    <Card as="section" aria-labelledby={headingId} padding="md" className="flex flex-col gap-5">
      <SectionHeader
        id={headingId}
        title={heading}
        description="Career cumulative batting rankings"
        actions={<Badge variant="primary">All-Time</Badge>}
      />

      {loading && (
        <LoadingSkeleton variant="table" rows={5} label="Loading top batters..." />
      )}

      {!loading && error && (
        <ErrorBanner message={error} onRetry={handleRetry} />
      )}

      {!loading && !error && batters.length === 0 && (
        <EmptyState title="No batting statistics available." />
      )}

      {!loading && !error && batters.length > 0 && (
        <ResponsiveTable label={`${heading} table`}>
          <table className="w-full min-w-[540px] border-collapse text-sm">
            <thead>
              <tr className="border-b border-border-subtle bg-surface-low text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
                <th scope="col" className="w-10 px-3 py-2.5 text-left">#</th>
                <th scope="col" className="px-3 py-2.5 text-left">Player</th>
                <th scope="col" className="px-3 py-2.5 text-right">Runs</th>
                <th scope="col" className="px-3 py-2.5 text-right">Balls</th>
                <th scope="col" className="px-3 py-2.5 text-right">4s</th>
                <th scope="col" className="px-3 py-2.5 text-right">6s</th>
                <th scope="col" className="px-3 py-2.5 text-right">SR</th>
              </tr>
            </thead>

            <tbody className="divide-y divide-border-subtle">
              {batters.map((player, index) => {
                const hasPlayerId =
                  player.player_id !== null &&
                  player.player_id !== undefined &&
                  player.player_id !== "";
                const ratio =
                  maxRuns > 0 &&
                  typeof player.runs === "number" &&
                  Number.isFinite(player.runs) &&
                  player.runs > 0
                    ? Math.min(100, (player.runs / maxRuns) * 100)
                    : 0;

                return (
                  <tr
                    key={getPlayerRowKey(player.player_id, player.batter, index)}
                    className="transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-low"
                  >
                    <td className="px-3 py-3 font-mono text-xs font-semibold tabular-nums text-muted">
                      {String(index + 1).padStart(2, "0")}
                    </td>
                    <td className="px-3 py-3">
                      <div className="flex min-w-0 flex-col gap-1.5">
                        <div className="flex min-w-0 items-center gap-2.5">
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
                        <div
                          aria-hidden="true"
                          className="h-1 w-full overflow-hidden rounded-full bg-surface-container"
                        >
                          <div
                            className="h-full rounded-full bg-primary transition-[width] duration-[var(--ciq-duration-surface)]"
                            style={{ width: `${ratio}%` }}
                          />
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-3 text-right font-mono font-bold tabular-nums text-on-surface">
                      {formatNumber(player.runs)}
                    </td>
                    <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                      {formatNumber(player.balls_faced)}
                    </td>
                    <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                      {formatNumber(player.fours)}
                    </td>
                    <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                      {formatNumber(player.sixes)}
                    </td>
                    <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                      {formatStat(player.strike_rate)}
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

export default TopBattersTable;
