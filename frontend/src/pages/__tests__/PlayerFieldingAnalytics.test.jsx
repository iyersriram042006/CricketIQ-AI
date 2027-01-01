import { formDetailFixture } from "../../test/formFixtures";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import api from "../../services/api";
import PlayerProfile from "../PlayerProfile";
import { BATTING_OVERVIEW_FIXTURE, BOWLING_OVERVIEW_FIXTURE } from "../../test/battingFixtures";
import { FIELDING_ANALYTICS_OVERVIEW_FIXTURE, FIELDING_MATCHES_FIXTURE, FIELDING_SEASONS_FIXTURE, fieldingDetailFixture } from "../../test/fieldingFixtures";
import { createAxiosError, createDeferred } from "../../test/fixtures";
const suffixes = ["seasons", "opponents", "venues", "dismissal-types", "matches"];
const path = (suffix) => `/players/ba607b88/fielding/${suffix}`;
function Nav() { const navigate = useNavigate(); return <button onClick={() => navigate("/players/second?tab=fielding")}>Second player</button>; }
function renderFielding(route = "/players/ba607b88?tab=fielding") { return render(<MemoryRouter initialEntries={[route]}><Nav /><Routes><Route path="/players/:playerId" element={<PlayerProfile />} /></Routes></MemoryRouter>); }
function mockApi(overrides = {}) {
  const calls = []; vi.spyOn(api, "get").mockImplementation((url, config) => {
    calls.push({ url, signal: config.signal }); const p = url.split("?")[0]; const id = decodeURIComponent(p.split("/")[2]);
    if (overrides[p]) return overrides[p]({ url, signal: config.signal, calls });
    if (p.endsWith("/batting/overview")) return Promise.resolve({ data: { ...BATTING_OVERVIEW_FIXTURE, player_id: id } });
    if (p.endsWith("/bowling/overview")) return Promise.resolve({ data: { ...BOWLING_OVERVIEW_FIXTURE, player_id: id } });
    if (p.endsWith("/fielding/overview")) return Promise.resolve({ data: { ...FIELDING_ANALYTICS_OVERVIEW_FIXTURE, player_id: id } });
    const fixture = fieldingDetailFixture(p) ?? formDetailFixture(p); if (fixture) return Promise.resolve({ ...fixture, data: Array.isArray(fixture.data) ? fixture.data : { ...fixture.data, player_id: id } });
    throw new Error(`Unexpected ${url}`);
  }); return calls;
}
const history = () => screen.getByRole("region", { name: "Fielding match history" });
describe("Player fielding analytics", () => {
  it("requests five details, one shared overview and no unrelated details", async () => {
    const calls = mockApi(); renderFielding(); await screen.findByRole("heading", { name: "Career Fielding Summary" });
    await waitFor(() => expect(calls).toHaveLength(8));
    expect(calls.filter(({ url }) => url.endsWith("/fielding/overview"))).toHaveLength(1);
    for (const suffix of suffixes) expect(calls.filter(({ url }) => url.startsWith(path(suffix) + "?"))).toHaveLength(1);
    expect(calls.every(({ url }) => !/matchups|phases|\/form(?:\?|$)|\/batting\/(?!overview)|\/bowling\/(?!overview)/.test(url))).toBe(true);
  });
  it("renders attribution, caught and bowled once, run-out kinds and involvement percentages", async () => {
    mockApi(); renderFielding(); const kpis = await screen.findByRole("region", { name: "Career fielding KPIs" });
    expect(within(kpis).getByText("282")).toBeInTheDocument(); expect(within(kpis).getByText("8")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /shared scale/ })).toBeInTheDocument();
    const table = await screen.findByRole("region", { name: "Fielding dismissal type statistics" });
    const cnb = within(table).getByText("caught and bowled").closest("tr"); expect(within(cnb).getAllByText("1")).toHaveLength(2); expect(within(cnb).getByText("12.5%")).toBeInTheDocument();
    expect(within(table).getByText("run out (solo)")).toBeInTheDocument(); expect(within(table).getByText("run out (assisted)")).toBeInTheDocument();
    expect(await screen.findByRole("img", { name: /Season fielding chart/ })).toBeInTheDocument();
    expect(await within(history()).findByText("Shortened")).toBeInTheDocument();
  });
  it("scopes shortened innings to details while career overview stays fixed", async () => {
    const calls = mockApi(); renderFielding(); await screen.findByRole("heading", { name: "Career Fielding Summary" });
    await userEvent.click(screen.getByRole("checkbox", { name: "Include shortened innings" }));
    await waitFor(() => expect(calls.filter(({ url }) => url.includes("include_shortened=false"))).toHaveLength(5));
    expect(calls.filter(({ url }) => url.endsWith("/fielding/overview"))).toHaveLength(1);
  });
  it("validates URL filters, attribution, sort and page reset without namespace collisions", async () => {
    const calls = mockApi({ [path("matches")]: ({ url }) => { const skip = Number(new URLSearchParams(url.split("?")[1]).get("skip")); return Promise.resolve({ data: Array.from({ length: skip ? 5 : 25 }, (_, i) => ({ ...FIELDING_MATCHES_FIXTURE[0], match_id: 2000 + skip + i })), headers: { "x-total-count": "30" } }); } });
    renderFielding("/players/ba607b88?tab=fielding&bat_season=2020&bowl_season=2021"); await screen.findByRole("navigation", { name: "Pagination" });
    await userEvent.click(screen.getByRole("button", { name: "Next" })); await userEvent.click(within(history()).getByText("Match filters"));
    await userEvent.selectOptions(screen.getByLabelText("Season"), "2025"); await userEvent.selectOptions(screen.getByLabelText("Opponent"), "Mumbai Indians"); await userEvent.selectOptions(screen.getByLabelText("Venue"), "Wankhede Stadium"); await userEvent.selectOptions(screen.getByLabelText("Attribution"), "substitute");
    await userEvent.type(screen.getByLabelText("Minimum involvements"), "2"); await userEvent.selectOptions(screen.getByLabelText("Sort by date"), "asc");
    const query = new URLSearchParams(calls.filter(({ url }) => url.startsWith(path("matches") + "?")).at(-1).url.split("?")[1]);
    expect(Object.fromEntries(query)).toMatchObject({ skip: "0", limit: "25", sort: "asc", season: "2025", opponent: "Mumbai Indians", venue: "Wankhede Stadium", attribution: "substitute", min_involvements: "2" });
    expect(calls.every(({ url }) => !url.includes("bat_season") && !url.includes("bowl_season"))).toBe(true);
  });
  it.each([undefined, "bad"])("rejects %s pagination metadata", async (header) => {
    mockApi({ [path("matches")]: () => Promise.resolve({ data: FIELDING_MATCHES_FIXTURE, headers: header === undefined ? {} : { "x-total-count": header } }) }); renderFielding();
    const section = await screen.findByRole("region", { name: "Fielding match history" }); expect(await within(section).findByText("Invalid match pagination response. Please retry.")).toBeInTheDocument();
  });
  it.each(suffixes)("isolates %s failure and retries only that section", async (suffix) => {
    let attempts = 0; const calls = mockApi({ [path(suffix)]: () => ++attempts === 1 ? Promise.reject(createAxiosError(500)) : Promise.resolve(fieldingDetailFixture(path(suffix))) }); renderFielding();
    const alert = await screen.findByText("Unable to load data. Please try again."); const section = alert.closest("section"); await userEvent.click(within(section).getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(attempts).toBe(2)); expect(calls.filter(({ url }) => url.startsWith(path(suffix) + "?"))).toHaveLength(2);
  });
  it("aborts details on tab exit and ignores late responses", async () => {
    const pending = createDeferred(); const calls = mockApi(Object.fromEntries(suffixes.map((s) => [path(s), () => pending.promise]))); renderFielding(); await screen.findByRole("heading", { name: "Season-Wise Fielding Performance" });
    await userEvent.click(screen.getByRole("tab", { name: "Form & Consistency" })); const detail = calls.filter(({ url }) => suffixes.some((s) => url.startsWith(path(s) + "?"))); expect(detail).toHaveLength(5); expect(detail.every(({ signal }) => signal.aborted)).toBe(true);
    await act(async () => pending.resolve({ data: FIELDING_SEASONS_FIXTURE })); expect(screen.queryByRole("region", { name: "Season fielding statistics" })).not.toBeInTheDocument();
  });
  it("switches player without leaking previous responses", async () => {
    const pending = createDeferred(); const calls = mockApi({ [path("seasons")]: () => pending.promise }); renderFielding(); await screen.findByRole("heading", { name: "Season-Wise Fielding Performance" });
    await userEvent.click(screen.getByRole("button", { name: "Second player" })); expect(await screen.findByText("Player ID: second")).toBeInTheDocument(); expect(calls.find(({ url }) => url.startsWith(path("seasons") + "?")).signal.aborted).toBe(true);
  });
  it("shows a substitute-only fielder despite zero squad-listed matches", async () => {
    mockApi({ [path("overview")]: () => Promise.resolve({ data: { ...FIELDING_ANALYTICS_OVERVIEW_FIXTURE, matches: 0, matches_with_involvements: 2, catches_primary: 0, catches_substitute: 1, catches_cnb: 0, catches_total: 1, stumpings_primary: 0, stumpings_substitute: 0, stumpings_total: 0, run_outs_solo_primary: 0, run_outs_solo_substitute: 0, run_outs_assisted_primary: 0, run_outs_assisted_substitute: 1, run_outs_total_primary: 0, run_outs_total_substitute: 1, run_outs_total: 1, involvements_primary: 0, involvements_substitute: 2, involvements_total: 2 } }) });
    renderFielding(); const kpis = await screen.findByRole("region", { name: "Career fielding KPIs" }); expect(within(kpis).getAllByText("0").length).toBeGreaterThan(0); expect(within(kpis).getAllByText("2").length).toBeGreaterThan(0); expect(screen.getByRole("heading", { name: "Fielding Involvement Breakdown" })).toBeInTheDocument();
  });
  it("renders an empty fielding career and filtered match history", async () => {
    const zero = Object.fromEntries(Object.keys(FIELDING_ANALYTICS_OVERVIEW_FIXTURE).filter((k) => !["player_id", "player_name", "matches"].includes(k)).map((k) => [k, 0]));
    mockApi({ [path("overview")]: () => Promise.resolve({ data: { ...FIELDING_ANALYTICS_OVERVIEW_FIXTURE, ...zero } }), ...Object.fromEntries(["seasons", "opponents", "venues"].map((s) => [path(s), () => Promise.resolve({ data: [] })])), [path("dismissal-types")]: () => Promise.resolve({ data: { player_id: "ba607b88", player_name: "V Kohli", involvements_total: 0, breakdown: [] } }), [path("matches")]: () => Promise.resolve({ data: [], headers: { "x-total-count": "0" } }) });
    renderFielding(); const section = await screen.findByRole("region", { name: "Fielding match history" }); expect(await within(section).findByText("No fielding matches match these filters.")).toBeInTheDocument(); expect(screen.getByText("No dismissal categories available.")).toBeInTheDocument();
  });
  it("rejects invalid URL filters and avoids sending them to the API", async () => {
    const calls = mockApi(); renderFielding("/players/ba607b88?tab=fielding&field_season=bad&field_attribution=both&field_min_involvements=0&field_sort=wrong&field_limit=500");
    await screen.findByRole("heading", { name: "Detailed Fielding Match History" });
    const query = new URLSearchParams(calls.find(({ url }) => url.startsWith(path("matches") + "?")).url.split("?")[1]);
    expect(Object.fromEntries(query)).toEqual({ skip: "0", limit: "25", sort: "desc", include_shortened: "true" });
  });
});
