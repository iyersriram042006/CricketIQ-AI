import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import api from "../../services/api";
import PlayerProfile from "../PlayerProfile";
import {
  CAREER_PROGRESSION_FIXTURE,
  OPPONENTS_FIXTURE,
  PLAYER_CAREER_FIXTURE,
  RECENT_INNINGS_FIXTURE,
  SEASON_STATS_FIXTURE,
  VENUE_STATS_FIXTURE,
  createAxiosError,
  createDeferred,
} from "../../test/fixtures";
import { renderWithRouter } from "../../test/renderWithRouter";
import { buildCareerProgression } from "../../utils/playerProgression";

function mockPlayerEndpoints(overrides = {}) {
  const counts = {};
  const spy = vi.spyOn(api, "get").mockImplementation((url) => {
    counts[url] = (counts[url] || 0) + 1;
    if (url in overrides) return overrides[url](counts[url]);

    if (url.endsWith("/career")) return Promise.resolve({ data: PLAYER_CAREER_FIXTURE });
    if (url.endsWith("/recent-innings")) return Promise.resolve({ data: RECENT_INNINGS_FIXTURE });
    if (url.endsWith("/career-progression")) return Promise.resolve({ data: CAREER_PROGRESSION_FIXTURE });
    if (url.endsWith("/opponents")) return Promise.resolve({ data: OPPONENTS_FIXTURE });
    if (url.endsWith("/season-stats")) return Promise.resolve({ data: SEASON_STATS_FIXTURE });
    if (url.endsWith("/venues")) return Promise.resolve({ data: VENUE_STATS_FIXTURE });
    return Promise.reject(new Error(`Unexpected URL: ${url}`));
  });
  return { spy, counts };
}

function renderProfile(playerId = "ba607b88") {
  return renderWithRouter(<PlayerProfile />, {
    route: `/players/${encodeURIComponent(playerId)}`,
    path: "/players/:playerId",
  });
}

