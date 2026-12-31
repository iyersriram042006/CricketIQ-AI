import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import api from "../../services/api";
import TeamProfile from "../TeamProfile";
import {
  TEAM_BATTERS_FIXTURE,
  TEAM_BOWLERS_FIXTURE,
  TEAM_PROFILE_FIXTURE,
  TEAM_RECENT_FORM_FIXTURE,
  createAxiosError,
} from "../../test/fixtures";
import { renderWithRouter } from "../../test/renderWithRouter";

const ENCODED_TEAM = encodeURIComponent("Royal Challengers Bengaluru");

function mockTeamEndpoints(overrides = {}) {
  const counts = {};
  const spy = vi.spyOn(api, "get").mockImplementation((url) => {
    counts[url] = (counts[url] || 0) + 1;
    if (url in overrides) return overrides[url](counts[url]);

    if (url === `/teams/${ENCODED_TEAM}`) {
      return Promise.resolve({ data: TEAM_PROFILE_FIXTURE });
    }
    if (url === `/teams/${ENCODED_TEAM}/stats`) {
      return Promise.resolve({ data: TEAM_BATTERS_FIXTURE });
    }
    if (url === `/teams/${ENCODED_TEAM}/bowlers`) {
      return Promise.resolve({ data: TEAM_BOWLERS_FIXTURE });
    }
    if (url === `/teams/${ENCODED_TEAM}/recent-form`) {
      return Promise.resolve({ data: TEAM_RECENT_FORM_FIXTURE });
    }
    return Promise.reject(new Error(`Unexpected URL: ${url}`));
  });
  return { spy, counts };
}

function renderTeam(name = "Royal Challengers Bengaluru") {
  return renderWithRouter(<TeamProfile />, {
    route: `/teams/${encodeURIComponent(name)}`,
    path: "/teams/:teamName",
  });
}

