import { useState } from "react";
import { Card, EmptyState, LoadingSkeleton, SectionHeader, StatCard } from "../ui";
import ErrorBanner from "../ErrorBanner";
import CareerProgressionChart from "./CareerProgressionChart";
import PlayerRecentInningsCard from "./PlayerRecentInningsCard";
import { PlayerOpponentsCard, PlayerSeasonStatsCard, PlayerVenuesCard } from "./PlayerSplitTables";
import { usePlayerAnalyticsSection } from "../../hooks/usePlayerAnalyticsSection";
import { buildCareerProgression } from "../../utils/playerProgression";
import { formatNumber, formatStat } from "../../utils/errors";

const validRunRows = (rows) => rows.every((row) => typeof row.runs === "number" || row.runs === null);

function Snapshot({ title, section, retry, rows }) {
  return <Card as="section" padding="md" className="flex flex-col gap-3">
    <SectionHeader title={`${title} Snapshot`} />
    {section.loading ? <LoadingSkeleton variant="block" label={`Loading ${title.toLowerCase()} overview...`} />
      : section.error ? <ErrorBanner message={section.error} onRetry={retry} />
      : <dl className="divide-y divide-border-subtle">{rows.map(([label, value, type]) => <div key={label} className="flex justify-between gap-3 py-2 text-sm"><dt className="text-on-surface-variant">{label}</dt><dd className="font-mono text-on-surface">{type === "number" ? formatNumber(value) : formatStat(value)}</dd></div>)}</dl>}
  </Card>;
}

function HistorySplits({ base }) {
  const [opponents, retryOpponents] = usePlayerAnalyticsSection(`${base}/opponents`, "Opponent statistics", { array: true, validate: validRunRows });
  const [venues, retryVenues] = usePlayerAnalyticsSection(`${base}/venues`, "Venue statistics", { array: true, validate: validRunRows });
  return <div className="grid min-w-0 items-start gap-6 xl:grid-cols-2"><PlayerOpponentsCard section={opponents} onRetry={retryOpponents} /><PlayerVenuesCard section={venues} onRetry={retryVenues} /></div>;
}

export default function PlayerOverview({ base, batting, bowling, fielding, retryBowling, retryFielding }) {
  const [seasons, retrySeasons] = usePlayerAnalyticsSection(`${base}/season-stats`, "Season statistics", { array: true, validate: validRunRows });
  const [recent, retryRecent] = usePlayerAnalyticsSection(`${base}/recent-innings`, "Recent innings", { array: true, validate: validRunRows });
  const [progressionRows, retryProgression] = usePlayerAnalyticsSection(`${base}/career-progression`, "Career progression", { array: true, validate: validRunRows });
  const [showSplits, setShowSplits] = useState(false);
  const player = batting.data;
  const progression = { ...progressionRows, data: buildCareerProgression(progressionRows.data) };
  const hasBatting = player.innings > 0;
  const highScore = player.highest_score === null ? null : `${formatNumber(player.highest_score)}${player.highest_score_not_out ? "*" : ""}`;
  return <div className="flex min-w-0 flex-col gap-6">
    <section aria-label="Career KPI grid" className="min-w-0">
      <SectionHeader title="Career Batting Summary" description="Regular IPL innings" />
      <div className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <StatCard label="Runs" value={player.runs} /><StatCard label="Batting Average" value={player.average} format="stat" />
        <StatCard label="Strike Rate" value={player.strike_rate} format="stat" /><StatCard label="Highest Score" value={highScore} format="stat" />
        <StatCard label="Fours" value={player.fours} /><StatCard label="Sixes" value={player.sixes} />
      </div>
    </section>
    <div className="grid min-w-0 gap-4 lg:grid-cols-3">
      <Snapshot title="Batting" section={batting} rows={[["Innings", player.innings, "number"], ["Not outs", player.not_outs, "number"], ["Balls faced", player.balls_faced, "number"], ["Boundary ball %", player.boundary_percentage === null ? null : `${player.boundary_percentage}%`]]} />
      <Snapshot title="Bowling" section={bowling} retry={retryBowling} rows={[["Wickets", bowling.data?.wickets, "number"], ["Overs", bowling.data?.overs], ["Economy", bowling.data?.economy], ["Best bowling", bowling.data?.best_bowling]]} />
      <Snapshot title="Fielding" section={fielding} retry={retryFielding} rows={[["Total involvements", fielding.data?.involvements_total, "number"], ["Catches", fielding.data?.catches_total, "number"], ["Stumpings", fielding.data?.stumpings_total, "number"], ["Run-out involvements", fielding.data?.run_outs_total, "number"]]} />
    </div>
    <Card as="section" padding="md" data-testid="career-milestones-section">
      <SectionHeader title="Career Milestones" description="Half-centuries count scores of 50–99" />
      {hasBatting ? <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-4"><StatCard label="Centuries" value={player.hundreds} variant="low" /><StatCard label="Half-centuries (50–99)" value={player.fifties} variant="low" /><StatCard label="Ducks" value={player.ducks} variant="low" /><StatCard label="Scores 30–49" value={player.thirties} variant="low" /></div> : <EmptyState title="No recorded batting innings." className="mt-4" />}
    </Card>
    <CareerProgressionChart section={progression} onRetry={retryProgression} />
    <div className="grid min-w-0 items-start gap-6 xl:grid-cols-2"><PlayerSeasonStatsCard section={seasons} onRetry={retrySeasons} /><PlayerRecentInningsCard section={recent} onRetry={retryRecent} /></div>
    <Card as="section" padding="md" variant="low"><SectionHeader title="Statistical Context" /><p className="mt-2 text-sm text-on-surface-variant">Statistics reflect the available historical IPL dataset. Super Overs are excluded from regular player aggregates. Matches count squad listings, not verified official appearances. Fielding totals count involvements, not unique dismissals. Undefined ratios appear as an en dash (–).</p></Card>
    <details className="min-w-0 rounded-lg border border-border-subtle bg-surface p-4 sm:p-6" data-testid="batting-breakdown-section">
      <summary className="cursor-pointer font-display text-base font-bold text-on-surface focus-visible:outline-2 focus-visible:outline-focus-ring">Batting Breakdown</summary>
      <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatCard label="Dot Balls" value={player.dot_balls} variant="low" />
        <StatCard label="Singles" value={player.singles} variant="low" />
        <StatCard label="Doubles" value={player.doubles} variant="low" />
        <StatCard label="Triples" value={player.triples} variant="low" />
        <StatCard label="Boundary ball %" value={player.boundary_percentage} format="stat" suffix="%" variant="low" />
        <StatCard label="Balls / Boundary" value={player.balls_per_boundary} format="stat" variant="low" />
      </div>
    </details>
    <div className="min-w-0"><button type="button" onClick={() => setShowSplits((value) => !value)} aria-expanded={showSplits} className="rounded-control border border-border-subtle px-4 py-2 text-sm font-semibold text-primary focus-visible:outline-2 focus-visible:outline-focus-ring">{showSplits ? "Hide" : "Show"} opponent and venue statistics</button>{showSplits && <div className="mt-4"><HistorySplits base={base} /></div>}</div>
  </div>;
}
