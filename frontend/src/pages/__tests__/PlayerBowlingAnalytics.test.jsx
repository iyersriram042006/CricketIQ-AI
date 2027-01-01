import { formDetailFixture } from "../../test/formFixtures";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import api from "../../services/api";
import PlayerProfile from "../PlayerProfile";
import { BATTING_OVERVIEW_FIXTURE, BOWLING_OVERVIEW_FIXTURE, FIELDING_OVERVIEW_FIXTURE } from "../../test/battingFixtures";
import { BOWLING_ANALYTICS_OVERVIEW_FIXTURE, BOWLING_DISCIPLINE_FIXTURE, BOWLING_INNINGS_FIXTURE, BOWLING_SEASONS_FIXTURE, bowlingDetailFixture } from "../../test/bowlingFixtures";
import { createAxiosError, createDeferred } from "../../test/fixtures";

const suffixes = ["seasons", "opponents", "venues", "innings-type", "wicket-types", "discipline", "best-performances", "innings"];
const path = (suffix) => `/players/ba607b88/bowling/${suffix}`;
function Nav() { const navigate = useNavigate(); return <button onClick={() => navigate("/players/second?tab=bowling")}>Second player</button>; }
function renderBowling(route = "/players/ba607b88?tab=bowling") { return render(<MemoryRouter initialEntries={[route]}><Nav /><Routes><Route path="/players/:playerId" element={<PlayerProfile />} /></Routes></MemoryRouter>); }
function mockApi(overrides = {}) {
  const calls = [];
  vi.spyOn(api, "get").mockImplementation((url, config) => {
    calls.push({ url, signal: config.signal });
    const p = url.split("?")[0]; const id = decodeURIComponent(p.split("/")[2]);
    if (overrides[p]) return overrides[p]({ url, signal: config.signal, calls });
    if (p.endsWith("/batting/overview")) return Promise.resolve({ data: { ...BATTING_OVERVIEW_FIXTURE, player_id: id } });
    if (p.endsWith("/bowling/overview")) return Promise.resolve({ data: { ...BOWLING_ANALYTICS_OVERVIEW_FIXTURE, player_id: id } });
    if (p.endsWith("/fielding/overview")) return Promise.resolve({ data: { ...FIELDING_OVERVIEW_FIXTURE, player_id: id } });
    const fixture = bowlingDetailFixture(p) ?? formDetailFixture(p); if (fixture) return Promise.resolve({ ...fixture, data: Array.isArray(fixture.data) ? fixture.data : { ...fixture.data, player_id: id } });
    throw new Error(`Unexpected API URL: ${url}`);
  });
  return calls;
}
const history = () => screen.getByRole("region", { name: "Bowling innings history" });
describe("Player bowling analytics", () => {
  it("activates only eight detailed bowling routes and reuses one overview", async () => {
    const calls = mockApi(); renderBowling();
    expect(await screen.findByRole("heading", { name: "Season-Wise Bowling Performance" })).toBeInTheDocument();
    await waitFor(() => expect(calls).toHaveLength(11));
    expect(calls.filter(({ url }) => url.endsWith("/bowling/overview"))).toHaveLength(1);
    for (const suffix of suffixes) expect(calls.filter(({ url }) => url.startsWith(path(suffix) + "?"))).toHaveLength(1);
    expect(calls.every(({ url }) => !/matchups|phases|\/bowling\/form(?:\?|$)|\/batting\/(?!overview)|\/fielding\/(?!overview)/.test(url))).toBe(true);
  });
  it("renders overs notation, null ratios, separate delivery counts and wicket categories", async () => {
    mockApi(); renderBowling();
    const kpis = await screen.findByRole("region", { name: "Career bowling KPIs" });
    expect(within(kpis).getByText("2.4")).toBeInTheDocument();
    expect(within(kpis).getByText("2/14")).toBeInTheDocument();
    expect(within(kpis).getByText("7.33")).toBeInTheDocument();
    expect(await screen.findByRole("img", { name: /wickets on the left axis and economy on the right axis/ })).toBeInTheDocument();
    const discipline = screen.getByRole("heading", { name: "Bowling Discipline" }).closest("section");
    expect(within(discipline).getByText("19")).toBeInTheDocument();
    expect(within(discipline).getByText("84.21%")).toBeInTheDocument();
    expect(within(discipline).getByText("18.75%")).toBeInTheDocument();
    expect(within(discipline).getByText("Wide deliveries")).toBeInTheDocument();
    expect(within(discipline).getByText("Wide runs")).toBeInTheDocument();
    expect(within(discipline).getByText("No-ball deliveries")).toBeInTheDocument();
    expect(within(discipline).getByText("No-ball runs")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Wicket type statistics" })).getByText("caught and bowled")).toBeInTheDocument();
    const best = screen.getByRole("region", { name: "Best bowling performance statistics" });
    expect(within(best).getAllByText("Scorecard")).toHaveLength(2);
    expect(within(best).getAllByText("Scorecard")[0].getAttribute("href")).toBe("/matches/1001");
    expect(await within(history()).findByText("Shortened")).toBeInTheDocument();
  });
  it("keeps career overview fixed while shortened scope changes only eight detail requests", async () => {
    const calls = mockApi(); renderBowling(); await screen.findByRole("heading", { name: "Bowling Discipline" });
    await userEvent.click(screen.getByRole("checkbox", { name: "Include shortened innings" }));
    await waitFor(() => expect(calls.filter(({ url }) => url.includes("include_shortened=false"))).toHaveLength(8));
    expect(calls.filter(({ url }) => url.endsWith("/bowling/overview"))).toHaveLength(1);
    expect(screen.getByText(/All-career KPIs above do not change/)).toBeInTheDocument();
  });
  it("uses URL filters, sort, limits, page reset and distinct bowling namespace", async () => {
    const calls = mockApi({ [path("innings")]: ({ url }) => { const skip = Number(new URLSearchParams(url.split("?")[1]).get("skip")); return Promise.resolve({ data: Array.from({ length: skip ? 5 : 25 }, (_, i) => ({ ...BOWLING_INNINGS_FIXTURE[0], match_id: 2000 + skip + i })), headers: { "x-total-count": "30" } }); } });
    renderBowling("/players/ba607b88?tab=bowling&bat_season=2020"); await screen.findByRole("navigation", { name: "Pagination" });
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await userEvent.click(within(history()).getByText("Innings filters"));
    await userEvent.selectOptions(screen.getByLabelText("Season"), "2025");
    await userEvent.selectOptions(screen.getByLabelText("Opponent"), "Mumbai Indians");
    await userEvent.selectOptions(screen.getByLabelText("Venue"), "Wankhede Stadium");
    await userEvent.selectOptions(screen.getByLabelText("Innings type"), "defending");
    await userEvent.type(screen.getByLabelText("Minimum wickets"), "2");
    await userEvent.selectOptions(screen.getByLabelText("Sort by date"), "asc");
    await userEvent.selectOptions(screen.getByLabelText("Best performance season"), "2025");
    await userEvent.selectOptions(screen.getByLabelText("Best performance limit"), "5");
    const latest = new URLSearchParams(calls.filter(({ url }) => url.startsWith(path("innings") + "?")).at(-1).url.split("?")[1]);
    expect(Object.fromEntries(latest)).toMatchObject({ skip: "0", limit: "25", sort: "asc", season: "2025", opponent: "Mumbai Indians", venue: "Wankhede Stadium", innings_type: "defending", min_wickets: "2" });
    expect(calls.some(({ url }) => url.startsWith(path("best-performances") + "?") && url.includes("limit=5") && url.includes("season=2025"))).toBe(true);
    expect(calls.some(({ url }) => url.includes("bat_season"))).toBe(false);
  });
  it.each([undefined, "bad"])("rejects %s X-Total-Count", async (header) => {
    mockApi({ [path("innings")]: () => Promise.resolve({ data: BOWLING_INNINGS_FIXTURE, headers: header === undefined ? {} : { "x-total-count": header } }) }); renderBowling();
    const section = await screen.findByRole("region", { name: "Bowling innings history" });
    expect(await within(section).findByText("Invalid innings pagination response. Please retry.")).toBeInTheDocument();
  });
  it.each(suffixes)("isolates %s failure and retries just that section", async (suffix) => {
    let attempts = 0; const calls = mockApi({ [path(suffix)]: () => ++attempts === 1 ? Promise.reject(createAxiosError(500)) : Promise.resolve(bowlingDetailFixture(path(suffix))) }); renderBowling();
    const alert = await screen.findByText("Unable to load data. Please try again."); const section = alert.closest("section");
    await userEvent.click(within(section).getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(attempts).toBe(2));
    expect(calls.filter(({ url }) => url.startsWith(path(suffix) + "?"))).toHaveLength(2);
  });
  it("aborts all detail requests on tab exit and ignores stale filtered responses", async () => {
    const pending = createDeferred(); const calls = mockApi(Object.fromEntries(suffixes.map((suffix) => [path(suffix), () => pending.promise])));
    renderBowling(); await screen.findByRole("heading", { name: "Season-Wise Bowling Performance" });
    await userEvent.click(screen.getByRole("tab", { name: "Form & Consistency" }));
    const detailed = calls.filter(({ url }) => suffixes.some((suffix) => url.startsWith(path(suffix) + "?")));
    expect(detailed).toHaveLength(8); expect(detailed.every(({ signal }) => signal.aborted)).toBe(true);
    await act(async () => pending.resolve({ data: BOWLING_SEASONS_FIXTURE }));
    expect(screen.queryByRole("region", { name: "Season bowling statistics" })).not.toBeInTheDocument();
  });
  it("switches players and leaves old detail requests aborted", async () => {
    const pending = createDeferred(); const calls = mockApi({ [path("seasons")]: () => pending.promise }); renderBowling();
    await screen.findByRole("heading", { name: "Season-Wise Bowling Performance" });
    await userEvent.click(screen.getByRole("button", { name: "Second player" }));
    expect(await screen.findByText("Player ID: second")).toBeInTheDocument();
    expect(calls.find(({ url }) => url.startsWith(path("seasons") + "?")).signal.aborted).toBe(true);
    expect(calls.some(({ url }) => url.startsWith("/players/second/bowling/innings?"))).toBe(true);
  });
  it("renders an empty bowling career and empty filtered history", async () => {
    const zeroCounts = { innings: 0, matches_bowled: 0, legal_balls: 0, total_deliveries: 0, runs_conceded: 0, wickets: 0, maidens: 0, dot_balls: 0, strict_dot_balls: 0, fours_conceded: 0, sixes_conceded: 0, wides_balls: 0, wides_runs: 0, noballs_balls: 0, noballs_runs: 0 };
    const nullRatios = { average: null, economy: null, strike_rate: null, dot_ball_percentage: null, strict_dot_ball_percentage: null, boundary_ball_pct_conceded: null };
    mockApi({ [path("overview")]: () => Promise.resolve({ data: { ...BOWLING_OVERVIEW_FIXTURE, ...zeroCounts, ...nullRatios, overs: "0.0", best_bowling: null, best_wickets: null, best_runs_conceded: null, best_legal_balls: null, best_overs: null, best_match_id: null } }), ...Object.fromEntries(suffixes.filter((s) => !["discipline", "wicket-types", "innings"].includes(s)).map((s) => [path(s), () => Promise.resolve({ data: [] })])), [path("discipline")]: () => Promise.resolve({ data: { ...BOWLING_DISCIPLINE_FIXTURE, ...zeroCounts, ...nullRatios, illegal_deliveries: 0, legal_delivery_percentage: null, wide_delivery_percentage: null, noball_delivery_percentage: null } }), [path("wicket-types")]: () => Promise.resolve({ data: { ...BOWLING_DISCIPLINE_FIXTURE, innings: 0, wickets: 0, breakdown: [] } }), [path("innings")]: () => Promise.resolve({ data: [], headers: { "x-total-count": "0" } }) });
    renderBowling(); const kpis = await screen.findByRole("region", { name: "Career bowling KPIs" }); expect(within(kpis).getAllByText("–").length).toBeGreaterThan(0); expect(await within(history()).findByText("No bowling innings match these filters.")).toBeInTheDocument();
  });
  it("shows zero wickets with legal balls and undefined wicket ratios", async () => {
    mockApi({ [path("overview")]: () => Promise.resolve({ data: BOWLING_OVERVIEW_FIXTURE }) });
    renderBowling(); const kpis = await screen.findByRole("region", { name: "Career bowling KPIs" });
    expect(within(kpis).getByText("0/14")).toBeInTheDocument();
    expect(within(kpis).getByText("2.4")).toBeInTheDocument();
    expect(within(kpis).getAllByText("–").length).toBeGreaterThan(0);
  });
  it("rejects invalid URL filter values and preserves batting filter parameters", async () => {
    const calls = mockApi(); renderBowling("/players/ba607b88?tab=bowling&bat_sort=asc&bowl_season=bad&bowl_innings_type=chasing&bowl_min_wickets=99&bowl_sort=wrong&bowl_best_limit=500");
    await screen.findByRole("heading", { name: "Detailed Bowling Innings History" });
    const query = new URLSearchParams(calls.find(({ url }) => url.startsWith(path("innings") + "?")).url.split("?")[1]);
    expect(Object.fromEntries(query)).toEqual({ skip: "0", limit: "25", sort: "desc", include_shortened: "true" });
    expect(calls.find(({ url }) => url.startsWith(path("best-performances") + "?")).url).toContain("limit=10");
    await userEvent.click(within(history()).getByText("Innings filters"));
    await userEvent.selectOptions(screen.getByLabelText("Sort by date"), "asc");
    expect(calls.every(({ url }) => !url.includes("bat_sort"))).toBe(true);
  });
  it("ignores a stale season response after the shortened filter changes", async () => {
    const pending = createDeferred();
    const calls = mockApi({ [path("seasons")]: ({ url }) => url.includes("include_shortened=true") ? pending.promise : Promise.resolve({ data: [{ ...BOWLING_SEASONS_FIXTURE[0], season: "2020" }] }) });
    renderBowling(); await screen.findByRole("heading", { name: "Season-Wise Bowling Performance" });
    await userEvent.click(screen.getByRole("checkbox", { name: "Include shortened innings" }));
    const table = await screen.findByRole("region", { name: "Season bowling statistics" });
    expect(within(table).getByText("2020")).toBeInTheDocument();
    expect(calls.find(({ url }) => url.startsWith(path("seasons") + "?include_shortened=true")).signal.aborted).toBe(true);
    await act(async () => pending.resolve({ data: BOWLING_SEASONS_FIXTURE }));
    expect(within(table).queryByText("2024")).not.toBeInTheDocument();
  });
});