describe("TeamProfile page", () => {
  it("fetches canonical encoded endpoints and renders API stats (incl. no_results, no inferred losses), form, and leaders", async () => {
    const { counts } = mockTeamEndpoints();

    renderTeam();

    expect(
      await screen.findByRole("heading", { level: 2, name: "Royal Challengers Bengaluru" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to Teams" })).toHaveAttribute("href", "/teams");

    // Exact API overview stats (no inferred Losses = 138 card)
    expect(screen.getByText("286")).toBeInTheDocument();
    expect(screen.getByText("145")).toBeInTheDocument();
    expect(screen.getByText("No Results")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.queryByText("Losses")).not.toBeInTheDocument();
    expect(screen.queryByText("138")).not.toBeInTheDocument();
    expect(screen.getByText("51.24%")).toBeInTheDocument();
    expect(screen.getByText("263")).toBeInTheDocument();
    expect(screen.getByText("2")).toBeInTheDocument();

    expect(await screen.findByText("W")).toBeInTheDocument();
    expect(screen.getByText("NR")).toBeInTheDocument();
    expect(screen.getByText("L")).toBeInTheDocument();

    const batterLink = await screen.findByRole("link", { name: "V Kohli" });
    expect(batterLink).toHaveAttribute("href", "/players/ba607b88");
    const bowlerLink = await screen.findByRole("link", { name: "YS Chahal" });
    expect(bowlerLink).toHaveAttribute("href", "/players/bw000001");
    expect(screen.getByText("9,336")).toBeInTheDocument();

    expect(Object.keys(counts).sort()).toEqual([
      `/teams/${ENCODED_TEAM}`,
      `/teams/${ENCODED_TEAM}/bowlers`,
      `/teams/${ENCODED_TEAM}/recent-form`,
      `/teams/${ENCODED_TEAM}/stats`,
    ]);
  });

  it("exits loading cleanly when primary request fails and recovers on Retry", async () => {
    const user = userEvent.setup();
    const { counts } = mockTeamEndpoints({
      [`/teams/${ENCODED_TEAM}`]: (n) =>
        n === 1
          ? Promise.reject(createAxiosError(404))
          : n === 2
            ? Promise.resolve({ data: null })
            : Promise.resolve({
                data: {
                  ...TEAM_PROFILE_FIXTURE,
                  wins: 0,
                  no_results: 0,
                  matches: 0,
                  win_percentage: null,
                  highest_score: null,
                  lowest_score: null,
                },
              }),
    });

    renderTeam();
    expect(await screen.findByText("Team not found.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByText("Unable to load data. Please try again."),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByRole("heading", { level: 2, name: "Royal Challengers Bengaluru" }),
    ).toBeInTheDocument();
    expect(screen.getAllByText("0").length).toBeGreaterThanOrEqual(3);
    expect(screen.getAllByText("–").length).toBeGreaterThanOrEqual(3);
    expect(counts[`/teams/${ENCODED_TEAM}`]).toBe(3);
  });

  it("isolates failures and retries only the failed secondary section", async () => {
    const user = userEvent.setup();
    const sections = [
      {
        url: `/teams/${ENCODED_TEAM}/recent-form`,
        empty: "No recent matches found.",
      },
      {
        url: `/teams/${ENCODED_TEAM}/stats`,
        empty: "No batting statistics available.",
      },
      {
        url: `/teams/${ENCODED_TEAM}/bowlers`,
        empty: "No bowling statistics available.",
      },
    ];

    for (const target of sections) {
      const { spy, counts } = mockTeamEndpoints({
        [target.url]: (n) =>
          n === 1
            ? Promise.resolve({ data: [123] })
            : Promise.resolve({ data: [] }),
      });

      const { unmount } = renderTeam();
      expect(
        await screen.findByRole("heading", { level: 2, name: "Royal Challengers Bengaluru" }),
      ).toBeInTheDocument();
      expect(
        await screen.findByText("Unable to load data. Please try again."),
      ).toBeInTheDocument();

      await user.click(screen.getByRole("button", { name: "Retry" }));
      expect(await screen.findByText(target.empty)).toBeInTheDocument();
      expect(counts[target.url]).toBe(2);
      expect(counts[`/teams/${ENCODED_TEAM}`]).toBe(1);

      unmount();
      spy.mockRestore();
    }
  });

  it("renders TeamBadge monogram fallback for unmapped teams and image load failures", async () => {
    const unknownEncoded = encodeURIComponent("Unknown XI");
    mockTeamEndpoints({
      [`/teams/${unknownEncoded}`]: () =>
        Promise.resolve({ data: { ...TEAM_PROFILE_FIXTURE, team_name: "Unknown XI" } }),
      [`/teams/${unknownEncoded}/stats`]: () => Promise.resolve({ data: [] }),
      [`/teams/${unknownEncoded}/bowlers`]: () => Promise.resolve({ data: [] }),
      [`/teams/${unknownEncoded}/recent-form`]: () => Promise.resolve({ data: [] }),
    });

    const { unmount } = renderTeam("Unknown XI");
    expect(
      await screen.findByRole("heading", { level: 2, name: "Unknown XI" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Unknown XI" })).toHaveTextContent("UX");
    unmount();

    // Known logo failure falls back gracefully
    mockTeamEndpoints();
    renderTeam();
    await screen.findByRole("heading", { level: 2, name: "Royal Challengers Bengaluru" });
    const logo = screen.getByRole("img", { name: "Royal Challengers Bengaluru" });
    fireEvent.error(logo);
    expect(screen.getByRole("img", { name: "Royal Challengers Bengaluru" })).toHaveTextContent(
      "RCB",
    );
  });

  it("displays explicit no_results card and provides accessible Recent Form labels", async () => {
    mockTeamEndpoints({
      [`/teams/${ENCODED_TEAM}/recent-form`]: () =>
        Promise.resolve({
          data: [
            ...TEAM_RECENT_FORM_FIXTURE,
            { season: "2025", opponent: "Unknown XI", result: "TIE" },
          ],
        }),
    });

    renderTeam();
    expect(
      await screen.findByRole("heading", { level: 2, name: "Royal Challengers Bengaluru" }),
    ).toBeInTheDocument();
    const noResultsCard = screen.getByText("No Results").parentElement;
    expect(within(noResultsCard).getByText("3")).toBeInTheDocument();

    const formList = await screen.findByRole("list", { name: "Recent form" });
    const items = within(formList).getAllByRole("listitem");
    expect(items).toHaveLength(4);

    // No conflicting aria-label on list items; opponent links remain discoverable
    for (const item of items) {
      expect(item).not.toHaveAttribute("aria-label");
    }

    expect(items[0]).toHaveTextContent("Win");
    expect(items[0]).toHaveTextContent("Season 2026");
    expect(within(items[0]).getByRole("link", { name: "Mumbai Indians" })).toHaveAttribute(
      "href",
      "/teams/Mumbai%20Indians",
    );

    expect(items[1]).toHaveTextContent("No Result");
    expect(items[1]).toHaveTextContent("Season 2026");
    expect(within(items[1]).getByRole("link", { name: "Kolkata Knight Riders" })).toHaveAttribute(
      "href",
      "/teams/Kolkata%20Knight%20Riders",
    );

    expect(items[2]).toHaveTextContent("Loss");
    expect(items[2]).toHaveTextContent("Season 2026");
    expect(within(items[2]).getByRole("link", { name: "Chennai Super Kings" })).toHaveAttribute(
      "href",
      "/teams/Chennai%20Super%20Kings",
    );

    expect(items[3]).toHaveTextContent("Unknown result");
    expect(items[3]).toHaveTextContent("Season 2025");
    expect(within(items[3]).getByRole("link", { name: "Unknown XI" })).toHaveAttribute(
      "href",
      "/teams/Unknown%20XI",
    );
  });

  it("wraps top batters and bowlers tables in ResponsiveTable and aborts all 4 requests on unmount", async () => {
    mockTeamEndpoints();
    const { unmount } = renderTeam();

    expect(
      await screen.findByRole("region", { name: "Top run scorers table" }),
    ).toHaveClass("overflow-x-auto");
    expect(
      await screen.findByRole("region", { name: "Top wicket takers table" }),
    ).toHaveClass("overflow-x-auto");
    unmount();

    const signals = [];
    vi.spyOn(api, "get").mockImplementation((_url, config) => {
      signals.push(config.signal);
      return new Promise(() => {});
    });
    const { unmount: u2 } = renderTeam();
    expect(signals).toHaveLength(4);
    u2();
    expect(signals.every((s) => s.aborted)).toBe(true);
  });
});
