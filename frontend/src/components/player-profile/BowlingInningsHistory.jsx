import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api, { parseTotalCount } from "../../services/api";
import Pagination from "../Pagination";
import ErrorBanner from "../ErrorBanner";
import { Card, EmptyState, LoadingSkeleton, ResponsiveTable, SectionHeader, Select } from "../ui";
import { formatNumber, formatStat, getApiErrorMessage, isCanceledError, isObjectArray } from "../../utils/errors";
import { BOWLING_INNINGS_TYPES, validInningsRows } from "./bowlingContracts";

const PAGE_SIZES = [25, 50, 100, 200];
const textFilter = (value) => typeof value === "string" && value.trim() && value.length <= 200 ? value : "";
const readFilters = (params) => ({
  season: /^\d{4}(\/\d{2})?$/.test(params.get("bowl_season") ?? "") ? params.get("bowl_season") : "",
  opponent: textFilter(params.get("bowl_opponent")), venue: textFilter(params.get("bowl_venue")),
  innings_type: BOWLING_INNINGS_TYPES.includes(params.get("bowl_innings_type")) ? params.get("bowl_innings_type") : "",
  min_wickets: /^(?:[0-9]|10)$/.test(params.get("bowl_min_wickets") ?? "") ? params.get("bowl_min_wickets") : "",
  sort: params.get("bowl_sort") === "asc" ? "asc" : "desc",
});
const dropdownOptions = (values) => [...new Set(values.filter((value) => typeof value === "string" && value.trim()))].sort((a, b) => a.localeCompare(b));

