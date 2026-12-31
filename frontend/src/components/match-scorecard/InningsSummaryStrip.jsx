import { Badge, Card, SectionHeader, TeamBadge } from "../ui";
import { formatNumber, formatStat } from "../../utils/errors";

function InningsSummaryStrip({ innings }) {
  if (!innings.length) {
    return null;
  }

  const hasSuperOver = innings.some((inning) => inning.super_over === true);

  return (
    <Card as="section" padding="md" className="flex flex-col gap-4">
      <SectionHeader
        title="Innings Summary"
        description={
          hasSuperOver
            ? "Jump to any recorded innings or Super Over below"
            : "Jump to any recorded innings below"
        }
      />

      <ul
        aria-label="Innings summary"
        className="grid list-none grid-cols-1 gap-3 p-0 sm:grid-cols-2 xl:grid-cols-4"
      >
        {innings.map((inning) => {
          const isSuperOver = inning.super_over === true;

          return (
            <li key={inning.innings_number} className="min-w-0">
              <a
                href={`#inning-${inning.innings_number}`}
                className="flex h-full min-w-0 flex-col gap-2.5 rounded-lg border border-border-subtle bg-surface-low p-3.5 transition-colors duration-[var(--ciq-duration-state)] hover:border-primary/50 hover:bg-surface-container"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-muted">
                    Innings {formatNumber(inning.innings_number)}
                  </span>
                  {isSuperOver && (
                    <Badge variant="primary">SO</Badge>
                  )}
                </div>

                <div className="flex min-w-0 items-center gap-2">
                  <TeamBadge teamName={inning.batting_team} size="xs" />
                  <span className="truncate text-sm font-semibold text-on-surface">
                    {formatStat(inning.batting_team)}
                  </span>
                </div>

                <div className="mt-auto flex items-baseline justify-between gap-2 font-mono tabular-nums">
                  <span className="text-lg font-bold text-on-surface">
                    {formatNumber(inning.runs)}/{formatNumber(inning.wickets)}
                  </span>
                  <span className="text-xs text-muted">
                    {formatStat(inning.overs)} ov
                  </span>
                </div>
              </a>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

export default InningsSummaryStrip;
