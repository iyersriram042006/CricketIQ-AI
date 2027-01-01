import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import api from "../../services/api";
import PlayerProfile from "../PlayerProfile";
import { BATTING_OVERVIEW_FIXTURE, BOWLING_OVERVIEW_FIXTURE, FIELDING_OVERVIEW_FIXTURE } from "../../test/battingFixtures";
import { BATTING_MATCHUPS_FIXTURE, BATTING_PHASES_FIXTURE, BOWLING_PHASES_FIXTURE, advancedFixture } from "../../test/advancedFixtures";
import { createAxiosError, createDeferred } from "../../test/fixtures";
function Nav() { const navigate = useNavigate(); return <button onClick={() => navigate("/players/second?tab=matchups")}>Second player</button>; }
function renderProfile(route) { return render(<MemoryRouter initialEntries={[route]}><Nav /><Routes><Route path="/players/:playerId" element={<PlayerProfile />} /></Routes></MemoryRouter>); }
function mockApi(overrides = {}) {
  const calls = []; vi.spyOn(api, "get").mockImplementation((url, config) => {
    calls.push({ url, signal: config.signal }); const path = url.split("?")[0]; const id = decodeURIComponent(path.split("/")[2]);
    if (overrides[path]) return overrides[path]({ url, signal: config.signal, calls });
    if (path.endsWith("/batting/overview")) return Promise.resolve({ data: { ...BATTING_OVERVIEW_FIXTURE, player_id: id } });
    if (path.endsWith("/bowling/overview")) return Promise.resolve({ data: { ...BOWLING_OVERVIEW_FIXTURE, player_id: id } });
    if (path.endsWith("/fielding/overview")) return Promise.resolve({ data: { ...FIELDING_OVERVIEW_FIXTURE, player_id: id } });
    const fixture = advancedFixture(path); if (fixture) return Promise.resolve({ ...fixture, data: Array.isArray(fixture.data) ? fixture.data : { ...fixture.data, player_id: id } });
    if (path === "/players/search") return Promise.resolve({ data: [{ player_id: "opp-1", player_name: "Same Name" }, { player_id: "opp-2", player_name: "Same Name" }] });
    throw new Error(`Unexpected ${url}`);
  }); return calls;
}
const battingMatchups = "/players/ba607b88/batting/matchups";
const bowlingMatchups = "/players/ba607b88/bowling/matchups";
const battingPhases = "/players/ba607b88/batting/phases";
const bowlingPhases = "/players/ba607b88/bowling/phases";
describe("Matchups and phases analytics", () => {
  it("defaults to batting and requests only its matchup role with backend min_balls=0", async () => {
    const calls = mockApi(); renderProfile("/players/ba607b88?tab=matchups"); await screen.findByRole("heading", { name: "Player Matchup Analysis" });
    await waitFor(() => expect(calls).toHaveLength(4));
    expect(calls.filter(({ url }) => url.startsWith(battingMatchups + "?"))).toHaveLength(1);
    expect(calls.some(({ url }) => url.startsWith(bowlingMatchups) || url.includes("/phases") || url.includes("/form"))).toBe(false);
    expect(new URLSearchParams(calls.at(-1).url.split("?")[1]).get("min_balls")).toBe("0");
  });
  it("shows duplicate opponent names with distinct canonical profile links and sample tiers", async () => {
    mockApi(); renderProfile("/players/ba607b88?tab=matchups");
    const table = await screen.findByRole("region", { name: "Detailed opponent matchup statistics" });
    const links = within(table).getAllByRole("link", { name: "Same Name" }); expect(links).toHaveLength(2);
    expect(links.map((link) => link.getAttribute("href"))).toEqual(["/players/opp-1", "/players/opp-2"]);
    expect(within(table).getByText("Very small (<12)")).toBeInTheDocument(); expect(within(table).getByText("Small (12–29)")).toBeInTheDocument();
    expect(within(table).getAllByText("–").length).toBeGreaterThan(0);
    expect(screen.getByRole("img", { name: /Current-page first 2 opponents/ })).toBeInTheDocument();
  });
  it("switches role, normalizes incompatible sort and opponent filters, and preserves other namespaces", async () => {
    const calls = mockApi(); renderProfile("/players/ba607b88?tab=matchups&bat_sort=asc&phase_role=bowling&matchup_sort=strike_rate&matchup_opponent_id=opp-1");
    await screen.findByRole("heading", { name: "Player Matchup Analysis" });
    await userEvent.selectOptions(screen.getByLabelText("Matchup role"), "bowling");
    const query = new URLSearchParams(calls.filter(({ url }) => url.startsWith(bowlingMatchups + "?")).at(-1).url.split("?")[1]);
    expect(query.get("sort")).toBe("wickets"); expect(query.has("opponent_id")).toBe(false); expect(query.get("min_balls")).toBe("0");
    expect(calls.every(({ url }) => !url.includes("bat_sort") && !url.includes("phase_role"))).toBe(true);
  });
  it("uses server pagination and resets the page when sorting changes", async () => {
    const calls = mockApi({ [battingMatchups]: ({ url }) => { const skip = Number(new URLSearchParams(url.split("?")[1]).get("skip")); return Promise.resolve({ data: Array.from({ length: skip ? 5 : 25 }, (_, i) => ({ ...BATTING_MATCHUPS_FIXTURE[0], opponent_id: `opp-${skip + i}` })), headers: { "x-total-count": "30" } }); } });
    renderProfile("/players/ba607b88?tab=matchups"); await screen.findByRole("navigation", { name: "Pagination" }); await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => expect(calls.some(({ url }) => url.includes("skip=25"))).toBe(true)); await userEvent.selectOptions(screen.getByLabelText("Sort by"), "dismissals");
    const query = new URLSearchParams(calls.filter(({ url }) => url.startsWith(battingMatchups + "?")).at(-1).url.split("?")[1]); expect(query.get("skip")).toBe("0"); expect(query.get("sort")).toBe("dismissals");
  });
  it.each([undefined, "bad"])("rejects %s matchup count", async (header) => {
    mockApi({ [battingMatchups]: () => Promise.resolve({ data: BATTING_MATCHUPS_FIXTURE, headers: header === undefined ? {} : { "x-total-count": header } }) }); renderProfile("/players/ba607b88?tab=matchups"); expect(await screen.findByText("Invalid matchup pagination response. Please retry.")).toBeInTheDocument();
  });
  it("isolates matchup failure and retries", async () => {
    let attempts = 0; const calls = mockApi({ [battingMatchups]: () => ++attempts === 1 ? Promise.reject(createAxiosError(500)) : Promise.resolve(advancedFixture(battingMatchups)) }); renderProfile("/players/ba607b88?tab=matchups");
    await userEvent.click(await screen.findByRole("button", { name: "Retry" })); await waitFor(() => expect(attempts).toBe(2)); expect(calls.filter(({ url }) => url.startsWith(battingMatchups + "?"))).toHaveLength(2);
  });
  it("loads only batting phases and labels player squad-listed match cohort metadata", async () => {
    const calls = mockApi(); renderProfile("/players/ba607b88?tab=phases");
    expect(await screen.findByRole("heading", { name: "Eligible full-20-over innings cohort" })).toBeInTheDocument();
    expect(screen.getByText(/These counts cover innings in matches where this player was squad-listed, within the selected season or across all seasons. They are not limited to innings in which the player batted or bowled./)).toBeInTheDocument();
    expect(screen.getByText("Powerplay trailing-zero expansion cases")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Detailed phase statistics" })).toBeInTheDocument();
    expect(calls.filter(({ url }) => url === battingPhases)).toHaveLength(1);
    expect(calls.some(({ url }) => url.startsWith(bowlingPhases) || url.includes("include_shortened") || url.includes("/matchups"))).toBe(false);
  });
  it("reserves the phase cohort and comparison layout during a delayed phase response", async () => {
    const pending = createDeferred();
    const calls = mockApi({ [battingPhases]: () => pending.promise });
    renderProfile("/players/ba607b88?tab=phases");
    expect(await screen.findByRole("heading", { name: "Phase-wise Performance" })).toBeInTheDocument();
    const loading = screen.getByText("Loading phase analytics...").closest('[role="status"]');
    expect(loading).toHaveAttribute("aria-busy", "true");
    expect(loading.querySelectorAll("[aria-hidden='true'] .rounded-lg").length).toBeGreaterThan(3);
    expect(screen.getByRole("heading", { name: "Statistical Context" })).toBeInTheDocument();
    expect(calls.filter(({ url }) => url === battingPhases)).toHaveLength(1);
    await act(async () => pending.resolve({ data: BATTING_PHASES_FIXTURE }));
    expect(await screen.findByRole("heading", { name: "Eligible full-20-over innings cohort" })).toBeInTheDocument();
    expect(screen.queryByText("Loading phase analytics...")).not.toBeInTheDocument();
  });
  it("switches phase role and sends only supported season parameter", async () => {
    const calls = mockApi(); renderProfile("/players/ba607b88?tab=phases&phase_season=2025"); await screen.findByRole("heading", { name: "Phase-wise Performance" });
    await userEvent.selectOptions(screen.getByLabelText("Phase role"), "bowling");
    await waitFor(() => expect(calls.some(({ url }) => url.startsWith(bowlingPhases + "?season=2025"))).toBe(true));
    expect(screen.getAllByText("2.0").length).toBeGreaterThan(0); expect(screen.getAllByText("–").length).toBeGreaterThan(0);
  });
  it("retries a failed phase request and handles an empty result", async () => {
    let attempts = 0; mockApi({ [battingPhases]: () => ++attempts === 1 ? Promise.reject(createAxiosError(500)) : Promise.resolve({ data: { ...BATTING_PHASES_FIXTURE, phases: [] } }) }); renderProfile("/players/ba607b88?tab=phases");
    await userEvent.click(await screen.findByRole("button", { name: "Retry" })); expect(await screen.findByText("No phase data for this selection.")).toBeInTheDocument();
  });
  it("cancels old role requests and ignores late results", async () => {
    const pending = createDeferred(); const calls = mockApi({ [battingPhases]: () => pending.promise, [bowlingPhases]: () => Promise.resolve({ data: BOWLING_PHASES_FIXTURE }) }); renderProfile("/players/ba607b88?tab=phases");
    await screen.findByRole("heading", { name: "Phase-wise Performance" }); await userEvent.selectOptions(screen.getByLabelText("Phase role"), "bowling");
    expect(calls.find(({ url }) => url === battingPhases).signal.aborted).toBe(true); await act(async () => pending.resolve({ data: BATTING_PHASES_FIXTURE })); expect(screen.getAllByText("2.0").length).toBeGreaterThan(0);
  });
  it("uses canonical IDs from player search even when display names duplicate", async () => {
    const calls = mockApi(); renderProfile("/players/ba607b88?tab=matchups");
    const search = await screen.findByRole("combobox", { name: "Opponent bowler" });
    await userEvent.type(search, "Same");
    const options = await screen.findAllByRole("option", { name: /Same Name/ });
    expect(options).toHaveLength(2);
    await userEvent.click(options[1]);
    await waitFor(() => expect(calls.some(({ url }) => url.startsWith(battingMatchups + "?") && url.includes("opponent_id=opp-2"))).toBe(true));
    expect(calls.some(({ url }) => url.startsWith("/players/search"))).toBe(true);
  });
  it("validates unsupported URL filters and retains namespaced state across tabs", async () => {
    const calls = mockApi(); renderProfile("/players/ba607b88?tab=matchups&matchup_min_balls=1001&matchup_sort=wickets&matchup_season=bad&matchup_order=sideways&phase_role=bowling");
    await screen.findByRole("heading", { name: "Player Matchup Analysis" });
    const query = new URLSearchParams(calls.find(({ url }) => url.startsWith(battingMatchups + "?")).url.split("?")[1]);
    expect(query.get("min_balls")).toBe("0"); expect(query.get("sort")).toBe("runs"); expect(query.get("order")).toBe("desc"); expect(query.has("season")).toBe(false);
    await userEvent.click(screen.getByRole("tab", { name: "Phases" }));
    expect(screen.getByRole("combobox", { name: "Phase role" })).toHaveValue("bowling");
    await userEvent.click(screen.getByRole("tab", { name: "Matchups" }));
    expect(screen.getByRole("combobox", { name: "Matchup role" })).toHaveValue("batting");
  });
  it("stops old matchup requests on role change and player change", async () => {
    const pending = createDeferred(); const calls = mockApi({ [battingMatchups]: () => pending.promise }); renderProfile("/players/ba607b88?tab=matchups");
    await screen.findByRole("heading", { name: "Player Matchup Analysis" });
    await userEvent.selectOptions(screen.getByLabelText("Matchup role"), "bowling");
    expect(calls.find(({ url }) => url.startsWith(battingMatchups + "?")).signal.aborted).toBe(true);
    await act(async () => pending.resolve({ data: BATTING_MATCHUPS_FIXTURE, headers: { "x-total-count": "2" } }));
    expect(screen.getByRole("region", { name: "Detailed opponent matchup statistics" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Second player" }));
    expect(await screen.findByText("Player ID: second")).toBeInTheDocument();
  });
  it("shows empty matchup results without treating them as an API error", async () => {
    mockApi({ [battingMatchups]: () => Promise.resolve({ data: [], headers: { "x-total-count": "0" } }) }); renderProfile("/players/ba607b88?tab=matchups");
    expect(await screen.findByText("No matchups match these filters.")).toBeInTheDocument();
  });
  it("defaults to bowling only after confirmed bowling activity when batting has none", async () => {
    const bowlingPending = createDeferred(); const calls = mockApi({
      "/players/ba607b88/batting/overview": () => Promise.resolve({ data: { ...BATTING_OVERVIEW_FIXTURE, innings: 0 } }),
      "/players/ba607b88/bowling/overview": () => bowlingPending.promise,
    });
    renderProfile("/players/ba607b88?tab=matchups");
    await screen.findByText("Loading bowling activity...");
    expect(calls.some(({ url }) => url.includes("/matchups"))).toBe(false);
    await act(async () => bowlingPending.resolve({ data: { ...BOWLING_OVERVIEW_FIXTURE, innings: 2 } }));
    await waitFor(() => expect(calls.some(({ url }) => url.startsWith(bowlingMatchups + "?"))).toBe(true));
    expect(calls.some(({ url }) => url.startsWith(battingMatchups + "?"))).toBe(false);
  });
});
