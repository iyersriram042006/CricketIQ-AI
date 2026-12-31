import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import {
  Badge,
  Card,
  EmptyState,
  LoadingSkeleton,
  PlayerAvatar,
} from "../ui";
import { formatNumber, formatStat } from "../../utils/errors";

function FeaturedLeaderCard({
  eyebrow,
  accent = "primary",
  playerId,
  name,
  headlineValue,
  headlineLabel,
  stats = [],
  loading = false,
  error = null,
  onRetry = null,
  emptyTitle = "No leader data available.",
}) {
  const hasLeader = !loading && !error && name !== null && name !== undefined;
  const hasPlayerId =
    playerId !== null && playerId !== undefined && playerId !== "";
  const profilePath = hasPlayerId
    ? `/players/${encodeURIComponent(String(playerId))}`
    : null;

  const eyebrowColor = accent === "secondary" ? "text-secondary" : "text-primary";
  const badgeVariant = accent === "secondary" ? "secondary" : "primary";

  return (
    <Card as="article" padding="md" className="flex h-full flex-col justify-between gap-4">
      {loading && (
        <LoadingSkeleton variant="card" label={`Loading ${eyebrow.toLowerCase()}...`} />
      )}

      {!loading && error && (
        <div className="flex flex-col gap-3 rounded-lg border border-error/40 bg-error-container/60 p-4 text-on-error-container">
          <p className="text-xs font-semibold uppercase tracking-wider">
            {eyebrow}
          </p>
          <p className="text-sm font-medium">
            Featured leader unavailable.
          </p>
          {onRetry && (
            <div>
              <button
                type="button"
                onClick={onRetry}
                className="inline-flex min-h-11 items-center rounded-control bg-primary px-3.5 py-1.5 text-xs font-semibold text-on-primary transition-colors duration-[var(--ciq-duration-state)] hover:bg-primary-container hover:text-on-primary-container sm:min-h-9"
              >
                Retry leader
              </button>
            </div>
          )}
        </div>
      )}

      {!loading && !error && !hasLeader && (
        <EmptyState title={emptyTitle} />
      )}

      {hasLeader && (
        <>
          <div className="flex min-w-0 items-start justify-between gap-3">
            <div className="flex min-w-0 items-center gap-3.5 sm:gap-4">
              <PlayerAvatar name={name} size="xl" decorative />
              <div className="min-w-0">
                <p className={`text-xs font-semibold uppercase tracking-wider ${eyebrowColor}`}>
                  {eyebrow}
                </p>
                {profilePath ? (
                  <Link
                    to={profilePath}
                    className="mt-1 block truncate font-display text-xl font-extrabold tracking-tight text-on-surface transition-colors duration-[var(--ciq-duration-state)] hover:text-primary hover:underline sm:text-2xl"
                  >
                    {formatStat(name)}
                  </Link>
                ) : (
                  <h3 className="mt-1 truncate font-display text-xl font-extrabold tracking-tight text-on-surface sm:text-2xl">
                    {formatStat(name)}
                  </h3>
                )}
              </div>
            </div>
            <Badge variant={badgeVariant} className="shrink-0">
              All-Time
            </Badge>
          </div>

          <div className="flex flex-wrap items-baseline gap-2.5 border-y border-border-subtle py-3.5">
            <span className="font-mono text-3xl font-bold tabular-nums tracking-tight text-on-surface sm:text-4xl">
              {formatNumber(headlineValue)}
            </span>
            <span className="text-sm font-medium text-on-surface-variant">
              {headlineLabel}
            </span>
          </div>

          <div className="flex flex-wrap items-end justify-between gap-4">
            <dl className="flex flex-wrap gap-x-6 gap-y-2">
              {stats.map(({ label, value }) => (
                <div key={label} className="min-w-0">
                  <dt className="text-[11px] font-semibold uppercase tracking-wider text-muted">
                    {label}
                  </dt>
                  <dd className="mt-0.5 font-mono text-sm font-bold tabular-nums text-on-surface">
                    {value}
                  </dd>
                </div>
              ))}
            </dl>

            {profilePath && (
              <Link
                to={profilePath}
                className="inline-flex min-h-11 items-center gap-1 text-xs font-semibold text-primary transition-colors duration-[var(--ciq-duration-state)] hover:underline sm:min-h-7"
              >
                <span>View profile</span>
                <ArrowRight size={14} aria-hidden="true" />
              </Link>
            )}
          </div>
        </>
      )}
    </Card>
  );
}

export default FeaturedLeaderCard;
