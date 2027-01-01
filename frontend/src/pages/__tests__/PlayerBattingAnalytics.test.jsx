import { formDetailFixture } from "../../test/formFixtures";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import api from "../../services/api";
import PlayerProfile from "../PlayerProfile";
import { BATTING_OVERVIEW_FIXTURE, BOWLING_OVERVIEW_FIXTURE, FIELDING_OVERVIEW_FIXTURE, BATTING_INNINGS_FIXTURE, BATTING_SEASONS_FIXTURE, battingDetailFixture } from "../../test/battingFixtures";
import { createAxiosError, createDeferred } from "../../test/fixtures";

function Nav() {
  const navigate = useNavigate();
  return <button onClick={() => navigate("/players/second?tab=batting")}>Second player</button>;
}
function renderBatting(route = "/players/ba607b88?tab=batting") {
  return render(<MemoryRouter initialEntries={[route]}><Nav /><Routes><Route path="/players/:playerId" element={<PlayerProfile />} /></Routes></MemoryRouter>);
}
function mockApi(overrides = {}) {
  const calls = [];
  vi.spyOn(api, "get").mockImplementation((url, config) => {
    calls.push({ url, signal: config.signal });
    const path = url.split("?")[0];
    const id = decodeURIComponent(path.split("/")[2]);
    if (overrides[path]) return overrides[path]({ url, signal: config.signal, calls });
    if (path.endsWith("/batting/overview")) return Promise.resolve({ data: { ...BATTING_OVERVIEW_FIXTURE, player_id: id } });
    if (path.endsWith("/bowling/overview")) return Promise.resolve({ data: { ...BOWLING_OVERVIEW_FIXTURE, player_id: id } });
    if (path.endsWith("/fielding/overview")) return Promise.resolve({ data: { ...FIELDING_OVERVIEW_FIXTURE, player_id: id } });
    const detail = battingDetailFixture(path) ?? formDetailFixture(path);
    if (detail) return Promise.resolve(detail);
    throw new Error(`Unexpected API URL: ${url}`);
  });
  return calls;
}
const path = (suffix) => `/players/ba607b88/batting/${suffix}`;
const detailedSuffixes = ["seasons", "positions", "dismissals", "innings-type", "opponents", "venues", "innings"];
const history = () => screen.getByRole("region", { name: "Batting innings history" });

