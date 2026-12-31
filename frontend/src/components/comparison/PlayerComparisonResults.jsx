import { useId } from "react";
import { Link } from "react-router-dom";
import {
  Card,
  PlayerAvatar,
  ResponsiveTable,
  SectionHeader,
} from "../ui";
import { computeBarPercent } from "../../utils/comparison";
import {
  formatNumber,
  formatStat,
  getPlayerRowKey,
} from "../../utils/errors";

const METRICS = [
  { key: "runs", label: "Runs", format: "number" },
  { key: "balls_faced", label: "Balls Faced", format: "number" },
  { key: "fours", label: "Fours", format: "number" },
  { key: "sixes", label: "Sixes", format: "number" },
  { key: "strike_rate", label: "Strike Rate", format: "stat" },
];

function formatMetricValue(value, format) {
  return format === "number" ? formatNumber(value) : formatStat(value);
}

function hasPlayerId(playerId) {
  return (
    playerId !== null &&
    playerId !== undefined &&
    String(playerId).trim().length > 0
  );
}

function PlayerComparisonResults({ players }) {
  const barsHeadingId = useId();
  const tableHeadingId = useId();
  const canMirror = players.length === 2;
  const first = canMirror ? players[0] : null;
  const second = canMirror ? players[1] : null;

  return (
    <div className="flex min-w-0 flex-col gap-6">
      {canMirror && (
        <Card
          as="section"
          aria-labelledby={barsHeadingId}
          padding="md"
          className="flex flex-col gap-5"
        >
          <SectionHeader
            id={barsHeadingId}
            title="Side-by-Side Metrics"
            description="Independent scale per metric. No overall rating or winner is calculated."
            actions={
              <div className="flex flex-wrap items-center gap-3 text-xs font-semibold text-on-surface">
                <span className="inline-flex items-center gap-1.5">
                  <span
                    aria-hidden="true"
                    className="h-2.5 w-2.5 rounded-full"
                    style={{ backgroundColor: "var(--ciq-chart-1)" }}
                  />
                  <PlayerAvatar name={first.player_name} size="xs" decorative />
                  <span>{formatStat(first.player_name)}</span>
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span
                    aria-hidden="true"
                    className="h-2.5 w-2.5 rounded-full"
                    style={{ backgroundColor: "var(--ciq-chart-2)" }}
                  />
                  <PlayerAvatar name={second.player_name} size="xs" decorative />
                  <span>{formatStat(second.player_name)}</span>
                </span>
              </div>
            }
          />

          <ul
            aria-label="Metric comparison bars"
            className="flex list-none flex-col gap-4 p-0"
          >
            {METRICS.map((metric) => {
              const val1 = first[metric.key];
              const val2 = second[metric.key];
              const num1 = typeof val1 === "number" && Number.isFinite(val1) && val1 > 0 ? val1 : 0;
              const num2 = typeof val2 === "number" && Number.isFinite(val2) && val2 > 0 ? val2 : 0;
              const maxVal = Math.max(num1, num2);
              const pct1 = computeBarPercent(val1, maxVal);
              const pct2 = computeBarPercent(val2, maxVal);

              return (
                <li
                  key={metric.key}
                  className="grid grid-cols-1 items-center gap-2 rounded-lg border border-border-subtle bg-surface-low p-3 sm:grid-cols-[1fr_116px_1fr] sm:gap-3"
                >
                  <div className="flex min-w-0 items-center gap-2 sm:flex-row-reverse">
                    <span className="w-16 shrink-0 font-mono text-sm font-bold tabular-nums text-on-surface sm:text-right">
                      {formatMetricValue(val1, metric.format)}
                    </span>
                    <div
                      aria-hidden="true"
                      className="flex h-2.5 flex-1 justify-end overflow-hidden rounded-full bg-surface-container"
                    >
                      <div
                        className="h-full rounded-full transition-[width] duration-[var(--ciq-duration-surface)]"
                        style={{
                          width: `${pct1}%`,
                          backgroundColor: "var(--ciq-chart-1)",
                        }}
                      />
                    </div>
                  </div>

                  <p className="order-first text-left text-[11px] font-semibold uppercase tracking-wider text-muted sm:order-none sm:text-center">
                    {metric.label}
                  </p>

                  <div className="flex min-w-0 items-center gap-2">
                    <div
                      aria-hidden="true"
                      className="flex h-2.5 flex-1 justify-start overflow-hidden rounded-full bg-surface-container"
                    >
                      <div
                        className="h-full rounded-full transition-[width] duration-[var(--ciq-duration-surface)]"
                        style={{
                          width: `${pct2}%`,
                          backgroundColor: "var(--ciq-chart-2)",
                        }}
                      />
                    </div>
                    <span className="w-16 shrink-0 text-right font-mono text-sm font-bold tabular-nums text-on-surface sm:text-left">
                      {formatMetricValue(val2, metric.format)}
                    </span>
                  </div>
                </li>
              );
            })}
          </ul>
        </Card>
      )}

      <Card
        as="section"
        aria-labelledby={tableHeadingId}
        padding="md"
        className="flex flex-col gap-4"
      >
        <SectionHeader
          id={tableHeadingId}
          title="Detailed Batting Comparison"
          description="Ordered exactly as returned by the comparison endpoint"
        />

        <ResponsiveTable label="Player comparison table">
          <table className="w-full min-w-[460px] border-collapse text-sm">
            <thead>
              <tr className="border-b border-border-subtle bg-surface-low text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
                <th scope="col" className="px-3 py-2.5 text-left">
                  Player
                </th>
                <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-right">
                  Runs
                </th>
                <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-right">
                  Balls
                </th>
                <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-right">
                  4s
                </th>
                <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-right">
                  6s
                </th>
                <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-right">
                  SR
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle">
              {players.map((player, index) => {
                const canLink = hasPlayerId(player.player_id);

                return (
                  <tr
                    key={`${getPlayerRowKey(player.player_id, player.player_name, index)}-${index}`}
                    className="transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-low"
                  >
                    <td className="px-3 py-3">
                      <div className="flex min-w-0 items-center gap-2.5">
                        <PlayerAvatar name={player.player_name} size="sm" decorative />
                        {canLink ? (
                          <Link
                            to={`/players/${encodeURIComponent(String(player.player_id))}`}
                            className="break-words font-semibold text-on-surface transition-colors duration-[var(--ciq-duration-state)] hover:text-primary hover:underline"
                          >
                            {formatStat(player.player_name)}
                          </Link>
                        ) : (
                          <span className="break-words font-semibold text-on-surface">
                            {formatStat(player.player_name)}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="whitespace-nowrap px-3 py-3 text-right font-mono font-bold tabular-nums text-on-surface">
                      {formatNumber(player.runs)}
                    </td>
                    <td className="whitespace-nowrap px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                      {formatNumber(player.balls_faced)}
                    </td>
                    <td className="whitespace-nowrap px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                      {formatNumber(player.fours)}
                    </td>
                    <td className="whitespace-nowrap px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                      {formatNumber(player.sixes)}
                    </td>
                    <td className="whitespace-nowrap px-3 py-3 text-right font-mono tabular-nums text-on-surface-variant">
                      {formatStat(player.strike_rate)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ResponsiveTable>
      </Card>
    </div>
  );
}

export default PlayerComparisonResults;
