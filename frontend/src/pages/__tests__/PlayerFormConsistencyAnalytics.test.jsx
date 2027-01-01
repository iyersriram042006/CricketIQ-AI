import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import api from "../../services/api";
import PlayerProfile from "../PlayerProfile";
import { BATTING_OVERVIEW_FIXTURE, BOWLING_OVERVIEW_FIXTURE, FIELDING_OVERVIEW_FIXTURE } from "../../test/battingFixtures";
import { BATTING_FORM_FIXTURE, BATTING_CONSISTENCY_FIXTURE, BOWLING_CONSISTENCY_FIXTURE, formDetailFixture } from "../../test/formFixtures";
import { createAxiosError, createDeferred } from "../../test/fixtures";
import { advancedFixture } from "../../test/advancedFixtures";
import { chronologicalForm } from "../../components/player-profile/formContracts";
const path = (role, part) => `/players/ba607b88/${role}/${part}`;
function Nav() { const navigate = useNavigate(); return <button onClick={() => navigate("/players/second?tab=form")}>Second player</button>; }
function renderForm(route = "/players/ba607b88?tab=form") { return render(<MemoryRouter initialEntries={[route]}><Nav /><Routes><Route path="/players/:playerId" element={<PlayerProfile />} /></Routes></MemoryRouter>); }
function mockApi(overrides = {}) {
  const calls = []; vi.spyOn(api, "get").mockImplementation((url, config) => {
    calls.push({ url, signal: config.signal }); const p = url.split("?")[0]; const id = decodeURIComponent(p.split("/")[2]);
    if (overrides[p]) return overrides[p]({ url, signal: config.signal, calls });
    if (p.endsWith("/batting/overview")) return Promise.resolve({ data: { ...BATTING_OVERVIEW_FIXTURE, player_id: id } });
    if (p.endsWith("/bowling/overview")) return Promise.resolve({ data: { ...BOWLING_OVERVIEW_FIXTURE, player_id: id } });
    if (p.endsWith("/fielding/overview")) return Promise.resolve({ data: { ...FIELDING_OVERVIEW_FIXTURE, player_id: id } });
    const fixture = formDetailFixture(p) ?? advancedFixture(p); if (fixture) return Promise.resolve({ ...fixture, data: Array.isArray(fixture.data) ? fixture.data : { ...fixture.data, player_id: id } });
    throw new Error(`Unexpected ${url}`);
  }); return calls;
}
describe("Player form and consistency analytics", () => {
  it("requests only batting form and consistency by default, with independent backend defaults", async () => {
    const calls = mockApi(); renderForm(); await screen.findByRole("heading", { name: "Player Form & Consistency" });
    await waitFor(() => expect(calls).toHaveLength(5));
    expect(calls.filter(({ url }) => url.startsWith(path("batting", "form") + "?"))).toHaveLength(1);
    expect(calls.filter(({ url }) => url.startsWith(path("batting", "consistency") + "?"))).toHaveLength(1);
    expect(calls.every(({ url }) => !/\/bowling\/(form|consistency)|matchups|phases/.test(url))).toBe(true);
    expect(calls.find(({ url }) => url.includes("/batting/form?")).url).toContain("limit=10&include_shortened=true");
    expect(calls.find(({ url }) => url.includes("/batting/consistency?")).url).not.toContain("recent_innings");
  });
  it("renders not-out score, context, historical rolling values and chronological chart data", async () => {
    mockApi(); renderForm(); const recent = await screen.findByRole("region", { name: "Recent form" });
    expect((await within(recent).findAllByText("75*")).length).toBeGreaterThan(0);
    expect(within(recent).getAllByText("40").length).toBeGreaterThan(0);
    expect(within(recent).getAllByText("50").length).toBeGreaterThan(0);
    expect(BATTING_FORM_FIXTURE.at(-1).rolling_10).toBeNull();
    expect(BATTING_FORM_FIXTURE[0].rolling_10.mean_runs_per_innings).toBe(30);
    expect(within(recent).getByRole("img", { name: /Chronological batting innings/ })).toBeInTheDocument();
    expect(within(recent).getByRole("list", { name: "Chart series" })).toHaveTextContent("Individual runsRolling five meanRolling ten mean");
    const table = within(recent).getByRole("region", { name: "Detailed form innings" });
    expect(within(table).getByText("Not out")).toBeInTheDocument();
    expect(within(table).getAllByRole("link", { name: "Scorecard" })[0]).toHaveAttribute("href", "/matches/1012");
  });
  it("shows population deviation, quartiles, distinct mean and average, and overlapping thresholds", async () => {
    mockApi(); renderForm(); const section = await screen.findByRole("region", { name: "Consistency" });
    expect(await within(section).findByText("31.82")).toBeInTheDocument(); expect(within(section).getAllByText("29.17").length).toBeGreaterThan(0);
    expect(within(section).getAllByText("18.91").length).toBeGreaterThan(0);
    expect(within(section).getByRole("img", { name: /Q1 18.75, median 27.5, Q3 36.25/ })).toBeInTheDocument();
    expect(within(section).getByText(/30\+ includes 50\+ and 100\+/)).toBeInTheDocument();
  });
  it("changes the form history without refetching consistency, and vice versa", async () => {
    const calls = mockApi(); renderForm(); await screen.findByRole("heading", { name: "Player Form & Consistency" });
    await userEvent.selectOptions(screen.getByLabelText("Form history"), "20");
    await waitFor(() => expect(calls.filter(({ url }) => url.startsWith(path("batting", "form") + "?"))).toHaveLength(2));
    expect(calls.filter(({ url }) => url.startsWith(path("batting", "consistency") + "?"))).toHaveLength(1);
    await userEvent.selectOptions(screen.getByLabelText("Consistency cohort"), "50");
    await waitFor(() => expect(calls.filter(({ url }) => url.startsWith(path("batting", "consistency") + "?"))).toHaveLength(2));
    expect(calls.filter(({ url }) => url.startsWith(path("batting", "form") + "?"))).toHaveLength(2);
    expect(calls.at(-1).url).toContain("recent_innings=50");
  });
  it("refreshes both selected-role requests when shortened innings scope changes", async () => {
    const calls = mockApi(); renderForm(); await screen.findByRole("heading", { name: "Player Form & Consistency" });
    await userEvent.click(screen.getByRole("checkbox", { name: "Include shortened innings" }));
    await waitFor(() => expect(calls.filter(({ url }) => url.includes("include_shortened=false"))).toHaveLength(2));
    expect(calls.filter(({ url }) => url.endsWith("/batting/overview"))).toHaveLength(1);
  });
  it("switches roles and renders wicketless, zero-legal-ball bowling plus separate economy metrics", async () => {
    const calls = mockApi(); renderForm(); await screen.findByRole("heading", { name: "Player Form & Consistency" });
    await userEvent.selectOptions(screen.getByLabelText("Form role"), "bowling");
    expect(await screen.findByRole("img", { name: /Chronological bowling innings/ })).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Chart series" })).toHaveTextContent("Individual wicketsRolling five meanRolling ten mean");
    const recent = screen.getByRole("region", { name: "Recent form" }); expect(within(recent).getAllByText("0.0").length).toBeGreaterThan(0);
    const consistency = screen.getByRole("region", { name: "Consistency" });
    expect(within(consistency).getByText("5.05")).toBeInTheDocument(); expect(within(consistency).getByText("Economy sample size")).toBeInTheDocument();
    expect(within(consistency).getByRole("img", { name: /Wicket quartile summary/ })).toBeInTheDocument();
    expect(calls.some(({ url }) => url.includes("/bowling/form?"))).toBe(true);
    expect(calls.some(({ url }) => url.includes("/bowling/consistency?"))).toBe(true);
  });
  it("rejects invalid URL values and keeps other tab namespaces out of requests", async () => {
    const calls = mockApi(); renderForm("/players/ba607b88?tab=form&form_limit=100&form_cohort=0&form_role=invalid&bat_sort=asc&phase_role=bowling");
    await screen.findByRole("heading", { name: "Player Form & Consistency" });
    expect(calls.find(({ url }) => url.includes("/batting/form?")).url).toContain("limit=10");
    expect(calls.find(({ url }) => url.includes("/batting/consistency?")).url).not.toContain("recent_innings");
    expect(calls.every(({ url }) => !url.includes("bat_sort") && !url.includes("phase_role"))).toBe(true);
  });
  it.each(["form", "consistency"])("isolates %s failure and retries only that section", async (part) => {
    let attempts = 0; const calls = mockApi({ [path("batting", part)]: () => ++attempts === 1 ? Promise.reject(createAxiosError(500)) : Promise.resolve(formDetailFixture(path("batting", part))) }); renderForm();
    const alert = await screen.findByText("Unable to load data. Please try again."); await userEvent.click(within(alert.closest("section")).getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(attempts).toBe(2)); expect(calls.filter(({ url }) => url.startsWith(path("batting", part) + "?"))).toHaveLength(2);
  });
  it("handles empty form and empty consistency independently", async () => {
    mockApi({ [path("batting", "form")]: () => Promise.resolve({ data: [] }), [path("batting", "consistency")]: () => Promise.resolve({ data: { ...BATTING_CONSISTENCY_FIXTURE, sample_size: 0, mean_runs_per_innings: null, median_runs: null, stddev_runs_pop: null, q1_runs: null, q3_runs: null, iqr_runs: null, min_runs: null, max_runs: null, ducks: 0, duck_percentage: null, thirty_plus: 0, thirty_plus_percentage: null, fifty_plus: 0, fifty_plus_percentage: null, hundred_plus: 0, hundred_plus_percentage: null, not_outs: 0, average: null, strike_rate: null } }) }); renderForm();
    expect(await screen.findByText("No recent form available.")).toBeInTheDocument(); expect(screen.getByText("No consistency available.")).toBeInTheDocument();
  });
  it("aborts old role requests on role change and ignores stale results", async () => {
    const pending = createDeferred(); const calls = mockApi({ [path("batting", "form")]: () => pending.promise }); renderForm(); await screen.findByRole("heading", { name: "Player Form & Consistency" });
    await userEvent.selectOptions(screen.getByLabelText("Form role"), "bowling");
    expect(calls.find(({ url }) => url.startsWith(path("batting", "form") + "?")).signal.aborted).toBe(true);
    await act(async () => pending.resolve({ data: BATTING_FORM_FIXTURE }));
    expect(screen.getByRole("img", { name: /Chronological bowling innings/ })).toBeInTheDocument();
  });
  it("aborts requests on tab exit and requests a new player's data without leakage", async () => {
    const pending = createDeferred(); const calls = mockApi({ [path("batting", "form")]: () => pending.promise }); renderForm(); await screen.findByRole("heading", { name: "Player Form & Consistency" });
    await userEvent.click(screen.getByRole("tab", { name: "Matchups" }));
    expect(calls.find(({ url }) => url.startsWith(path("batting", "form") + "?")).signal.aborted).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Second player" }));
    expect(await screen.findByText("Player ID: second")).toBeInTheDocument();
  });
  it("uses quartile geometry safely when all summary values are zero", async () => {
    mockApi({ [path("bowling", "consistency")]: () => Promise.resolve({ data: { ...BOWLING_CONSISTENCY_FIXTURE, q1_wickets: 0, median_wickets: 0, q3_wickets: 0, iqr_wickets: 0 } }) }); renderForm("/players/ba607b88?tab=form&form_role=bowling");
    expect(await screen.findByRole("img", { name: /Wicket quartile summary: Q1 0, median 0, Q3 0/ })).toBeInTheDocument();
  });
  it("keeps the API's newest-first order for the table while chart input is chronological", () => {
    expect(BATTING_FORM_FIXTURE.map((row) => row.match_id)).toEqual([1012, 1011, 1010, 1009, 1008, 1007, 1006, 1005, 1004, 1003]);
    expect(chronologicalForm(BATTING_FORM_FIXTURE).map((row) => row.match_id)).toEqual([1003, 1004, 1005, 1006, 1007, 1008, 1009, 1010, 1011, 1012]);
    expect(BATTING_FORM_FIXTURE[2].rolling_10).not.toBeNull();
    expect(BATTING_FORM_FIXTURE.map((row) => row.match_id)[0]).toBe(1012);
  });
  it("defaults to bowling only after confirmed activity when batting innings are absent", async () => {
    const pending = createDeferred(); const calls = mockApi({
      [path("batting", "overview")]: () => Promise.resolve({ data: { ...BATTING_OVERVIEW_FIXTURE, innings: 0 } }),
      [path("bowling", "overview")]: () => pending.promise,
    });
    renderForm(); await screen.findByText("Loading bowling activity...");
    expect(calls.some(({ url }) => /\/(form|consistency)\?/.test(url))).toBe(false);
    await act(async () => pending.resolve({ data: BOWLING_OVERVIEW_FIXTURE }));
    await waitFor(() => expect(calls.some(({ url }) => url.includes("/bowling/form?"))).toBe(true));
    expect(calls.some(({ url }) => url.includes("/batting/form?"))).toBe(false);
  });
  it("aborts both pending section requests on unmount", async () => {
    const pending = createDeferred(); const calls = mockApi({
      [path("batting", "form")]: () => pending.promise,
      [path("batting", "consistency")]: () => pending.promise,
    });
    const { unmount } = renderForm(); await screen.findByRole("heading", { name: "Player Form & Consistency" });
    unmount();
    expect(calls.filter(({ url }) => /\/batting\/(form|consistency)\?/.test(url)).map(({ signal }) => signal.aborted)).toEqual([true, true]);
  });
});
