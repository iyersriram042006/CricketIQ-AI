import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api, { parseTotalCount } from "../../services/api";
import Pagination from "../Pagination";
import ErrorBanner from "../ErrorBanner";
import { Card, EmptyState, LoadingSkeleton, ResponsiveTable, SectionHeader, Select } from "../ui";
import { formatNumber, formatStat, getApiErrorMessage, isCanceledError, isObjectArray } from "../../utils/errors";
import { DISMISSAL_TYPES, formatScore, INNINGS_TYPES, validInningsRows } from "./battingContracts";
import { positionBasisLabel } from "./positionLabels";

const PAGE_SIZES = [25, 50, 100];
const textFilter = (value) => typeof value === "string" && value.trim() && value.length <= 200 ? value : "";
const readFilters = (params) => ({
  season: /^\d{4}(\/\d{2})?$/.test(params.get("bat_season") ?? "") ? params.get("bat_season") : "",
  opponent: textFilter(params.get("bat_opponent")),
  venue: textFilter(params.get("bat_venue")),
  innings_type: INNINGS_TYPES.includes(params.get("bat_innings_type")) ? params.get("bat_innings_type") : "",
  not_out: ["true", "false"].includes(params.get("bat_not_out")) ? params.get("bat_not_out") : "",
  dismissal_type: DISMISSAL_TYPES.includes(params.get("bat_dismissal_type")) ? params.get("bat_dismissal_type") : "",
  min_runs: /^(?:[0-9]|[1-9][0-9]|[1-4][0-9]{2}|500)$/.test(params.get("bat_min_runs") ?? "") ? params.get("bat_min_runs") : "",
  sort: params.get("bat_sort") === "asc" ? "asc" : "desc",
});
const dropdownOptions = (values) => [...new Set(values.filter((value) => typeof value === "string" && value.trim()))].sort((a, b) => a.localeCompare(b));

