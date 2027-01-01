import { ArrowLeft } from "lucide-react";
import { Link } from "react-router-dom";
import { Card, PlayerAvatar } from "../ui";
import { formatNumber, formatStat } from "../../utils/errors";

function Availability({ label, section, active }) {
  const status = section.loading ? "Loading" : section.error ? "Unavailable" : active ? "Recorded" : "No recorded activity";
  return <span className="rounded-full border border-border-subtle bg-surface-low px-3 py-1 text-xs text-on-surface-variant">{label} · {status}</span>;
}

function PlayerProfileHeader({ batting, bowling, fielding, playerId }) {
  const player = batting.data;
  const displayName = formatStat(player?.player_name);
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-4 gap-y-2 text-sm">
        <Link to="/players" className="inline-flex min-h-11 items-center gap-1.5 rounded-full border border-border-subtle bg-surface px-3.5 py-1.5 text-xs font-semibold text-on-surface hover:bg-surface-low sm:min-h-9">
          <ArrowLeft size={14} aria-hidden="true" />Back to Players
        </Link>
        <nav aria-label="Breadcrumb" className="min-w-0 max-w-full">
          <ol className="flex min-w-0 list-none flex-wrap items-center gap-x-1.5 gap-y-1 p-0 font-mono text-xs text-muted">
            <li><Link to="/" className="inline-flex min-h-6 items-center hover:underline">Dashboard</Link></li><li aria-hidden="true">/</li>
            <li><Link to="/players" className="inline-flex min-h-6 items-center hover:underline">Players</Link></li><li aria-hidden="true">/</li>
            <li aria-current="page" className="min-w-0 break-words text-on-surface">{displayName}</li>
          </ol>
        </nav>
      </div>
      <h1 className="sr-only">Player Profile</h1>
      <Card as="section" padding="lg" className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex min-w-0 items-center gap-4">
          <PlayerAvatar name={player?.player_name} size="xl" decorative />
          <div className="min-w-0">
            <p className="text-xs font-semibold uppercase tracking-wider text-primary">IPL career profile</p>
            <h2 className="break-words font-display text-2xl font-extrabold tracking-tight text-on-surface sm:text-3xl">{displayName}</h2>
            <p className="font-mono text-xs text-muted">Player ID: {formatStat(player?.player_id ?? playerId)}</p>
          </div>
        </div>
        <div className="flex min-w-0 flex-col gap-3">
          <p className="rounded-lg border border-border-subtle bg-surface-low px-4 py-2 text-sm text-on-surface-variant">Squad-listed matches <strong className="ml-2 font-mono text-xl text-on-surface">{formatNumber(player?.matches)}</strong></p>
          <div className="flex flex-wrap gap-2" role="group" aria-label="Recorded activity">
            <Availability label="Batting" section={batting} active={player?.innings > 0} />
            <Availability label="Bowling" section={bowling} active={bowling.data?.matches_bowled > 0} />
            <Availability label="Fielding" section={fielding} active={fielding.data?.involvements_total > 0} />
          </div>
        </div>
      </Card>
    </div>
  );
}

export default PlayerProfileHeader;
