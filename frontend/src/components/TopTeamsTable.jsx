import { useEffect, useId, useState } from "react";
import { Link } from "react-router-dom";
import api from "../services/api";
import ErrorBanner from "./ErrorBanner";
import {
  Badge,
  Card,
  EmptyState,
  LoadingSkeleton,
  ResponsiveTable,
  SectionHeader,
  TeamBadge,
} from "./ui";
import {
  formatNumber,
  formatStat,
  getApiErrorMessage,
  isCanceledError,
  isObjectArray,
} from "../utils/errors";

function TopTeamsTable({
  data,
  loading: controlledLoading,
  error: controlledError,
  onRetry: controlledRetry,
  heading = "Top Teams",
}) {
  const headingId = useId();
  const isControlled =
    data !== undefined ||
    controlledLoading !== undefined ||
    controlledError !== undefined;

  const [internalTeams, setInternalTeams] = useState([]);
  const [internalLoading, setInternalLoading] = useState(!isControlled);
  const [internalError, setInternalError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (isControlled) return undefined;

    const controller = new AbortController();
    let active = true;

    setInternalTeams([]);
    setInternalLoading(true);
    setInternalError(null);

    api
      .get("/analytics/top-teams", { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isObjectArray(res.data)) {
          setInternalError("Unable to load data. Please try again.");
          return;
        }
        setInternalTeams(res.data);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setInternalError(getApiErrorMessage(err, "Top teams"));
      })
      .finally(() => {
        if (active) setInternalLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [isControlled, reloadKey]);

  const teams = isControlled ? (Array.isArray(data) ? data : []) : internalTeams;
  const loading = isControlled ? Boolean(controlledLoading) : internalLoading;
  const error = isControlled ? controlledError : internalError;
  const handleRetry = isControlled
    ? controlledRetry
    : () => setReloadKey((prev) => prev + 1);

  const maxWins = teams.reduce((max, item) => {
    if (
      typeof item?.wins === "number" &&
      Number.isFinite(item.wins) &&
      item.wins > max
    ) {
      return item.wins;
    }
    return max;
  }, 0);

  return (
    <Card as="section" aria-labelledby={headingId} padding="md" className="flex flex-col gap-5">
      <SectionHeader
        id={headingId}
        title={heading}
        description="Ranked by all-time match wins"
        actions={<Badge variant="neutral">All-Time</Badge>}
      />

      {loading && (
        <LoadingSkeleton variant="table" rows={5} label="Loading top teams..." />
      )}

      {!loading && error && (
        <ErrorBanner message={error} onRetry={handleRetry} />
      )}

      {!loading && !error && teams.length === 0 && (
        <EmptyState title="No team statistics available." />
      )}

      {!loading && !error && teams.length > 0 && (
        <ResponsiveTable label={`${heading} table`}>
          <table className="w-full min-w-[260px] border-collapse text-sm">
            <thead>
              <tr className="border-b border-border-subtle bg-surface-low text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
                <th scope="col" className="w-10 px-3 py-2.5 text-left">#</th>
                <th scope="col" className="px-3 py-2.5 text-left">Team</th>
                <th scope="col" className="px-3 py-2.5 text-right">Wins</th>
              </tr>
            </thead>

            <tbody className="divide-y divide-border-subtle">
              {teams.map((team, index) => {
                const hasTeamName =
                  typeof team.team === "string" && team.team.trim().length > 0;
                const ratio =
                  maxWins > 0 &&
                  typeof team.wins === "number" &&
                  Number.isFinite(team.wins) &&
                  team.wins > 0
                    ? Math.min(100, (team.wins / maxWins) * 100)
                    : 0;

                return (
                  <tr
                    key={`${team.team ?? "unknown"}-${index}`}
                    className="transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-low"
                  >
                    <td className="px-3 py-3 font-mono text-xs font-semibold tabular-nums text-muted">
                      {String(index + 1).padStart(2, "0")}
                    </td>
                    <td className="px-3 py-3">
                      <div className="flex min-w-0 flex-col gap-1.5">
                        <div className="flex min-w-0 items-center gap-2.5">
                          <TeamBadge teamName={team.team} size="sm" />
                          {hasTeamName ? (
                            <Link
                              to={`/teams/${encodeURIComponent(team.team)}`}
                              className="truncate font-semibold text-on-surface transition-colors duration-[var(--ciq-duration-state)] hover:text-primary hover:underline"
                            >
                              {formatStat(team.team)}
                            </Link>
                          ) : (
                            <span className="truncate font-semibold text-on-surface">
                              {formatStat(team.team)}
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
                      {formatNumber(team.wins)}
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

export default TopTeamsTable;