export default function BowlingInningsHistory({ base, includeShortened, seasons, opponents, venues }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const filters = readFilters(searchParams);
  const rawPage = searchParams.get("bowl_page") ?? "1";
  const page = /^[1-9]\d*$/.test(rawPage) && Number.isSafeInteger(Number(rawPage)) ? Number(rawPage) : 1;
  const rawLimit = Number(searchParams.get("bowl_limit"));
  const pageSize = PAGE_SIZES.includes(rawLimit) ? rawLimit : 25;
  const skip = (page - 1) * pageSize;
  const invalidPage = skip > 1000000;
  const query = new URLSearchParams({ skip: String(skip), limit: String(pageSize), sort: filters.sort, include_shortened: String(includeShortened) });
  for (const key of ["season", "opponent", "venue", "innings_type", "min_wickets"]) if (filters[key] !== "") query.set(key, filters[key]);
  const request = `${base}/bowling/innings?${query}`;
  const [state, setState] = useState({ rows: [], total: null, loading: true, error: null, key: request });
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (invalidPage) { setState({ rows: [], total: null, loading: false, error: "Page exceeds the supported innings range.", key: request }); return undefined; }
    const controller = new AbortController();
    let active = true;
    setState({ rows: [], total: null, loading: true, error: null, key: request });
    api.get(request, { signal: controller.signal }).then((response) => {
      if (!active) return;
      const total = parseTotalCount(response.headers);
      if (!isObjectArray(response.data) || !validInningsRows(response.data) || total === null || response.data.length > pageSize || total < skip + response.data.length || (total > skip && response.data.length === 0) || (skip > 0 && skip >= total)) {
        setState({ rows: [], total: null, loading: false, error: "Invalid innings pagination response. Please retry.", key: request }); return;
      }
      setState({ rows: response.data, total, loading: false, error: null, key: request });
    }).catch((error) => { if (!active || isCanceledError(error)) return; setState({ rows: [], total: null, loading: false, error: getApiErrorMessage(error, "Innings history"), key: request }); });
    return () => { active = false; controller.abort(); };
  }, [request, pageSize, skip, invalidPage, revision]);
  const view = state.key === request ? state : { rows: [], total: null, loading: true, error: null };
  const update = (key, value, resetPage = true) => setSearchParams((previous) => { const next = new URLSearchParams(previous); if (value === "") next.delete(`bowl_${key}`); else next.set(`bowl_${key}`, String(value)); if (resetPage) next.delete("bowl_page"); return next; });
  const filterOptions = [["season", "Season", dropdownOptions(seasons.data?.map((r) => r.season) ?? []), "All seasons"], ["opponent", "Opponent", dropdownOptions(opponents.data?.map((r) => r.opponent) ?? []), "All opponents"], ["venue", "Venue", dropdownOptions(venues.data?.map((r) => r.venue) ?? []), "All venues"], ["innings_type", "Innings type", BOWLING_INNINGS_TYPES, "All innings types"]];
  return <Card as="section" padding="md" className="flex min-w-0 flex-col gap-4" aria-label="Bowling innings history"><SectionHeader title="Detailed Bowling Innings History" description="Server-paginated regular bowling innings; shortened innings are marked" /><details className="rounded-lg border border-border-subtle bg-surface-low p-3"><summary className="cursor-pointer text-sm font-semibold text-primary focus-visible:outline-2 focus-visible:outline-focus-ring">Innings filters</summary><div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">{filterOptions.map(([key, label, values, all]) => <Select key={key} label={label} value={filters[key]} onChange={(e) => update(key, e.target.value)} options={[{ value: "", label: all }, ...(filters[key] && !values.includes(filters[key]) ? [{ value: filters[key], label: `Selected: ${filters[key]}` }] : []), ...values.map((value) => ({ value, label: value === "bowling_first" ? "Bowling first" : value === "defending" ? "Defending" : value }))]} />)}<label className="flex flex-col gap-1.5 text-xs font-semibold text-on-surface-variant">Minimum wickets<input type="number" min="0" max="10" value={filters.min_wickets} onChange={(e) => { const value = e.target.value; if (value === "" || (/^\d+$/.test(value) && Number(value) <= 10)) update("min_wickets", value); }} className="min-h-11 rounded-control border border-border-subtle bg-surface px-3 text-sm text-on-surface focus-visible:outline-2 focus-visible:outline-focus-ring" /></label><Select label="Sort by date" value={filters.sort} onChange={(e) => update("sort", e.target.value)} options={[{ value: "desc", label: "Newest first" }, { value: "asc", label: "Oldest first" }]} /></div></details>
    {view.loading ? <LoadingSkeleton variant="table" label="Loading bowling innings history..." /> : view.error ? <ErrorBanner message={view.error} onRetry={() => setRevision((n) => n + 1)} /> : view.rows.length === 0 ? <EmptyState title="No bowling innings match these filters." /> : <ResponsiveTable label="Detailed bowling innings"><table className="w-full min-w-[1040px] border-collapse text-sm"><thead><tr className="border-b border-border-subtle bg-surface-low text-xs uppercase text-on-surface-variant">{["Date", "Season", "Opponent", "Venue", "Innings type", "Overs", "Maidens", "Runs", "Wickets", "Economy", "Strike rate", "Match"].map((label) => <th key={label} scope="col" className="px-3 py-2 text-left">{label}</th>)}</tr></thead><tbody className="divide-y divide-border-subtle">{view.rows.map((r) => <tr key={`${r.match_id}-${r.innings_number}`}><td className="px-3 py-2 font-mono">{formatStat(r.match_date)}</td><td className="px-3 py-2">{r.season}</td><td className="px-3 py-2">{r.opponent}</td><td className="px-3 py-2">{formatStat(r.venue)}</td><td className="px-3 py-2">{r.innings_type === "bowling_first" ? "Bowling first" : "Defending"}</td><td className="px-3 py-2 font-mono">{r.overs}{r.is_shortened_innings && <span className="ml-1 text-xs text-muted">Shortened</span>}</td><td className="px-3 py-2 font-mono">{formatNumber(r.maidens)}</td><td className="px-3 py-2 font-mono">{formatNumber(r.runs_conceded)}</td><td className="px-3 py-2 font-mono font-bold">{formatNumber(r.wickets)}</td><td className="px-3 py-2 font-mono">{formatStat(r.economy)}</td><td className="px-3 py-2 font-mono">{formatStat(r.strike_rate)}</td><td className="px-3 py-2"><Link className="font-semibold text-primary hover:underline" to={`/matches/${r.match_id}`}>Scorecard</Link></td></tr>)}</tbody></table></ResponsiveTable>}
    {!view.loading && !view.error && view.total !== null && <Pagination page={page} pageSize={pageSize} total={view.total} itemCount={view.rows.length} itemLabel="innings" onPageChange={(next) => update("page", next, false)} onPageSizeChange={(next) => update("limit", next)} />}
  </Card>;
}