describe("Player batting analytics", () => {
  it("requests exactly seven detailed endpoints and reuses the career overview", async () => {
    const calls = mockApi();
    renderBatting();
    expect(await screen.findByRole("heading", { name: "Season-Wise Batting Performance" })).toBeInTheDocument();
    await waitFor(() => expect(calls).toHaveLength(10));
    expect(calls.filter(({ url }) => url.endsWith("/batting/overview"))).toHaveLength(1);
    for (const suffix of detailedSuffixes) expect(calls.filter(({ url }) => url.startsWith(path(suffix) + "?"))).toHaveLength(1);
    expect(calls.every(({ url }) => !/matchups|phases|form|\/bowling\/(?!overview)|\/fielding\/(?!overview)/.test(url))).toBe(true);
    expect(calls.some(({ url }) => url.endsWith("/career"))).toBe(false);
  });
  it("renders contract fields, null ratios, not-out notation and separate dismissal percentages", async () => {
    mockApi();
    renderBatting();
    const kpis = await screen.findByRole("region", { name: "Career batting KPIs" });
    for (const value of ["9,336", "274", "40.42", "134.8", "113*", "844", "316"]) expect(within(kpis).getAllByText(value).length).toBeGreaterThan(0);
    expect(await screen.findByRole("img", { name: /runs on the left axis and strike rate on the right axis/ })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Season batting statistics" })).toBeInTheDocument();
    const positions = screen.getByRole("region", { name: "Batting position statistics" });
    expect(within(positions).getByText("Ambiguous position")).toBeInTheDocument();
    expect(within(positions).getByText("Simultaneous first appearance")).toBeInTheDocument();
    expect(within(positions).getByText("First seen batting")).toBeInTheDocument();
    expect(within(positions).queryByText("ambiguous_simultaneous")).not.toBeInTheDocument();
    expect(within(positions).queryByText("Position null")).not.toBeInTheDocument();
    const dismissals = screen.getByRole("region", { name: "Dismissal type statistics" });
    expect(within(dismissals).getByText("% of dismissals")).toBeInTheDocument();
    expect(within(dismissals).getByText("% of innings")).toBeInTheDocument();
    const caught = within(dismissals).getByText("caught").closest("tr");
    expect(within(caught).getByText("100%")).toBeInTheDocument();
    expect(within(caught).getByText("50%")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Batting First vs Chasing" })).toBeInTheDocument();
    const innings = await screen.findByRole("region", { name: "Detailed batting innings" });
    expect(within(innings).getByText("75*")).toBeInTheDocument();
    expect(within(innings).getByText("Ambiguous")).toBeInTheDocument();
    expect(within(innings).getByText("Shortened")).toBeInTheDocument();
  });
  it("keeps all-career KPIs fixed while shortened-innings scope changes detailed requests", async () => {
    const calls = mockApi();
    renderBatting();
    await screen.findByRole("heading", { name: "Season-Wise Batting Performance" });
    const kpis = screen.getByRole("region", { name: "Career batting KPIs" });
    expect(within(kpis).getByText("9,336")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("checkbox", { name: "Include shortened innings" }));
    await waitFor(() => expect(calls.filter(({ url }) => url.includes("include_shortened=false"))).toHaveLength(7));
    expect(calls.filter(({ url }) => url.endsWith("/batting/overview"))).toHaveLength(1);
    expect(within(kpis).getByText("9,336")).toBeInTheDocument();
    expect(screen.getByText(/All-career KPIs above do not change/)).toBeInTheDocument();
  });
  it("applies URL-backed filters, sorting and page reset with backend parameter names", async () => {
    const calls = mockApi({
      [path("innings")]: ({ url }) => {
        const query = new URLSearchParams(url.split("?")[1]);
        const skip = Number(query.get("skip"));
        const rows = skip === 0 ? Array.from({ length: 25 }, (_, index) => ({ ...BATTING_INNINGS_FIXTURE[0], match_id: 2000 + index })) :
          Array.from({ length: 5 }, (_, index) => ({ ...BATTING_INNINGS_FIXTURE[1], match_id: 3000 + index }));
        return Promise.resolve({ data: rows, headers: { "x-total-count": "30" } });
      },
    });
    renderBatting();
    await screen.findByRole("navigation", { name: "Pagination" });
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => expect(calls.some(({ url }) => url.includes("skip=25"))).toBe(true));
    await userEvent.click(within(history()).getByText("Innings filters"));
    await userEvent.selectOptions(screen.getByLabelText("Season"), "2025");
    await userEvent.selectOptions(screen.getByLabelText("Opponent"), "Mumbai Indians");
    await userEvent.selectOptions(screen.getByLabelText("Venue"), "Wankhede Stadium");
    await userEvent.selectOptions(screen.getByLabelText("Innings type"), "chasing");
    await userEvent.selectOptions(screen.getByLabelText("Not-out status"), "true");
    await userEvent.selectOptions(screen.getByLabelText("Dismissal type"), "caught");
    await userEvent.type(screen.getByLabelText("Minimum runs"), "50");
    await userEvent.selectOptions(screen.getByLabelText("Sort by date"), "asc");
    const last = calls.filter(({ url }) => url.startsWith(path("innings") + "?")).at(-1).url;
    const query = new URLSearchParams(last.split("?")[1]);
    expect(Object.fromEntries(query)).toMatchObject({ skip: "0", limit: "25", sort: "asc", season: "2025", opponent: "Mumbai Indians", venue: "Wankhede Stadium", innings_type: "chasing", not_out: "true", dismissal_type: "caught", min_runs: "50" });
    expect(within(screen.getByRole("navigation", { name: "Pagination" })).getByText("Page 1 of 2")).toBeInTheDocument();
  });
  it.each([undefined, "bad"])("rejects %s X-Total-Count", async (header) => {
    mockApi({ [path("innings")]: () => Promise.resolve({ data: BATTING_INNINGS_FIXTURE, headers: header === undefined ? {} : { "x-total-count": header } }) });
    renderBatting();
    const section = await screen.findByRole("region", { name: "Batting innings history" });
    expect(await within(section).findByText("Invalid innings pagination response. Please retry.")).toBeInTheDocument();
    expect(within(history()).queryByRole("navigation", { name: "Pagination" })).not.toBeInTheDocument();
  });
  it("uses the requested server page size and rejects malformed split rows", async () => {
    let seasonAttempts = 0;
    const calls = mockApi({
      [path("seasons")]: () => {
        seasonAttempts += 1;
        return Promise.resolve({ data: seasonAttempts === 1 ? [{ season: "2025", runs: "125" }] : BATTING_SEASONS_FIXTURE });
      },
    });
    renderBatting();
    const seasonSection = (await screen.findByRole("heading", { name: "Season-Wise Batting Performance" })).closest("section");
    expect(await within(seasonSection).findByText("Unable to load data. Please try again.")).toBeInTheDocument();
    await userEvent.click(within(seasonSection).getByRole("button", { name: "Retry" }));
    expect(await within(seasonSection).findByRole("region", { name: "Season batting statistics" })).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Per page" }), "50");
    await waitFor(() => expect(calls.some(({ url }) => url.startsWith(path("innings") + "?") && url.includes("limit=50"))).toBe(true));
    expect(calls.filter(({ url }) => url.endsWith("/batting/overview"))).toHaveLength(1);
  });
  it("rejects an out-of-range page instead of showing a misleading empty page", async () => {
    mockApi();
    renderBatting("/players/ba607b88?tab=batting&bat_page=2");
    const section = await screen.findByRole("region", { name: "Batting innings history" });
    expect(await within(section).findByText("Invalid innings pagination response. Please retry.")).toBeInTheDocument();
  });
  it.each(detailedSuffixes)("isolates %s failure and retries only that section", async (suffix) => {
    let attempts = 0;
    const calls = mockApi({ [path(suffix)]: () => {
      attempts += 1;
      return attempts === 1 ? Promise.reject(createAxiosError(500)) : Promise.resolve(battingDetailFixture(path(suffix)));
    } });
    renderBatting();
    const alert = await screen.findByText("Unable to load data. Please try again.");
    const section = alert.closest("section");
    await userEvent.click(within(section).getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(attempts).toBe(2));
    expect(calls.filter(({ url }) => url.startsWith(path(suffix) + "?"))).toHaveLength(2);
    expect(calls.filter(({ url }) => url.endsWith("/batting/overview"))).toHaveLength(1);
  });
  it("cancels stale filtered responses and requests only the active player", async () => {
    const pending = createDeferred();
    const calls = mockApi({ [path("innings")]: ({ url }) => url.includes("sort=desc") ? pending.promise : Promise.resolve({ data: [], headers: { "x-total-count": "0" } }) });
    renderBatting();
    await screen.findByRole("heading", { name: "Detailed Batting Innings History" });
    await userEvent.click(within(history()).getByText("Innings filters"));
    await userEvent.selectOptions(screen.getByLabelText("Sort by date"), "asc");
    await waitFor(() => expect(calls.some(({ url }) => url.includes("sort=asc"))).toBe(true));
    const old = calls.find(({ url }) => url.includes("sort=desc") && url.includes("/batting/innings"));
    expect(old.signal.aborted).toBe(true);
    await act(async () => pending.resolve({ data: BATTING_INNINGS_FIXTURE, headers: { "x-total-count": "2" } }));
    expect(await within(history()).findByText("No batting innings match these filters.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Second player" }));
    expect(await screen.findByText("Player ID: second")).toBeInTheDocument();
    expect(calls.some(({ url }) => url.startsWith("/players/second/batting/innings?"))).toBe(true);
  });
  it("aborts an old split request and does not show its rows in the new filter scope", async () => {
    const pending = createDeferred();
    const calls = mockApi({ [path("seasons")]: ({ url }) => url.includes("include_shortened=true")
      ? pending.promise : Promise.resolve({ data: [{ ...BATTING_SEASONS_FIXTURE[0], season: "2020" }] }) });
    renderBatting();
    await screen.findByRole("heading", { name: "Season-Wise Batting Performance" });
    await userEvent.click(screen.getByRole("checkbox", { name: "Include shortened innings" }));
    const table = await screen.findByRole("region", { name: "Season batting statistics" });
    expect(within(table).getByText("2020")).toBeInTheDocument();
    const old = calls.find(({ url }) => url.startsWith(path("seasons") + "?include_shortened=true"));
    expect(old.signal.aborted).toBe(true);
    await act(async () => pending.resolve({ data: BATTING_SEASONS_FIXTURE }));
    expect(within(table).getByText("2020")).toBeInTheDocument();
    expect(within(table).queryByText("2024")).not.toBeInTheDocument();
  });
  it("aborts detailed requests when leaving the Batting tab", async () => {
    const calls = mockApi(Object.fromEntries(detailedSuffixes.map((suffix) => [path(suffix), () => new Promise(() => {})])));
    renderBatting();
    await screen.findByRole("heading", { name: "Season-Wise Batting Performance" });
    await userEvent.click(screen.getByRole("tab", { name: "Form & Consistency" }));
    const detailed = calls.filter(({ url }) => detailedSuffixes.some((suffix) => url.startsWith(path(suffix) + "?")));
    expect(detailed).toHaveLength(7);
    expect(detailed.every(({ signal }) => signal.aborted)).toBe(true);
  });
  it("renders an empty eligible batting career and empty filtered history", async () => {
    mockApi({
      [path("overview")]: () => Promise.resolve({ data: {
        ...BATTING_OVERVIEW_FIXTURE, matches: 1, innings: 0, not_outs: 0, dismissals: 0,
        runs: 0, balls_faced: 0, highest_score: null, highest_score_not_out: null,
        average: null, strike_rate: null, hundreds: 0, fifties: 0, thirties: 0,
        ducks: 0, fours: 0, sixes: 0, dot_balls: 0, singles: 0, doubles: 0,
        triples: 0, dot_ball_percentage: null, boundary_percentage: null,
        boundary_run_percentage: null, balls_per_boundary: null,
      } }),
      [path("innings")]: () => Promise.resolve({ data: [], headers: { "x-total-count": "0" } }),
      ...Object.fromEntries(detailedSuffixes.filter((suffix) => suffix !== "innings" && suffix !== "dismissals")
        .map((suffix) => [path(suffix), () => Promise.resolve({ data: [] })])),
      [path("dismissals")]: () => Promise.resolve({ data: {
        player_id: "ba607b88", player_name: "V Kohli", innings: 0, not_outs: 0,
        dismissals: 0, dismissals_percentage_of_innings: null,
        not_outs_percentage_of_innings: null, breakdown: [],
      } }),
    });
    renderBatting();
    const kpis = await screen.findByRole("region", { name: "Career batting KPIs" });
    expect(within(kpis).getAllByText("0").length).toBeGreaterThan(0);
    expect(within(kpis).getAllByText("–").length).toBeGreaterThan(0);
    expect(await within(history()).findByText("No batting innings match these filters.")).toBeInTheDocument();
  });
});
