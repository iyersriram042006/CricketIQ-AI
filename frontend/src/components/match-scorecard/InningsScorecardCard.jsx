import { useId } from "react";
import { Link } from "react-router-dom";
import {
  Badge,
  Card,
  EmptyState,
  PlayerAvatar,
  ResponsiveTable,
  SectionHeader,
  TeamBadge,
} from "../ui";
import {
  formatNumber,
  formatStat,
  getPlayerRowKey,
} from "../../utils/errors";
import {
  hasStablePlayerId,
  isNonDismissalKind,
} from "../../utils/matchFormat";

function PlayerCell({ name, playerId, showAvatar = false, linkHoverClass = "hover:text-primary" }) {
  const displayName = formatStat(name);
  const canLink = hasStablePlayerId(playerId);

  return (
    <div className="flex min-w-0 items-center gap-2 sm:gap-2.5">
      {showAvatar && <PlayerAvatar name={name} size="sm" decorative />}
      {canLink ? (
        <Link
          to={`/players/${encodeURIComponent(String(playerId))}`}
          className={`break-words font-semibold text-on-surface transition-colors duration-[var(--ciq-duration-state)] hover:underline ${linkHoverClass}`}
        >
          {displayName}
        </Link>
      ) : (
        <span className="break-words font-semibold text-on-surface">
          {displayName}
        </span>
      )}
    </div>
  );
}

function InningsScorecardCard({ inning, batting, wickets }) {
  const battingHeadingId = useId();
  const wicketsHeadingId = useId();
  const isSuperOver = inning.super_over === true;
  const inningTitle = `${formatStat(inning.batting_team)}${isSuperOver ? " (Super Over)" : ""}`;
  const inningLabel = `Innings ${formatNumber(inning.innings_number)} ${inningTitle}`;

  return (
    <Card
      as="article"
      id={`inning-${inning.innings_number}`}
      padding="md"
      className="flex scroll-mt-24 flex-col gap-6"
    >
      <div className="flex flex-col gap-3 border-b border-border-subtle pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex min-w-0 items-center gap-3">
          <TeamBadge teamName={inning.batting_team} size="md" />
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="neutral">
                Innings {formatNumber(inning.innings_number)}
              </Badge>
              {isSuperOver && (
                <Badge variant="primary">Super Over</Badge>
              )}
            </div>
            <h2 className="mt-1 font-display text-xl font-extrabold tracking-tight text-on-surface sm:text-2xl">
              {inningTitle}
            </h2>
          </div>
        </div>

        <p className="shrink-0 font-mono text-lg font-bold tabular-nums text-on-surface sm:text-right sm:text-xl">
          {formatNumber(inning.runs)}/{formatNumber(inning.wickets)} ({formatStat(inning.overs)} overs)
        </p>
      </div>

      <section aria-labelledby={battingHeadingId} className="flex min-w-0 flex-col gap-3">
        <SectionHeader id={battingHeadingId} title="Batting" />

        {batting.length === 0 ? (
          <EmptyState title="No batting records available." />
        ) : (
          <ResponsiveTable label={`Batting scorecard for ${inningLabel}`}>
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="border-b border-border-subtle bg-surface-low text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
                  <th scope="col" className="px-2 py-2.5 text-left sm:px-3">
                    Batter
                  </th>
                  <th
                    scope="col"
                    className="whitespace-nowrap px-2 py-2.5 text-right sm:px-3"
                  >
                    Runs
                  </th>
                  <th
                    scope="col"
                    className="whitespace-nowrap px-2 py-2.5 text-right sm:px-3"
                  >
                    Balls
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {batting.map((player, index) => (
                  <tr
                    key={`${inning.innings_number}-${getPlayerRowKey(player.player_id, player.batter, index)}`}
                    className="transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-low"
                  >
                    <td className="px-2 py-2.5 sm:px-3">
                      <PlayerCell
                        name={player.batter}
                        playerId={player.player_id}
                        showAvatar
                      />
                    </td>
                    <td className="whitespace-nowrap px-2 py-2.5 text-right font-mono font-bold tabular-nums text-on-surface sm:px-3">
                      {formatNumber(player.runs)}
                    </td>
                    <td className="whitespace-nowrap px-2 py-2.5 text-right font-mono tabular-nums text-on-surface-variant sm:px-3">
                      {formatNumber(player.balls)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ResponsiveTable>
        )}
      </section>

      <section aria-labelledby={wicketsHeadingId} className="flex min-w-0 flex-col gap-3">
        <SectionHeader id={wicketsHeadingId} title="Wickets" />

        {wickets.length === 0 ? (
          <EmptyState title="No wickets fell." />
        ) : (
          <ResponsiveTable label={`Wickets for ${inningLabel}`}>
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="border-b border-border-subtle bg-surface-low text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
                  <th scope="col" className="px-2 py-2.5 text-left sm:px-3">
                    Batter Out
                  </th>
                  <th scope="col" className="px-2 py-2.5 text-left sm:px-3">
                    Bowler
                  </th>
                  <th scope="col" className="px-2 py-2.5 text-left sm:px-3">
                    Dismissal
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {wickets.map((wicket, index) => {
                  const nonDismissal = isNonDismissalKind(wicket.kind_of_wicket);

                  return (
                    <tr
                      key={`${inning.innings_number}-${getPlayerRowKey(wicket.batter_out_id, wicket.batter_out, index)}-${index}`}
                      className="transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-low"
                    >
                      <td className="px-2 py-2.5 sm:px-3">
                        <PlayerCell
                          name={wicket.batter_out}
                          playerId={wicket.batter_out_id}
                        />
                      </td>
                      <td className="px-2 py-2.5 sm:px-3">
                        <PlayerCell
                          name={wicket.bowler}
                          playerId={wicket.bowler_id}
                          linkHoverClass="hover:text-secondary"
                        />
                      </td>
                      <td className="px-2 py-2.5 text-left sm:whitespace-nowrap sm:px-3">
                        {nonDismissal ? (
                          <Badge variant="neutral">
                            {formatStat(wicket.kind_of_wicket)}
                            <span className="sr-only"> (not counted as a dismissal)</span>
                          </Badge>
                        ) : (
                          <span className="text-on-surface-variant">
                            {formatStat(wicket.kind_of_wicket)}
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </ResponsiveTable>
        )}
      </section>
    </Card>
  );
}

export default InningsScorecardCard;
