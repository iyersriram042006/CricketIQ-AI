import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api, { parseTotalCount } from "../../services/api";
import Pagination from "../Pagination";
import ErrorBanner from "../ErrorBanner";
import { Card, EmptyState, LoadingSkeleton, ResponsiveTable, SectionHeader, Select } from "../ui";
import { formatNumber, formatStat, getApiErrorMessage, isCanceledError, isObjectArray } from "../../utils/errors";
import { validMatches } from "./fieldingContracts";

const PAGE_SIZES = [25, 50, 100, 200];
const textFilter = (value) => typeof value === "string" && value.trim() && value.length <= 200 ? value : "";
const options = (values) => [...new Set(values.filter((v) => typeof v === "string" && v.trim()))].sort((a, b) => a.localeCompare(b));
export default function FieldingMatchHistory({ base, includeShortened, seasons, opponents, venues }) {
  const [params, setParams] = useSearchParams();
  const filters = {
    season: /^\d{4}(\/\d{2})?$/.test(params.get("field_season") ?? "") ? params.get("field_season") : "",
    opponent: textFilter(params.get("field_opponent")), venue: textFilter(params.get("field_venue")),
    attribution: ["primary", "substitute"].includes(params.get("field_attribution")) ? params.get("field_attribution") : "",
    min_involvements: /^(?:[1-9]|1\d|20)$/.test(params.get("field_min_involvements") ?? "") ? params.get("field_min_involvements") : "",
    sort: params.get("field_sort") === "asc" ? "asc" : "desc",
  };
  const rawPage = params.get("field_page") ?? "1";
  const page = /^[1-9]\d*$/.test(rawPage) && Number.isSafeInteger(Number(rawPage)) ? Number(rawPage) : 1;
  const rawLimit = Number(params.get("field_limit"));
  const pageSize = PAGE_SIZES.includes(rawLimit) ? rawLimit : 25;
  const skip = (page - 1) * pageSize;
  const invalidPage = skip > 1000000;
  const query = new URLSearchParams({ skip: String(skip), limit: String(pageSize), sort: filters.sort, include_shortened: String(includeShortened) });
  for (const key of ["season", "opponent", "venue", "attribution", "min_involvements"]) if (filters[key] !== "") query.set(key, filters[key]);
  const request = `${base}/fielding/matches?${query}`;
  const [state, setState] = useState({ rows: [], total: null, loading: true, error: null, key: request });
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (invalidPage) { setState({ rows: [], total: null, loading: false, error: "Page exceeds the supported match range.", key: request }); return undefined; }
    const controller = new AbortController(); let active = true;
    setState({ rows: [], total: null, loading: true, error: null, key: request });
    api.get(request, { signal: controller.signal }).then((response) => {
      if (!active) return;
      const total = parseTotalCount(response.headers);
      if (!isObjectArray(response.data) || !validMatches(response.data) || total === null || response.data.length > pageSize || total < skip + response.data.length || (total > skip && response.data.length === 0) || (skip > 0 && skip >= total)) { setState({ rows: [], total: null, loading: false, error: "Invalid match pagination response. Please retry.", key: request }); return; }
      setState({ rows: response.data, total, loading: false, error: null, key: request });
    }).catch((error) => { if (!active || isCanceledError(error)) return; setState({ rows: [], total: null, loading: false, error: getApiErrorMessage(error, "Fielding match history"), key: request }); });
    return () => { active = false; controller.abort(); };
  }, [request, pageSize, skip, invalidPage, revision]);
  const view = state.key === request ? state : { rows: [], total: null, loading: true, error: null };
  const update = (key, value, resetPage = true) => setParams((previous) => { const next = new URLSearchParams(previous); if (value === "") next.delete(`field_${key}`); else next.set(`field_${key}`, String(value)); if (resetPage) next.delete("field_page"); return next; });
  const filtersList = [["season", "Season", options(seasons.data.map((r) => r.season)), "All seasons"], ["opponent", "Opponent", options(opponents.data.map((r) => r.opponent)), "All opponents"], ["venue", "Venue", options(venues.data.map((r) => r.venue)), "All venues"], ["attribution", "Attribution", ["primary", "substitute"], "All attributions"]];
  return <Card as="section" padding="md" className="flex min-w-0 flex-col gap-4" aria-label="Fielding match history"><SectionHeader title="Detailed Fielding Match History" description="Matches with recorded fielding involvements; attribution filters events before match aggregation" /><details className="rounded-lg border border-border-subtle bg-surface-low p-3"><summary className="cursor-pointer text-sm font-semibold text-primary focus-visible:outline-2 focus-visible:outline-focus-ring">Match filters</summary><div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">{filtersList.map(([key, label, values, all]) => <Select key={key} label={label} value={filters[key]} onChange={(e) => update(key, e.target.value)} options={[{ value: "", label: all }, ...(filters[key] && !values.includes(filters[key]) ? [{ value: filters[key], label: `Selected: ${filters[key]}` }] : []), ...values.map((value) => ({ value, label: value }))]} />)}<label className="flex flex-col gap-1.5 text-xs font-semibold text-on-surface-variant">Minimum involvements<input type="number" min="1" max="20" value={filters.min_involvements} onChange={(e) => { const value = e.target.value; if (value === "" || (/^\d+$/.test(value) && Number(value) >= 1 && Number(value) <= 20)) update("min_involvements", value); }} className="min-h-11 rounded-control border border-border-subtle bg-surface px-3 text-sm text-on-surface focus-visible:outline-2 focus-visible:outline-focus-ring" /></label><Select label="Sort by date" value={filters.sort} onChange={(e) => update("sort", e.target.value)} options={[{ value: "desc", label: "Newest first" }, { value: "asc", label: "Oldest first" }]} /></div></details>
    {view.loading ? <LoadingSkeleton variant="table" label="Loading fielding match history..." /> : view.error ? <ErrorBanner message={view.error} onRetry={() => setRevision((n) => n + 1)} /> : view.rows.length === 0 ? <EmptyState title="No fielding matches match these filters." /> : <ResponsiveTable label="Detailed fielding matches"><table className="w-full min-w-[1060px] border-collapse text-sm"><thead><tr className="border-b border-border-subtle bg-surface-low text-xs uppercase text-on-surface-variant">{["Date", "Season", "Team", "Opponent", "Venue", "Catches", "Stumpings", "Solo RO", "Assisted RO", "Primary", "Substitute", "Total", "Match"].map((label) => <th key={label} scope="col" className="px-3 py-2 text-left">{label}</th>)}</tr></thead><tbody className="divide-y divide-border-subtle">{view.rows.map((r) => <tr key={`${r.match_id}-${r.innings_number}`}><td className="px-3 py-2 font-mono">{formatStat(r.match_date)}</td><td className="px-3 py-2">{r.season}</td><td className="px-3 py-2">{r.fielding_team}</td><td className="px-3 py-2">{r.opponent}</td><td className="px-3 py-2">{formatStat(r.venue)}</td><td className="px-3 py-2 font-mono">{formatNumber(r.catches_total)}</td><td className="px-3 py-2 font-mono">{formatNumber(r.stumpings_total)}</td><td className="px-3 py-2 font-mono">{formatNumber(r.run_outs_solo_primary + r.run_outs_solo_substitute)}</td><td className="px-3 py-2 font-mono">{formatNumber(r.run_outs_assisted_primary + r.run_outs_assisted_substitute)}</td><td className="px-3 py-2 font-mono">{formatNumber(r.involvements_primary)}</td><td className="px-3 py-2 font-mono">{formatNumber(r.involvements_substitute)}</td><td className="px-3 py-2 font-mono font-bold">{formatNumber(r.involvements_total)}{r.is_shortened_innings && <span className="ml-1 text-xs text-muted">Shortened</span>}</td><td className="px-3 py-2"><Link className="font-semibold text-primary hover:underline" to={`/matches/${r.match_id}`}>Scorecard</Link></td></tr>)}</tbody></table></ResponsiveTable>}
    {!view.loading && !view.error && view.total !== null && <Pagination page={page} pageSize={pageSize} total={view.total} itemCount={view.rows.length} itemLabel="matches" onPageChange={(next) => update("page", next, false)} onPageSizeChange={(next) => update("limit", next)} />}
  </Card>;
}
