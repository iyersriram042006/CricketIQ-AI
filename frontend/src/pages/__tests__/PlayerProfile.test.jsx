import { screen } from "@testing-library/react";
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
} from "../../test/fixtures";
import { renderWithRouter } from "../../test/renderWithRouter";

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
    route: `/players/${playerId}`,
    path: "/players/:playerId",
  });
}

describe("PlayerProfile page", () => {
  it("fetches all 6 endpoints, renders stats, handles out true/false/null, and preserves 0 vs null", async () => {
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

    expect(await screen.findByText("V Kohli")).toBeInTheDocument();
    expect(screen.getByText("Player ID: ba607b88")).toBeInTheDocument();
    expect(Object.keys(counts).sort()).toEqual([
      "/players/ba607b88/career",
      "/players/ba607b88/career-progression",
      "/players/ba607b88/opponents",
      "/players/ba607b88/recent-innings",
      "/players/ba607b88/season-stats",
      "/players/ba607b88/venues",
    ]);

    // Recent innings dismissal semantics: false -> '*' & Not Out; true -> Out; null -> '–' (no '*')
    expect(await screen.findByText("75*")).toBeInTheDocument();
    expect(screen.getByText("Not Out")).toBeInTheDocument();
    expect(screen.getByText("Out")).toBeInTheDocument();
    expect(screen.getByText("12")).toBeInTheDocument();
    expect(screen.queryByText("12*")).not.toBeInTheDocument();
    expect(screen.getAllByText("–").length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText("0").length).toBeGreaterThanOrEqual(2);

    // Other sections rendered
    expect(await screen.findByText("Punjab Kings")).toBeInTheDocument();
    expect(await screen.findByText("M Chinnaswamy Stadium")).toBeInTheDocument();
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
    expect(await screen.findByText("V Kohli")).toBeInTheDocument();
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
      expect(await screen.findByText("V Kohli")).toBeInTheDocument();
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

  it.todo("known defect: Batting Breakdown is nested inside Career Milestones 3-column grid (PlayerProfile.jsx:344-458)");
  it.todo("known defect: playerId is not passed through encodeURIComponent when building API URLs");
  it.todo("known defect: career.player_name is rendered directly without null-safe formatStat");
  it.todo("known defect: cumulative progression loop increments match index even when null-runs entries are skipped");
});
