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

function TopBowlersTable({
  data,
  loading: controlledLoading,
  error: controlledError,
  onRetry: controlledRetry,
  heading = "Top 10 Bowlers",
}) {
  const headingId = useId();
  const isControlled =
    data !== undefined ||
    controlledLoading !== undefined ||
    controlledError !== undefined;

  const [internalBowlers, setInternalBowlers] = useState([]);
  const [internalLoading, setInternalLoading] = useState(!isControlled);
  const [internalError, setInternalError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (isControlled) return undefined;

    const controller = new AbortController();
    let active = true;

    setInternalBowlers([]);
    setInternalLoading(true);
    setInternalError(null);

    api
      .get("/analytics/top-bowlers", { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isObjectArray(res.data)) {
          setInternalError("Unable to load data. Please try again.");
          return;
        }
        setInternalBowlers(res.data);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setInternalError(getApiErrorMessage(err, "Top bowlers"));
      })
      .finally(() => {
        if (active) setInternalLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [isControlled, reloadKey]);

  const bowlers = isControlled ? (Array.isArray(data) ? data : []) : internalBowlers;
  const loading = isControlled ? Boolean(controlledLoading) : internalLoading;
  const error = isControlled ? controlledError : internalError;
  const handleRetry = isControlled
    ? controlledRetry
    : () => setReloadKey((prev) => prev + 1);

  const maxWickets = bowlers.reduce((max, item) => {
    if (
      typeof item?.wickets === "number" &&
      Number.isFinite(item.wickets) &&
      item.wickets > max
    ) {
      return item.wickets;
    }
    return max;
  }, 0);

  return (
    <Card as="section" aria-labelledby={headingId} padding="md" className="flex flex-col gap-5">
      <SectionHeader
        id={headingId}
        title={heading}
        description="Career cumulative bowling rankings"
        actions={<Badge variant="secondary">All-Time</Badge>}
      />

      {loading && (
        <LoadingSkeleton variant="table" rows={5} label="Loading top bowlers..." />
      )}

      {!loading && error && (
        <ErrorBanner message={error} onRetry={handleRetry} />
      )}

      {!loading && !error && bowlers.length === 0 && (
        <EmptyState title="No bowling statistics available." />
      )}

      {!loading && !error && bowlers.length > 0 && (
        <ResponsiveTable label={`${heading} table`}>
          <table className="w-full min-w-[300px] border-collapse text-sm">
            <thead>
              <tr className="border-b border-border-subtle bg-surface-low text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
                <th scope="col" className="w-10 px-3 py-2.5 text-left">#</th>
                <th scope="col" className="px-3 py-2.5 text-left">Bowler</th>
                <th scope="col" className="px-3 py-2.5 text-right">Matches</th>
                <th scope="col" className="px-3 py-2.5 text-right">Wickets</th>
              </tr>
            </thead>

            <tbody className="divide-y divide-border-subtle">
              {bowlers.map((bowler, index) => {
                const hasPlayerId =
                  bowler.player_id !== null &&
                  bowler.player_id !== undefined &&
                  bowler.player_id !== "";
                const ratio =
                  maxWickets > 0 &&
                  typeof bowler.wickets === "number" &&
                  Number.isFinite(bowler.wickets) &&
                  bowler.wickets > 0
                    ? Math.min(100, (bowler.wickets / maxWickets) * 100)
                    : 0;

                return (
                  <tr
                    key={getPlayerRowKey(bowler.player_id, bowler.bowler, index)}
                    className="transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-low"
                  >
                    <td className="px-3 py-3 font-mono text-xs font-semibold tabular-nums text-muted">
                      {String(index + 1).padStart(2, "0")}
                    </td>
                    <td className="px-3 py-3">
                      <div className="flex min-w-0 flex-col gap-1.5">
                        <div className="flex min-w-0 items-center gap-2.5">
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
                        <div
                          aria-hidden="true"
                          className="h-1 w-full overflow-hidden rounded-full bg-surface-container"
                        >
                          <div
                            className="h-full rounded-full bg-secondary transition-[width] duration-[var(--ciq-duration-surface)]"
                            style={{ width: `${ratio}%` }}
                          />
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                      {formatNumber(bowler.matches)}
                    </td>
                    <td className="px-3 py-3 text-right font-mono font-bold tabular-nums text-on-surface">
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

export default TopBowlersTable;
