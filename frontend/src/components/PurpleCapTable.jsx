import { useEffect, useId, useState } from "react";
import { Award } from "lucide-react";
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

function PurpleCapTable() {
  const headingId = useId();
  const [players, setPlayers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setPlayers([]);
    setLoading(true);
    setError(null);

    api
      .get("/analytics/purple-cap", { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isObjectArray(res.data)) {
          setError("Unable to load data. Please try again.");
          return;
        }
        setPlayers(res.data);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setError(getApiErrorMessage(err, "Purple Cap leaderboard"));
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [reloadKey]);

  return (
    <Card
      as="section"
      aria-labelledby={headingId}
      padding="md"
      className="flex flex-col gap-5 border-t-[3px] border-t-cap-purple"
    >
      <SectionHeader
        id={headingId}
        title="Purple Cap"
        description="All-time cumulative wicket-taking leaders"
        actions={
          <Badge variant="purple">
            <Award size={12} aria-hidden="true" />
            <span>All-Time Wickets</span>
          </Badge>
        }
      />

      {loading && (
        <LoadingSkeleton variant="table" rows={5} label="Loading Purple Cap leaderboard..." />
      )}

      {!loading && error && (
        <ErrorBanner
          message={error}
          onRetry={() => setReloadKey((prev) => prev + 1)}
        />
      )}

      {!loading && !error && players.length === 0 && (
        <EmptyState title="No Purple Cap data available." />
      )}

      {!loading && !error && players.length > 0 && (
        <ResponsiveTable label="Purple Cap table">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-border-subtle bg-surface-low text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
                <th scope="col" className="w-8 px-2 py-2.5 text-left sm:w-10 sm:px-3">
                  #
                </th>
                <th scope="col" className="px-2 py-2.5 text-left sm:px-3">
                  Bowler
                </th>
                <th
                  scope="col"
                  className="whitespace-nowrap px-2 py-2.5 text-right sm:px-3"
                >
                  Wickets
                </th>
              </tr>
            </thead>

            <tbody className="divide-y divide-border-subtle">
              {players.map((player, index) => {
                const hasPlayerId =
                  player.player_id !== null &&
                  player.player_id !== undefined &&
                  String(player.player_id).trim() !== "";

                return (
                  <tr
                    key={getPlayerRowKey(player.player_id, player.bowler, index)}
                    className="transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-low"
                  >
                    <td className="px-2 py-2.5 font-mono text-xs font-semibold tabular-nums text-muted sm:px-3 sm:py-3">
                      {String(index + 1).padStart(2, "0")}
                    </td>
                    <td className="px-2 py-2.5 sm:px-3 sm:py-3">
                      <div className="flex min-w-0 items-center gap-2 sm:gap-2.5">
                        <PlayerAvatar name={player.bowler} size="sm" decorative />
                        {hasPlayerId ? (
                          <Link
                            to={`/players/${encodeURIComponent(String(player.player_id))}`}
                            className="break-words font-semibold text-on-surface transition-colors duration-[var(--ciq-duration-state)] hover:text-cap-purple hover:underline"
                          >
                            {formatStat(player.bowler)}
                          </Link>
                        ) : (
                          <span className="break-words font-semibold text-on-surface">
                            {formatStat(player.bowler)}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="whitespace-nowrap px-2 py-2.5 text-right font-mono font-bold tabular-nums text-cap-purple sm:px-3 sm:py-3">
                      {formatNumber(player.wickets)}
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

export default PurpleCapTable;