describe("PlayerProfile page", () => {
  it("fetches all 6 endpoints, renders all career/milestone/breakdown stats with en-US formatting, handles out true/false/null, and preserves 0 vs null", async () => {
    const { counts } = mockPlayerEndpoints({
      "/players/ba607b88/career": () =>
        Promise.resolve({
          data: {
            ...PLAYER_CAREER_FIXTURE,
            ducks: 0,
            boundary_percentage: null,
          },
        }),
    });

    renderProfile();

    expect(await screen.findByRole("heading", { level: 2, name: "V Kohli" })).toBeInTheDocument();
    expect(screen.getByText("Player ID: ba607b88")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to Players" })).toHaveAttribute(
      "href",
      "/players",
    );
    expect(screen.getByText("Batting Profile")).toBeInTheDocument();

    expect(Object.keys(counts).sort()).toEqual([
      "/players/ba607b88/career",
      "/players/ba607b88/career-progression",
      "/players/ba607b88/opponents",
      "/players/ba607b88/recent-innings",
      "/players/ba607b88/season-stats",
      "/players/ba607b88/venues",
    ]);

    // Career batting stats include innings & balls_faced and en-US grouping
    expect(screen.getByText("9,336")).toBeInTheDocument();
    expect(screen.getByText("6,926")).toBeInTheDocument();
    expect(screen.getByText("274")).toBeInTheDocument();

    // Recent innings dismissal semantics: false -> '*' & Not Out; true -> Out; null -> '–' (no '*')
    expect(await screen.findByText("75*")).toBeInTheDocument();
    expect(screen.getByText("Not Out")).toBeInTheDocument();
    expect(screen.getByText("Out")).toBeInTheDocument();
    expect(screen.getByText("12")).toBeInTheDocument();
    expect(screen.queryByText("12*")).not.toBeInTheDocument();
    expect(screen.getAllByText("–").length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText("0").length).toBeGreaterThanOrEqual(2);

    // Other sections rendered with en-US grouping
    expect(await screen.findByText("Punjab Kings")).toBeInTheDocument();
    expect(screen.getByText("1,217")).toBeInTheDocument();
    expect(await screen.findByText("M Chinnaswamy Stadium")).toBeInTheDocument();
    expect(screen.getByText("3,448")).toBeInTheDocument();
    expect(screen.getByText("165.85")).toBeInTheDocument();
  });

  it("handles primary /career 404/error and malformed responses with retry", async () => {
    const user = userEvent.setup();
    const { counts } = mockPlayerEndpoints({
      "/players/missing/career": (n) =>
        n === 1
          ? Promise.reject(createAxiosError(404))
          : n === 2
            ? Promise.resolve({ data: [] })
            : Promise.resolve({ data: PLAYER_CAREER_FIXTURE }),
    });

    renderProfile("missing");
    expect(await screen.findByText("Player not found.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByText("Unable to load data. Please try again."),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("heading", { level: 2, name: "V Kohli" })).toBeInTheDocument();
    expect(counts["/players/missing/career"]).toBe(3);
  });

  it("isolates individual secondary section failures and retries only the failed section", async () => {
    const user = userEvent.setup();
    const sections = [
      {
        url: "/players/ba607b88/career-progression",
        empty: "No career progression data available.",
        error: "Unable to load data. Please try again.",
      },
      {
        url: "/players/ba607b88/recent-innings",
        empty: "No recent innings available.",
        error: "Unable to load data. Please try again.",
      },
      {
        url: "/players/ba607b88/opponents",
        empty: "No opponent statistics available.",
        error: "Unable to load data. Please try again.",
      },
      {
        url: "/players/ba607b88/season-stats",
        empty: "No season statistics available.",
        error: "Unable to load data. Please try again.",
      },
      {
        url: "/players/ba607b88/venues",
        empty: "No venue statistics available.",
        error: "Unable to load data. Please try again.",
      },
    ];

    for (const target of sections) {
      const { spy, counts } = mockPlayerEndpoints({
        [target.url]: (n) =>
          n === 1
            ? Promise.reject(createAxiosError(500))
            : Promise.resolve({ data: [] }),
      });

      const { unmount } = renderProfile();
      expect(await screen.findByRole("heading", { level: 2, name: "V Kohli" })).toBeInTheDocument();
      expect(await screen.findByText(target.error)).toBeInTheDocument();

      await user.click(screen.getByRole("button", { name: "Retry" }));
      expect(await screen.findByText(target.empty)).toBeInTheDocument();
      expect(counts[target.url]).toBe(2);
      expect(counts["/players/ba607b88/career"]).toBe(1);

      unmount();
      spy.mockRestore();
    }
  });

  it("aborts all 6 in-flight requests on unmount", () => {
    const signals = [];
    vi.spyOn(api, "get").mockImplementation((_url, config) => {
      signals.push(config.signal);
      return new Promise(() => {});
    });

    const { unmount } = renderProfile();
    expect(signals).toHaveLength(6);
    unmount();
    expect(signals.every((s) => s.aborted)).toBe(true);
  });

  it("renders Batting Breakdown as a sibling section, not nested inside Career Milestones", async () => {
    mockPlayerEndpoints();
    renderProfile();

    const milestones = await screen.findByTestId("career-milestones-section");
    const breakdown = screen.getByTestId("batting-breakdown-section");
    expect(milestones.contains(breakdown)).toBe(false);
    expect(breakdown.contains(milestones)).toBe(false);
    expect(within(milestones).getByText("Hundreds")).toBeInTheDocument();
    expect(within(breakdown).getByText("Fours")).toBeInTheDocument();
    expect(within(breakdown).getByText("Dot Balls")).toBeInTheDocument();
  });

  it("URL-encodes playerId across all 6 API requests", async () => {
    const { counts } = mockPlayerEndpoints({
      "/players/id%2Fwith%20space/career": () => Promise.resolve({ data: PLAYER_CAREER_FIXTURE }),
      "/players/id%2Fwith%20space/recent-innings": () => Promise.resolve({ data: [] }),
      "/players/id%2Fwith%20space/career-progression": () => Promise.resolve({ data: [] }),
      "/players/id%2Fwith%20space/opponents": () => Promise.resolve({ data: [] }),
      "/players/id%2Fwith%20space/season-stats": () => Promise.resolve({ data: [] }),
      "/players/id%2Fwith%20space/venues": () => Promise.resolve({ data: [] }),
    });

    renderProfile("id/with space");
    expect(await screen.findByRole("heading", { level: 2, name: "V Kohli" })).toBeInTheDocument();
    expect(Object.keys(counts).sort()).toEqual([
      "/players/id%2Fwith%20space/career",
      "/players/id%2Fwith%20space/career-progression",
      "/players/id%2Fwith%20space/opponents",
      "/players/id%2Fwith%20space/recent-innings",
      "/players/id%2Fwith%20space/season-stats",
      "/players/id%2Fwith%20space/venues",
    ]);
  });

  it("renders null career.player_name safely with en-dash '–'", async () => {
    mockPlayerEndpoints({
      "/players/ba607b88/career": () =>
        Promise.resolve({ data: { ...PLAYER_CAREER_FIXTURE, player_name: null } }),
    });

    renderProfile();
    const heading = await screen.findByRole("heading", { level: 2, name: "–" });
    expect(heading).toBeInTheDocument();
  });

  it("uses dense cumulative progression indexing when null runs are skipped", async () => {
    // Direct transformation verification
    expect(buildCareerProgression(CAREER_PROGRESSION_FIXTURE)).toEqual([
      { match: 1, season: "2007/08", runs: 1 },
      { match: 2, season: "2007/08", runs: 24 },
    ]);

    // Rendered profile chart aria-label reflects only the 2 valid innings
    mockPlayerEndpoints();
    renderProfile();
    expect(
      await screen.findByRole("img", {
        name: "Line chart showing cumulative career runs across 2 innings",
      }),
    ).toBeInTheDocument();
  });

  it("renders accessible wrapping breadcrumb list with aria-current on long player names", async () => {
    const longName = "Subramanian Muthukrishnan Venkatachalam Pillai";
    mockPlayerEndpoints({
      "/players/ba607b88/career": () =>
        Promise.resolve({ data: { ...PLAYER_CAREER_FIXTURE, player_name: longName } }),
    });

    renderProfile();
    await screen.findByRole("heading", { level: 2, name: longName });
    const breadcrumb = screen.getByRole("navigation", { name: "Breadcrumb" });
    const list = within(breadcrumb).getByRole("list");
    expect(list.tagName).toBe("OL");
    expect(within(breadcrumb).getByRole("link", { name: "Dashboard" })).toHaveAttribute("href", "/");
    expect(within(breadcrumb).getByRole("link", { name: "Players" })).toHaveAttribute("href", "/players");
    const currentItem = within(breadcrumb).getByText(longName);
    expect(currentItem).toHaveAttribute("aria-current", "page");
  });

  it("ignores stale responses after unmount during delayed requests", async () => {
    const delayed = createDeferred();
    vi.spyOn(api, "get").mockImplementation((url) => {
      if (url.endsWith("/career")) return delayed.promise;
      return Promise.resolve({ data: [] });
    });

    const { unmount } = renderProfile();
    unmount();
    delayed.resolve({ data: PLAYER_CAREER_FIXTURE });
  });
});
