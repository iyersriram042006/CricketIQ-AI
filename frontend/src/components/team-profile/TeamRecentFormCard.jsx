import { Link } from "react-router-dom";
import ErrorBanner from "../ErrorBanner";
import {
  Badge,
  Card,
  EmptyState,
  LoadingSkeleton,
  SectionHeader,
  TeamBadge,
} from "../ui";
import { MISSING_VALUE, formatStat } from "../../utils/errors";

function getResultMeta(result) {
  if (result === "W") {
    return { code: "W", word: "Win", variant: "success" };
  }
  if (result === "L") {
    return { code: "L", word: "Loss", variant: "error" };
  }
  if (result === "NR") {
    return { code: "NR", word: "No Result", variant: "neutral" };
  }
  return { code: MISSING_VALUE, word: "Unknown result", variant: "neutral" };
}

function TeamRecentFormCard({ section, onRetry }) {
  return (
    <Card as="section" padding="md" className="flex flex-col gap-4">
      <SectionHeader
        title="Recent Form"
        description="Most recent matches returned in backend order"
      />

      {section.loading && (
        <LoadingSkeleton variant="line" lines={3} label="Loading recent form..." />
      )}

      {!section.loading && section.error && (
        <ErrorBanner message={section.error} onRetry={onRetry} />
      )}

      {!section.loading && !section.error && section.data.length === 0 && (
        <EmptyState title="No recent matches found." />
      )}

      {!section.loading && !section.error && section.data.length > 0 && (
        <ul aria-label="Recent form" className="grid list-none grid-cols-1 gap-3 p-0 sm:grid-cols-2 lg:grid-cols-5">
          {section.data.map((match, index) => {
            const meta = getResultMeta(match.result);
            const hasOpponent =
              typeof match.opponent === "string" && match.opponent.trim().length > 0;
            const seasonText = formatStat(match.season);
            const accessibleLabel = hasOpponent
              ? `${meta.word} vs ${match.opponent}, season ${seasonText}`
              : `${meta.word}, season ${seasonText}`;

            return (
              <li
                key={`${match.season ?? "unknown"}-${match.opponent ?? "unknown"}-${index}`}
                aria-label={accessibleLabel}
                className="flex min-w-0 flex-col gap-2.5 rounded-lg border border-border-subtle bg-surface-low p-3.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <Badge variant={meta.variant} aria-hidden="true">
                    {meta.code}
                  </Badge>
                  <span className="font-mono text-xs tabular-nums text-muted">
                    {seasonText}
                  </span>
                </div>

                <div className="flex min-w-0 items-center gap-2">
                  {hasOpponent ? (
                    <>
                      <TeamBadge teamName={match.opponent} size="xs" />
                      <Link
                        to={`/teams/${encodeURIComponent(match.opponent)}`}
                        className="truncate text-sm font-medium text-on-surface transition-colors duration-[var(--ciq-duration-state)] hover:text-primary hover:underline"
                      >
                        {match.opponent}
                      </Link>
                    </>
                  ) : (
                    <span className="text-sm text-muted">{MISSING_VALUE}</span>
                  )}
                </div>

                <span className="text-[11px] font-medium uppercase tracking-wider text-muted">
                  {meta.word}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

export default TeamRecentFormCard;