export default function BattingInningsHistory({ base, includeShortened, seasons, opponents, venues, dismissals }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const filters = readFilters(searchParams);
  const rawPage = searchParams.get("bat_page") ?? "1";
  const page = /^[1-9]\d*$/.test(rawPage) && Number.isSafeInteger(Number(rawPage)) ? Number(rawPage) : 1;
  const rawLimit = Number(searchParams.get("bat_limit"));
  const pageSize = PAGE_SIZES.includes(rawLimit) ? rawLimit : 25;
  const skip = (page - 1) * pageSize;
  const invalidPage = skip > 1000000;
  const query = new URLSearchParams({ skip: String(skip), limit: String(pageSize), sort: filters.sort, include_shortened: String(includeShortened) });
  for (const key of ["season", "opponent", "venue", "innings_type", "not_out", "dismissal_type", "min_runs"]) {
    if (filters[key] !== "") query.set(key, filters[key]);
  }
  const request = `${base}/batting/innings?${query}`;
  const [state, setState] = useState({ rows: [], total: null, loading: true, error: null, key: request });
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (invalidPage) {
      setState({ rows: [], total: null, loading: false, error: "Page exceeds the supported innings range.", key: request });
      return undefined;
    }
    const controller = new AbortController();
    let active = true;
    setState({ rows: [], total: null, loading: true, error: null, key: request });
    api.get(request, { signal: controller.signal }).then((response) => {
      if (!active) return;
      const total = parseTotalCount(response.headers);
      if (!isObjectArray(response.data) || !validInningsRows(response.data) ||
          total === null || response.data.length > pageSize ||
          total < skip + response.data.length || (total > skip && response.data.length === 0) ||
          (skip > 0 && skip >= total)) {
        setState({ rows: [], total: null, loading: false, error: "Invalid innings pagination response. Please retry.", key: request });
        return;
      }
      setState({ rows: response.data, total, loading: false, error: null, key: request });
    }).catch((error) => {
      if (!active || isCanceledError(error)) return;
      setState({ rows: [], total: null, loading: false, error: getApiErrorMessage(error, "Innings history"), key: request });
    });
    return () => { active = false; controller.abort(); };
  }, [request, pageSize, skip, invalidPage, revision]);

  const view = state.key === request ? state : { rows: [], total: null, loading: true, error: null };
  const update = (key, value, resetPage = true) => setSearchParams((previous) => {
    const next = new URLSearchParams(previous);
    if (value === "") next.delete(`bat_${key}`);
    else next.set(`bat_${key}`, String(value));
    if (resetPage) next.delete("bat_page");
    return next;
  });
  const retry = () => setRevision((value) => value + 1);
  const filterOptions = [
    ["season", "Season", dropdownOptions(seasons.data?.map((row) => row.season) ?? [])],
    ["opponent", "Opponent", dropdownOptions(opponents.data?.map((row) => row.opponent) ?? [])],
    ["venue", "Venue", dropdownOptions(venues.data?.map((row) => row.venue) ?? [])],
    ["innings_type", "Innings type", INNINGS_TYPES],
    ["not_out", "Not-out status", ["true", "false"]],
    ["dismissal_type", "Dismissal type", dropdownOptions(dismissals.data?.breakdown?.map((row) => row.dismissal_type) ?? [])],
  ];
  const allLabels = { season: "All seasons", opponent: "All opponents", venue: "All venues", innings_type: "All innings types", not_out: "Any not-out status", dismissal_type: "All dismissal types" };
  const labels = { batting_first: "Batting first", chasing: "Chasing", true: "Not out", false: "Out" };
  return <Card as="section" padding="md" className="flex flex-col gap-4" aria-label="Batting innings history">
    <SectionHeader title="Detailed Batting Innings History" description="Server-paginated regular innings; * means not out" />
    <details className="rounded-lg border border-border-subtle bg-surface-low p-3">
      <summary className="cursor-pointer text-sm font-semibold text-primary focus-visible:outline-2 focus-visible:outline-focus-ring">Innings filters</summary>
      <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {filterOptions.map(([key, label, values]) => <Select key={key} label={label} value={filters[key]} onChange={(event) => update(key, event.target.value)}
          options={[{ value: "", label: allLabels[key] },
            ...(filters[key] && !values.includes(filters[key]) ? [{ value: filters[key], label: `Selected: ${filters[key]}` }] : []),
            ...values.map((value) => ({ value, label: labels[value] ?? value }))]} />)}
        <label className="flex flex-col gap-1.5 text-xs font-semibold text-on-surface-variant">Minimum runs
          <input type="number" min="0" max="500" value={filters.min_runs} onChange={(event) => {
            const value = event.target.value;
            if (value === "" || (/^\d+$/.test(value) && Number(value) <= 500)) update("min_runs", value);
          }} className="min-h-11 rounded-control border border-border-subtle bg-surface px-3 text-sm text-on-surface focus-visible:outline-2 focus-visible:outline-focus-ring" />
        </label>
        <Select label="Sort by date" value={filters.sort} onChange={(event) => update("sort", event.target.value)} options={[{ value: "desc", label: "Newest first" }, { value: "asc", label: "Oldest first" }]} />
      </div>
    </details>
    {view.loading ? <LoadingSkeleton variant="table" label="Loading batting innings history..." /> : view.error ? <ErrorBanner message={view.error} onRetry={retry} /> : view.rows.length === 0 ? <EmptyState title="No batting innings match these filters." /> : <ResponsiveTable label="Detailed batting innings">
      <table className="w-full min-w-[1040px] border-collapse text-sm">
        <thead><tr className="border-b border-border-subtle bg-surface-low text-xs uppercase text-on-surface-variant">{["Date", "Season", "Opponent", "Venue", "Position", "Runs", "Balls", "4s", "6s", "SR", "Dismissal", "Match"].map((label) => <th key={label} scope="col" className="px-3 py-2 text-left">{label}</th>)}</tr></thead>
        <tbody className="divide-y divide-border-subtle">{view.rows.map((row) => <tr key={`${row.match_id}-${row.innings_number}`}>
          <td className="px-3 py-2 font-mono">{formatStat(row.match_date)}</td><td className="px-3 py-2">{formatStat(row.season)}</td>
          <td className="px-3 py-2">{row.opponent}</td><td className="px-3 py-2">{formatStat(row.venue)}</td>
          <td className="px-3 py-2">{row.is_position_ambiguous ? "Ambiguous" : `Position ${row.batting_position}`}<span className="block text-xs text-muted">{positionBasisLabel(row.batting_position_basis)}</span></td>
          <td className="px-3 py-2 font-mono font-bold">{formatScore(row.runs, row.not_out)}{row.is_shortened_innings && <span className="ml-1 text-xs text-muted">Shortened</span>}</td>
          <td className="px-3 py-2 font-mono">{formatNumber(row.balls_faced)}</td><td className="px-3 py-2 font-mono">{formatNumber(row.fours)}</td><td className="px-3 py-2 font-mono">{formatNumber(row.sixes)}</td>
          <td className="px-3 py-2 font-mono">{formatStat(row.strike_rate)}</td><td className="px-3 py-2">{row.not_out ? "Not out" : formatStat(row.dismissal_type)}</td>
          <td className="px-3 py-2"><Link className="font-semibold text-primary hover:underline" to={`/matches/${row.match_id}`}>Scorecard</Link></td>
        </tr>)}</tbody>
      </table>
    </ResponsiveTable>}
    {!view.loading && !view.error && view.total !== null && <Pagination page={page} pageSize={pageSize} total={view.total} itemCount={view.rows.length} itemLabel="innings" onPageChange={(next) => update("page", next, false)} onPageSizeChange={(next) => update("limit", next)} />}
  </Card>;
}
