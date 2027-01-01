import { formDetailFixture } from "../../test/formFixtures";
import { act, render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import api from "../../services/api";
import PlayerProfile from "../PlayerProfile";
import { battingDetailFixture } from "../../test/battingFixtures";
import { fieldingDetailFixture } from "../../test/fieldingFixtures";
import { PLAYER_CAREER_FIXTURE, CAREER_PROGRESSION_FIXTURE, RECENT_INNINGS_FIXTURE, SEASON_STATS_FIXTURE, OPPONENTS_FIXTURE, VENUE_STATS_FIXTURE, createAxiosError, createDeferred } from "../../test/fixtures";
import { buildCareerProgression } from "../../utils/playerProgression";

// Complete mocked overview response shapes follow the three advanced API schemas.
const batting = {
  ...PLAYER_CAREER_FIXTURE,
  dismissals: 230,
  highest_score_not_out: true,
  dot_ball_percentage: 32.6,
  boundary_run_percentage: 56.5,
};
const bowling = {
  player_id: "ba607b88", player_name: "V Kohli", matches: 282,
  innings: 2, matches_bowled: 2, legal_balls: 16, total_deliveries: 16,
  overs: "2.4", runs_conceded: 22, wickets: 0, average: null,
  economy: 8.25, strike_rate: null, maidens: 0, dot_balls: 4,
  strict_dot_balls: 4, dot_ball_percentage: 25, strict_dot_ball_percentage: 25,
  fours_conceded: 2, sixes_conceded: 0, boundary_ball_pct_conceded: 12.5,
  wides_balls: 0, wides_runs: 0, noballs_balls: 0, noballs_runs: 0,
  four_wicket_hauls: 0, five_wicket_hauls: 0, best_wickets: 0,
  best_runs_conceded: 14, best_legal_balls: 10, best_overs: "1.4",
  best_bowling: "0/14", best_match_id: 1,
};
const fielding = {
  player_id: "ba607b88", player_name: "V Kohli", matches: 282,
  matches_with_involvements: 10,
  catches_primary: 10, catches_substitute: 0, catches_cnb: 0, catches_total: 10,
  stumpings_primary: 0, stumpings_substitute: 0, stumpings_total: 0,
  run_outs_solo_primary: 2, run_outs_solo_substitute: 0,
  run_outs_assisted_primary: 0, run_outs_assisted_substitute: 0,
  run_outs_total_primary: 2, run_outs_total_substitute: 0, run_outs_total: 2,
  involvements_primary: 12, involvements_substitute: 0, involvements_total: 12,
};
const substituteBatting = {
  ...batting, player_id: "substitute", player_name: "Sub Fielder",
  matches: 0, innings: 0, not_outs: 0, dismissals: 0, runs: 0,
  balls_faced: 0, highest_score: null, highest_score_not_out: null,
  average: null, strike_rate: null, hundreds: 0, fifties: 0,
  thirties: 0, ducks: 0, fours: 0, sixes: 0, dot_balls: 0,
  dot_ball_percentage: null, boundary_percentage: null,
  boundary_run_percentage: null, balls_per_boundary: null,
  singles: 0, doubles: 0, triples: 0,
};
const substituteBowling = {
  ...bowling, player_id: "substitute", player_name: "Sub Fielder",
  matches: 0, innings: 0, matches_bowled: 0, legal_balls: 0,
  total_deliveries: 0, overs: "0.0", runs_conceded: 0, wickets: 0,
  economy: null, dot_balls: 0, strict_dot_balls: 0,
  dot_ball_percentage: null, strict_dot_ball_percentage: null,
  fours_conceded: 0, boundary_ball_pct_conceded: null,
  best_wickets: null, best_runs_conceded: null, best_legal_balls: null,
  best_overs: null, best_bowling: null, best_match_id: null,
};
const substituteFielding = {
  ...fielding, player_id: "substitute", player_name: "Sub Fielder",
  matches: 0, matches_with_involvements: 1, catches_primary: 0,
  catches_substitute: 1, catches_total: 1, run_outs_solo_primary: 0,
  run_outs_total_primary: 0, run_outs_total: 0,
  involvements_primary: 0, involvements_substitute: 1, involvements_total: 1,
};

function mockEndpoints(overrides = {}) {
  const counts = {};
  const signals = {};
  vi.spyOn(api, "get").mockImplementation((url, config) => {
    counts[url] = (counts[url] ?? 0) + 1;
    signals[url] = config.signal;
    if (overrides[url]) return overrides[url](counts[url], config.signal);
    const detail = battingDetailFixture(url) ?? fieldingDetailFixture(url) ?? formDetailFixture(url);
    if (detail) return Promise.resolve(detail);
    const id = decodeURIComponent(url.split("/")[2]);
    const data = url.endsWith("/batting/overview") ? { ...batting, player_id: id }
      : url.endsWith("/bowling/overview") ? { ...bowling, player_id: id }
      : url.endsWith("/fielding/overview") ? { ...fielding, player_id: id }
      : url.endsWith("/career-progression") ? CAREER_PROGRESSION_FIXTURE
      : url.endsWith("/recent-innings") ? RECENT_INNINGS_FIXTURE
      : url.endsWith("/season-stats") ? SEASON_STATS_FIXTURE
      : url.endsWith("/opponents") ? OPPONENTS_FIXTURE
      : url.endsWith("/venues") ? VENUE_STATS_FIXTURE : null;
    if (data === null) throw new Error(`Unexpected ${url}`);
    return Promise.resolve({ data });
  });
  return { counts, signals };
}
function Navigation() {
  const navigate = useNavigate();
  return <><button onClick={() => navigate(-1)}>Back history</button><button onClick={() => navigate(1)}>Forward history</button><button onClick={() => navigate("/players/second")}>Second player</button></>;
}
function renderProfile(route = "/players/ba607b88") {
  return render(<MemoryRouter initialEntries={[route]}><Navigation /><Routes><Route path="/players/:playerId" element={<PlayerProfile />} /></Routes></MemoryRouter>);
}

describe("PlayerProfile analytics foundation", () => {
  it("keeps a content-shaped fielding profile while the batting identity request is pending", async () => {
    const pending = createDeferred();
    mockEndpoints({ "/players/ba607b88/batting/overview": () => pending.promise });
    renderProfile("/players/ba607b88?tab=fielding");
    const loading = screen.getByTestId("player-profile-loading");
    expect(loading).toHaveTextContent("Loading player profile...");
    expect(loading).toHaveAttribute("aria-busy", "true");
    expect(screen.queryByRole("tablist", { name: "Player analytics" })).not.toBeInTheDocument();
    await act(async () => pending.resolve({ data: batting }));
    expect(await screen.findByRole("heading", { name: "Career Fielding Summary" })).toBeInTheDocument();
    expect(screen.queryByTestId("player-profile-loading")).not.toBeInTheDocument();
  });

  it("keeps the fielding panel shaped while its independent overview request is pending", async () => {
    const pending = createDeferred();
    mockEndpoints({ "/players/ba607b88/fielding/overview": () => pending.promise });
    renderProfile("/players/ba607b88?tab=fielding");
    expect(await screen.findByRole("heading", { name: "V Kohli" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Fielding" })).toHaveAttribute("aria-selected", "true");
    const loading = within(screen.getByRole("tabpanel", { name: "Fielding" })).getByTestId("player-profile-loading");
    expect(loading).toHaveTextContent("Loading fielding overview...");
    expect(loading.querySelectorAll("[aria-hidden='true'] .rounded-lg").length).toBeGreaterThan(6);
    await act(async () => pending.resolve({ data: fielding }));
    expect(await screen.findByRole("heading", { name: "Career Fielding Summary" })).toBeInTheDocument();
  });
  it("renders the overview, legacy summaries and preserved splits on demand", async () => {
    const { counts } = mockEndpoints();
    renderProfile();
    expect(await screen.findByRole("heading", { level: 2, name: "V Kohli" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("link", { name: "Back to Players" })).toHaveAttribute("href", "/players");
    expect(screen.getByRole("navigation", { name: "Breadcrumb" })).toBeInTheDocument();
    expect(await screen.findByText("75*")).toBeInTheDocument();
    expect(await screen.findByRole("img", { name: /Line chart showing cumulative career runs/ })).toBeInTheDocument();
    expect(await screen.findByText("Season-wise Performance")).toBeInTheDocument();
    expect(Object.keys(counts)).toHaveLength(6);
    await userEvent.click(screen.getByText("Batting Breakdown"));
    expect(screen.getByText("Singles")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Show opponent and venue statistics" }));
    expect(await screen.findByText("Punjab Kings")).toBeInTheDocument();
    expect(await screen.findByText("M Chinnaswamy Stadium")).toBeInTheDocument();
    expect(Object.keys(counts)).toHaveLength(8);
  });
  it("renders exact advanced career statistics with en-US grouping", async () => {
    mockEndpoints();
    renderProfile();
    const grid = await screen.findByRole("region", { name: "Career KPI grid" });
    for (const value of ["9,336", "40.42", "134.8", "113*", "844", "316"]) {
      expect(within(grid).getByText(value)).toBeInTheDocument();
    }
    expect(screen.getByText("Squad-listed matches").closest("p")).toHaveTextContent("282");
    const battingSnapshot = screen.getByRole("heading", { name: "Batting Snapshot" }).closest("section");
    expect(within(battingSnapshot).getByText("274")).toBeInTheDocument();
    expect(within(battingSnapshot).getByText("44")).toBeInTheDocument();
    expect(within(battingSnapshot).getByText("6,926")).toBeInTheDocument();
    const milestones = screen.getByTestId("career-milestones-section");
    for (const value of ["9", "68", "12", "58"]) {
      expect(within(milestones).getByText(value)).toBeInTheDocument();
    }
    await userEvent.click(screen.getByText("Batting Breakdown"));
    const breakdown = screen.getByTestId("batting-breakdown-section");
    for (const value of ["2,258", "2,982", "502", "21", "16.75%", "5.97"]) {
      expect(within(breakdown).getByText(value)).toBeInTheDocument();
    }
    expect(await screen.findByText("165.85")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Show opponent and venue statistics" }));
    expect(await screen.findByText("1,217")).toBeInTheDocument();
    expect(await screen.findByText("3,448")).toBeInTheDocument();
  });
  it("renders out, not-out and unknown recent innings status without inventing a star", async () => {
    mockEndpoints();
    renderProfile();
    const table = await screen.findByRole("region", { name: "Recent innings" });
    const rows = within(table).getAllByRole("row");
    const rowFor = (opponent) => rows.find((row) => within(row).queryByText(opponent));
    expect(rowFor("Gujarat Titans")).toHaveTextContent("75*");
    expect(rowFor("Gujarat Titans")).toHaveTextContent("Not Out");
    expect(rowFor("Mumbai Indians")).toHaveTextContent("Out");
    expect(within(rowFor("Mumbai Indians")).getAllByRole("cell")[2]).toHaveTextContent(/^0$/);
    expect(rowFor("Chennai Super Kings")).toHaveTextContent("12");
    expect(rowFor("Chennai Super Kings")).not.toHaveTextContent("12*");
    expect(within(rowFor("Chennai Super Kings")).getAllByText("–")).toHaveLength(2);
  });
  it("supports invalid tabs, keyboard selection and browser history without unrelated detailed requests", async () => {
    const { counts } = mockEndpoints();
    renderProfile("/players/ba607b88?tab=invalid");
    await screen.findByRole("heading", { level: 2, name: "V Kohli" });
    const overview = screen.getByRole("tab", { name: "Overview" });
    expect(overview).toHaveAttribute("aria-selected", "true");
    overview.focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "Batting" })).toHaveAttribute("aria-selected", "true");
    await userEvent.click(screen.getByRole("tab", { name: "Form & Consistency" }));
    expect(await screen.findByRole("heading", { name: "Player Form & Consistency" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Back history" }));
    expect(screen.getByRole("tab", { name: "Batting" })).toHaveAttribute("aria-selected", "true");
    await userEvent.click(screen.getByRole("button", { name: "Forward history" }));
    expect(screen.getByRole("tab", { name: "Form & Consistency" })).toHaveAttribute("aria-selected", "true");
    expect(Object.keys(counts).every((url) => !/matchups|phases|\/bowling\/form|\/bowling\/consistency/.test(url))).toBe(true);
  });
  it("isolates bowling failures and retries while preserving zero and null", async () => {
    const { counts } = mockEndpoints({
      "/players/ba607b88/bowling/overview": (n) => n === 1 ? Promise.reject(createAxiosError(500)) : Promise.resolve({ data: { ...bowling, economy: null } }),
      "/players/ba607b88/batting/overview": () => Promise.resolve({ data: { ...batting, average: null, runs: 0, highest_score: null, highest_score_not_out: null } }),
    });
    renderProfile();
    const grid = await screen.findByRole("region", { name: "Career KPI grid" });
    expect(within(grid).getAllByText("–").length).toBeGreaterThan(0);
    expect(within(grid).getAllByText("0").length).toBeGreaterThan(0);
    expect(await screen.findByText("Unable to load data. Please try again.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(counts["/players/ba607b88/bowling/overview"]).toBe(2));
    expect(counts["/players/ba607b88/fielding/overview"]).toBe(1);
    expect(await screen.findByText("2.4")).toBeInTheDocument();
  });
  it("renders substitute-only activity and handles an unknown ID", async () => {
    mockEndpoints({
      "/players/substitute/batting/overview": () => Promise.resolve({ data: substituteBatting }),
      "/players/substitute/bowling/overview": () => Promise.resolve({ data: substituteBowling }),
      "/players/substitute/fielding/overview": () => Promise.resolve({ data: substituteFielding }),
    });
    const { unmount } = renderProfile("/players/substitute");
    await screen.findByRole("heading", { level: 2, name: "Sub Fielder" });
    expect(screen.getByText("No recorded batting innings.")).toBeInTheDocument();
    expect(screen.getByText("Fielding · Recorded")).toBeInTheDocument();
    unmount();
    vi.mocked(api.get).mockRestore();
    mockEndpoints({ "/players/unknown/batting/overview": () => Promise.reject(createAxiosError(404)) });
    renderProfile("/players/unknown");
    expect(await screen.findByText("Player not found or not eligible for analytics.")).toBeInTheDocument();
    expect(screen.queryByText(/official/i)).not.toBeInTheDocument();
  });
  it("retries a failed legacy section without reloading successful overview responses", async () => {
    const { counts } = mockEndpoints({
      "/players/ba607b88/recent-innings": (n) => n === 1 ? Promise.reject(createAxiosError(500)) : Promise.resolve({ data: [] }),
    });
    renderProfile();
    await screen.findByRole("heading", { level: 2, name: "V Kohli" });
    expect(await screen.findByText("Unable to load data. Please try again.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("No recent innings available.")).toBeInTheDocument();
    expect(counts["/players/ba607b88/recent-innings"]).toBe(2);
    expect(counts["/players/ba607b88/batting/overview"]).toBe(1);
  });
  it.each([
    ["career-progression", "Career Runs Progression", "Loading career progression...", "No career progression data available."],
    ["recent-innings", "Recent Innings", "Loading recent innings...", "No recent innings available."],
    ["season-stats", "Season-wise Performance", "Loading season statistics...", "No season statistics available."],
    ["opponents", "Opponent Statistics", "Loading opponent statistics...", "No opponent statistics available."],
    ["venues", "Venue Statistics", "Loading venue statistics...", "No venue statistics available."],
  ])("isolates %s loading, failure, empty state and retry", async (suffix, heading, loading, empty) => {
    const pending = createDeferred();
    const targetUrl = `/players/ba607b88/${suffix}`;
    const { counts } = mockEndpoints({
      [targetUrl]: (attempt) => attempt === 1 ? pending.promise : Promise.resolve({ data: [] }),
    });
    const { unmount } = renderProfile();
    await screen.findByRole("heading", { level: 2, name: "V Kohli" });
    if (suffix === "opponents" || suffix === "venues") {
      await userEvent.click(screen.getByRole("button", { name: "Show opponent and venue statistics" }));
    }
    const section = screen.getByRole("heading", { name: heading }).closest("section");
    expect(within(section).getByRole("status")).toHaveTextContent(loading);
    await act(async () => pending.reject(createAxiosError(500)));
    expect(await within(section).findByText("Unable to load data. Please try again.")).toBeInTheDocument();
    expect(within(section).queryByText(empty)).not.toBeInTheDocument();
    await userEvent.click(within(section).getByRole("button", { name: "Retry" }));
    expect(await within(section).findByText(empty)).toBeInTheDocument();
    expect(counts[targetUrl]).toBe(2);
    expect(counts["/players/ba607b88/batting/overview"]).toBe(1);
    expect(screen.getByRole("heading", { name: "Career Batting Summary" })).toBeInTheDocument();
    unmount();
    vi.mocked(api.get).mockRestore();
  });
  it("rejects malformed overview identity and supports retry", async () => {
    const { counts } = mockEndpoints({
      "/players/ba607b88/batting/overview": (n) => Promise.resolve({ data: n === 1 ? { ...batting, player_id: "someone-else" } : batting }),
    });
    renderProfile();
    expect(await screen.findByText("Unable to load data. Please try again.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("heading", { level: 2, name: "V Kohli" })).toBeInTheDocument();
    expect(counts["/players/ba607b88/batting/overview"]).toBe(2);
  });
  it("loads shared overviews plus only the selected form and consistency role", async () => {
    const { counts } = mockEndpoints();
    renderProfile("/players/ba607b88?tab=form");
    await screen.findByRole("heading", { level: 2, name: "V Kohli" });
    expect(screen.getByRole("tab", { name: "Form & Consistency" })).toHaveAttribute("aria-selected", "true");
    await waitFor(() => expect(Object.keys(counts).sort()).toEqual([
      "/players/ba607b88/batting/consistency?include_shortened=true",
      "/players/ba607b88/batting/form?limit=10&include_shortened=true",
      "/players/ba607b88/batting/overview",
      "/players/ba607b88/bowling/overview",
      "/players/ba607b88/fielding/overview",
    ]));
  });
  it("reuses bounded overview responses after returning from form analytics", async () => {
    const { counts } = mockEndpoints();
    renderProfile();
    await screen.findByRole("heading", { level: 2, name: "V Kohli" });
    await userEvent.click(screen.getByRole("tab", { name: "Form & Consistency" }));
    await userEvent.click(screen.getByRole("tab", { name: "Overview" }));
    expect(counts["/players/ba607b88/batting/overview"]).toBe(1);
    expect(counts["/players/ba607b88/bowling/overview"]).toBe(1);
    expect(counts["/players/ba607b88/fielding/overview"]).toBe(1);
  });
  it("aborts every pending advanced and retained legacy request on unmount", async () => {
    const signals = {};
    vi.spyOn(api, "get").mockImplementation((url, config) => {
      signals[url] = config.signal;
      if (url.endsWith("/batting/overview")) return Promise.resolve({ data: batting });
      return new Promise(() => {});
    });
    const { unmount } = renderProfile();
    await screen.findByRole("heading", { level: 2, name: "V Kohli" });
    await userEvent.click(screen.getByRole("button", { name: "Show opponent and venue statistics" }));
    await waitFor(() => expect(Object.keys(signals)).toHaveLength(8));
    unmount();
    expect(Object.keys(signals).sort()).toEqual([
      "/players/ba607b88/batting/overview",
      "/players/ba607b88/bowling/overview",
      "/players/ba607b88/career-progression",
      "/players/ba607b88/fielding/overview",
      "/players/ba607b88/opponents",
      "/players/ba607b88/recent-innings",
      "/players/ba607b88/season-stats",
      "/players/ba607b88/venues",
    ]);
    expect(Object.values(signals).every((signal) => signal.aborted)).toBe(true);
  });
  it("URL-encodes the player ID in every requested advanced and legacy URL", async () => {
    const playerId = "id/with space";
    const encodedId = "id%2Fwith%20space";
    const { counts } = mockEndpoints();
    renderProfile(`/players/${encodedId}`);
    await screen.findByRole("heading", { level: 2, name: "V Kohli" });
    await userEvent.click(screen.getByRole("button", { name: "Show opponent and venue statistics" }));
    await waitFor(() => expect(Object.keys(counts)).toHaveLength(8));
    expect(screen.getByText(`Player ID: ${playerId}`)).toBeInTheDocument();
    expect(Object.keys(counts).sort()).toEqual([
      "batting/overview", "bowling/overview", "career-progression", "fielding/overview",
      "opponents", "recent-innings", "season-stats", "venues",
    ].map((suffix) => `/players/${encodedId}/${suffix}`).sort());
  });
  it("rejects a null canonical player name and recovers with a valid response", async () => {
    const { counts } = mockEndpoints({
      "/players/ba607b88/batting/overview": (attempt) => Promise.resolve({
        data: attempt === 1 ? { ...batting, player_name: null } : batting,
      }),
    });
    renderProfile();
    expect(await screen.findByText("Unable to load data. Please try again.")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 2, name: "–" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("heading", { level: 2, name: "V Kohli" })).toBeInTheDocument();
    expect(counts["/players/ba607b88/batting/overview"]).toBe(2);
  });
  it("indexes cumulative progression densely when nullable runs are skipped", async () => {
    expect(buildCareerProgression(CAREER_PROGRESSION_FIXTURE)).toEqual([
      { match: 1, season: "2007/08", runs: 1 },
      { match: 2, season: "2007/08", runs: 24 },
    ]);
    mockEndpoints();
    renderProfile();
    expect(await screen.findByRole("img", {
      name: "Line chart showing cumulative career runs across 2 innings",
    })).toBeInTheDocument();
  });
  it("keeps the breadcrumb ordered and marks a long canonical name as current", async () => {
    const longName = "Subramanian Muthukrishnan Venkatachalam Pillai";
    mockEndpoints({
      "/players/ba607b88/batting/overview": () => Promise.resolve({
        data: { ...batting, player_name: longName },
      }),
    });
    renderProfile();
    expect(await screen.findByRole("heading", { level: 2, name: longName })).toBeInTheDocument();
    const breadcrumb = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(within(breadcrumb).getByRole("list").tagName).toBe("OL");
    expect(within(breadcrumb).getByRole("link", { name: "Dashboard" })).toHaveAttribute("href", "/");
    expect(within(breadcrumb).getByRole("link", { name: "Players" })).toHaveAttribute("href", "/players");
    expect(within(breadcrumb).getByText(longName)).toHaveAttribute("aria-current", "page");
  });
  it("keeps career milestones and batting breakdown as separate sections", async () => {
    mockEndpoints();
    renderProfile();
    const milestones = await screen.findByTestId("career-milestones-section");
    const breakdown = screen.getByTestId("batting-breakdown-section");
    expect(milestones.contains(breakdown)).toBe(false);
    expect(breakdown.contains(milestones)).toBe(false);
    expect(within(milestones).getByText("Centuries")).toBeInTheDocument();
    expect(within(milestones).getByText("Half-centuries (50–99)")).toBeInTheDocument();
    expect(within(breakdown).getByText("Dot Balls")).toBeInTheDocument();
  });
  it("ignores a delayed response resolved after unmount", async () => {
    const delayed = createDeferred();
    const { counts, signals } = mockEndpoints({
      "/players/ba607b88/batting/overview": () => delayed.promise,
    });
    const { unmount } = renderProfile();
    unmount();
    expect(signals["/players/ba607b88/batting/overview"].aborted).toBe(true);
    await act(async () => delayed.resolve({ data: batting }));
    expect(counts["/players/ba607b88/career-progression"]).toBeUndefined();
    expect(counts["/players/ba607b88/recent-innings"]).toBeUndefined();
  });
  it("aborts prior requests and prevents cross-player data leakage", async () => {
    const delayed = createDeferred();
    const { signals } = mockEndpoints({ "/players/ba607b88/batting/overview": () => delayed.promise });
    renderProfile();
    await userEvent.click(screen.getByRole("button", { name: "Second player" }));
    expect(signals["/players/ba607b88/batting/overview"].aborted).toBe(true);
    expect(await screen.findByText("Player ID: second")).toBeInTheDocument();
    delayed.resolve({ data: batting });
    expect(screen.queryByText("Player ID: ba607b88")).not.toBeInTheDocument();
  });
});
