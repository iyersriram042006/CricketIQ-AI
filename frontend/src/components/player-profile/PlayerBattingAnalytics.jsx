import { useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import { Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import ErrorBanner from "../ErrorBanner";
import { Card, EmptyState, LoadingSkeleton, ResponsiveTable, SectionHeader, StatCard } from "../ui";
import { usePlayerAnalyticsSection } from "../../hooks/usePlayerAnalyticsSection";
import { CHART_SERIES_COLORS, getChartAxisProps, getChartGridProps, getChartTooltipProps } from "../../utils/chartTheme";
import { formatNumber, formatStat } from "../../utils/errors";
import BattingInningsHistory from "./BattingInningsHistory";
import { positionBasisLabel } from "./positionLabels";
import { formatScore, seasonOrder, validDismissals, validInningsTypes, validOpponents, validPositions, validSeasons, validVenues } from "./battingContracts";

const metric = (value) => typeof value === "number" ? formatNumber(value) : formatStat(value);
const pct = (value) => value === null || value === undefined ? "–" : `${value}%`;
const splitURL = (base, name, includeShortened) => `${base}/batting/${name}?include_shortened=${includeShortened}`;

function DataSection({ title, description, section, retry, empty, children }) {
  return <Card as="section" padding="md" className="flex min-w-0 flex-col gap-4">
    <SectionHeader title={title} description={description} />
    {section.loading ? <LoadingSkeleton variant="block" label={`Loading ${title.toLowerCase()}...`} /> :
      section.error ? <ErrorBanner message={section.error} onRetry={retry} /> :
      empty ? <EmptyState title={`No ${title.toLowerCase()} available.`} /> : children}
  </Card>;
}

function Table({ label, columns, rows, keyFor }) {
  return <ResponsiveTable label={label}>
    <table className="w-full min-w-[600px] border-collapse text-sm">
      <thead><tr className="border-b border-border-subtle bg-surface-low text-xs uppercase tracking-wider text-on-surface-variant">
        {columns.map(([heading]) => <th key={heading} scope="col" className="px-3 py-2 text-left">{heading}</th>)}
      </tr></thead>
      <tbody className="divide-y divide-border-subtle">{rows.map((row, index) => <tr key={keyFor ? keyFor(row, index) : index} className="hover:bg-surface-low">
        {columns.map(([heading, render]) => <td key={heading} className="px-3 py-2.5 text-on-surface">{render(row)}</td>)}
      </tr>)}</tbody>
    </table>
  </ResponsiveTable>;
}

function SeasonSection({ section, retry }) {
  const rows = [...section.data].sort(seasonOrder);
  return <DataSection title="Season-Wise Batting Performance" description="Runs (left axis) and strike rate (right axis), in season order" section={section} retry={retry} empty={rows.length === 0}>
    <div role="img" aria-label={`Season batting chart showing runs on the left axis and strike rate on the right axis across ${rows.length} seasons`} className="min-w-0">
      <ResponsiveContainer width="100%" height={300} minWidth={0}>
        <ComposedChart data={rows} margin={{ top: 12, right: 14, left: 2, bottom: 8 }}>
          <CartesianGrid {...getChartGridProps()} />
          <XAxis dataKey="season" {...getChartAxisProps({ tickFormatter: (value) => value ?? "–" })} />
          <YAxis yAxisId="runs" {...getChartAxisProps({ width: 54, label: { value: "Runs", angle: -90, position: "insideLeft" } })} />
          <YAxis yAxisId="strike" orientation="right" {...getChartAxisProps({ width: 54, label: { value: "Strike rate", angle: 90, position: "insideRight" } })} />
          <Tooltip {...getChartTooltipProps({ formatter: (value, name) => [formatStat(value), name === "runs" ? "Runs" : "Strike rate"] })} />
          <Bar yAxisId="runs" dataKey="runs" fill={CHART_SERIES_COLORS[0]} isAnimationActive={false} maxBarSize={38} />
          <Line yAxisId="strike" type="linear" dataKey="strike_rate" stroke={CHART_SERIES_COLORS[1]} strokeWidth={2} isAnimationActive={false} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
    <Table label="Season batting statistics" rows={rows} keyFor={(row, index) => `${row.season ?? "unknown"}-${index}`} columns={[
      ["Season", (row) => formatStat(row.season)], ["Innings", (row) => metric(row.innings)], ["Runs", (row) => metric(row.runs)],
      ["Average", (row) => formatStat(row.average)], ["Strike rate", (row) => formatStat(row.strike_rate)],
      ["Highest", (row) => formatScore(row.highest_score, row.highest_score_not_out)],
      ["Fours", (row) => metric(row.fours)], ["Sixes", (row) => metric(row.sixes)],
    ]} />
  </DataSection>;
}

function PositionSection({ section, retry }) {
  const rows = section.data;
  const largest = Math.max(1, ...rows.map((row) => row.runs));
  const label = (row) => row.attribution_status === "ambiguous" ? "Ambiguous position" : row.batting_position === null ? "Unspecified position" : `Position ${row.batting_position}`;
  return <DataSection title="Batting Position Analysis" description="Exact positions remain separate from ambiguous attribution" section={section} retry={retry} empty={rows.length === 0}>
    <div className="grid min-w-0 items-start gap-3 lg:grid-cols-2">
      <div role="img" aria-label="Bars showing runs by exact batting position, with ambiguous positions separate" className="space-y-3">{rows.map((row, index) => <div key={`${row.attribution_status}-${row.batting_position ?? "null"}-${index}`}>
        <div className="flex justify-between gap-2 text-sm"><span>{label(row)}</span><span className="font-mono">{metric(row.runs)}</span></div>
        <div className="mt-1 h-2 rounded-full bg-surface-container"><div className="h-2 rounded-full bg-primary" style={{ width: `${100 * row.runs / largest}%` }} /></div>
      </div>)}</div>
      <Table label="Batting position statistics" rows={rows} columns={[
        ["Position", (row) => <>{label(row)}<span className="block text-xs text-muted">{row.attribution_bases.map(positionBasisLabel).join(", ")}</span></>],
        ["Innings", (row) => metric(row.innings)], ["Runs", (row) => metric(row.runs)],
        ["Average", (row) => formatStat(row.average)], ["Strike rate", (row) => formatStat(row.strike_rate)],
      ]} />
    </div>
  </DataSection>;
}

function DismissalSection({ section, retry }) {
  const data = section.data;
  const rows = data?.breakdown ?? [];
  return <DataSection title="Dismissal Analysis" description="Percent of dismissals and percent of innings have different denominators" section={section} retry={retry} empty={data?.innings === 0}>
    <div className="grid grid-cols-3 gap-2 text-sm"><p>Innings <strong className="block font-mono">{metric(data?.innings)}</strong></p><p>Dismissals <strong className="block font-mono">{metric(data?.dismissals)}</strong></p><p>Not outs <strong className="block font-mono">{metric(data?.not_outs)}</strong></p></div>
    {rows.length === 0 ? <EmptyState title="No recorded dismissals." /> : <>
      <div role="img" aria-label="Dismissal distribution bars show percentage of dismissals for each recorded type" className="space-y-3">
        {rows.map((row) => <div key={row.dismissal_type} className="text-sm"><div className="flex justify-between gap-2"><span>{row.dismissal_type}</span><span className="font-mono">{pct(row.percentage_of_dismissals)}</span></div><div className="mt-1 h-2 rounded-full bg-surface-container"><div className="h-2 rounded-full bg-primary" style={{ width: `${row.percentage_of_dismissals ?? 0}%` }} /></div></div>)}
      </div>
      <Table label="Dismissal type statistics" rows={rows} keyFor={(row) => row.dismissal_type} columns={[
        ["Dismissal type", (row) => row.dismissal_type], ["Count", (row) => metric(row.count)],
        ["% of dismissals", (row) => pct(row.percentage_of_dismissals)], ["% of innings", (row) => pct(row.percentage_of_innings)],
      ]} />
    </>}
  </DataSection>;
}

function InningsTypeSection({ section, retry }) {
  return <DataSection title="Batting First vs Chasing" description="Each metric retains its own unit; no match outcome is inferred" section={section} retry={retry} empty={section.data.length === 0}>
    <div className="grid gap-3 sm:grid-cols-2">{section.data.map((row) => <Card key={row.innings_type} as="div" variant="low" padding="sm">
      <h3 className="font-semibold text-primary">{row.innings_type === "batting_first" ? "Batting first" : "Chasing"}</h3>
      <dl className="mt-2 divide-y divide-border-subtle text-sm">{[["Innings", row.innings], ["Runs", row.runs], ["Average", row.average], ["Strike rate", row.strike_rate], ["Not outs", row.not_outs], ["Highest", formatScore(row.highest_score, row.highest_score_not_out)]].map(([label, value]) => <div key={label} className="flex justify-between gap-2 py-1.5"><dt>{label}</dt><dd className="font-mono">{metric(value)}</dd></div>)}</dl>
    </Card>)}</div>
  </DataSection>;
}

function OpponentVenueSection({ title, kind, section, retry }) {
  return <DataSection title={title} section={section} retry={retry} empty={section.data.length === 0}>
    <Table label={`${kind} batting statistics`} rows={section.data} keyFor={(row, index) => `${row[kind] ?? "unknown"}-${index}`} columns={[
      [kind === "opponent" ? "Opponent" : "Venue", (row) => formatStat(row[kind])],
      ["Innings", (row) => metric(row.innings)], ["Runs", (row) => metric(row.runs)],
      ["Average", (row) => formatStat(row.average)], ["Strike rate", (row) => formatStat(row.strike_rate)],
      ["Highest", (row) => formatScore(row.highest_score, row.highest_score_not_out)],
    ]} />
  </DataSection>;
}

export default function PlayerBattingAnalytics({ base, overview }) {
  const [params, setParams] = useSearchParams();
  const includeShortened = params.get("bat_shortened") !== "false";
  const playerId = overview.player_id;
  const dismissalsValidator = useMemo(() => (value) => validDismissals(value, playerId), [playerId]);
  const [seasons, retrySeasons] = usePlayerAnalyticsSection(splitURL(base, "seasons", includeShortened), "Batting seasons", { array: true, validate: validSeasons });
  const [positions, retryPositions] = usePlayerAnalyticsSection(splitURL(base, "positions", includeShortened), "Batting positions", { array: true, validate: validPositions });
  const [dismissals, retryDismissals] = usePlayerAnalyticsSection(splitURL(base, "dismissals", includeShortened), "Batting dismissals", { validate: dismissalsValidator });
  const [inningsTypes, retryInningsTypes] = usePlayerAnalyticsSection(splitURL(base, "innings-type", includeShortened), "Batting innings types", { array: true, validate: validInningsTypes });
  const [opponents, retryOpponents] = usePlayerAnalyticsSection(splitURL(base, "opponents", includeShortened), "Batting opponents", { array: true, validate: validOpponents });
  const [venues, retryVenues] = usePlayerAnalyticsSection(splitURL(base, "venues", includeShortened), "Batting venues", { array: true, validate: validVenues });
  const changeShortened = (checked) => setParams((previous) => {
    const next = new URLSearchParams(previous);
    if (checked) next.delete("bat_shortened"); else next.set("bat_shortened", "false");
    next.delete("bat_page");
    return next;
  });
  const kpis = [
    ["Runs", overview.runs, "number"], ["Innings", overview.innings, "number"], ["Batting average", overview.average, "stat"],
    ["Strike rate", overview.strike_rate, "stat"], ["Highest score", formatScore(overview.highest_score, overview.highest_score_not_out), "stat"],
    ["Hundreds", overview.hundreds, "number"], ["Fifties (50–99)", overview.fifties, "number"], ["Fours", overview.fours, "number"], ["Sixes", overview.sixes, "number"],
  ];
  const secondary = [
    ["Balls faced", overview.balls_faced], ["Not outs", overview.not_outs], ["Dismissals", overview.dismissals],
    ["Ducks", overview.ducks], ["Thirties (30–49)", overview.thirties], ["Dot ball %", pct(overview.dot_ball_percentage)],
    ["Boundary ball %", pct(overview.boundary_percentage)], ["Boundary run %", pct(overview.boundary_run_percentage)],
    ["Balls / boundary", overview.balls_per_boundary],
  ];
  return <div className="flex min-w-0 flex-col gap-6">
    <section aria-label="Career batting KPIs"><SectionHeader title="Career Batting Summary" description="All-career regular innings, including shortened innings" />
      <div className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">{kpis.map(([label, value, format]) => <StatCard key={label} label={label} value={value} format={format} />)}</div>
      <div className="mt-3 grid grid-cols-2 gap-2 rounded-lg border border-border-subtle bg-surface-low p-3 sm:grid-cols-3 lg:grid-cols-5">{secondary.map(([label, value]) => <div key={label} className="min-w-0"><p className="text-xs uppercase text-on-surface-variant">{label}</p><p className="font-mono font-semibold text-on-surface">{metric(value)}</p></div>)}</div>
    </section>
    <Card as="section" padding="sm" className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
      <label className="inline-flex min-h-11 items-center gap-2 text-sm font-semibold text-on-surface"><input type="checkbox" checked={includeShortened} onChange={(event) => changeShortened(event.target.checked)} className="h-5 w-5 accent-primary focus-visible:outline-2 focus-visible:outline-focus-ring" />Include shortened innings</label>
      <p className="text-xs text-on-surface-variant">Applies to detailed splits and innings history below. All-career KPIs above do not change.</p>
    </Card>
    <SeasonSection section={seasons} retry={retrySeasons} />
    <PositionSection section={positions} retry={retryPositions} />
    <div className="grid min-w-0 items-start gap-6 xl:grid-cols-2"><DismissalSection section={dismissals} retry={retryDismissals} /><InningsTypeSection section={inningsTypes} retry={retryInningsTypes} /></div>
    <div className="grid min-w-0 items-start gap-6 xl:grid-cols-2"><OpponentVenueSection title="Opponent Performance" kind="opponent" section={opponents} retry={retryOpponents} /><OpponentVenueSection title="Venue Performance" kind="venue" section={venues} retry={retryVenues} /></div>
    <BattingInningsHistory base={base} includeShortened={includeShortened} seasons={seasons} opponents={opponents} venues={venues} dismissals={dismissals} />
    <Card as="section" variant="low" padding="md"><SectionHeader title="Statistical Context" /><p className="mt-2 text-sm text-on-surface-variant">Super Overs are excluded. Batting average is runs per dismissal; strike rate is runs per 100 balls faced. Boundary ball % uses fours plus sixes per ball faced; boundary run % uses boundary runs per total runs. Undefined ratios display an en dash (–). Ambiguous batting positions remain separate from confirmed positions.</p></Card>
  </div>;
}
