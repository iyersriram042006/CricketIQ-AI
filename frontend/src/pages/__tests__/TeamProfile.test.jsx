import { screen } from "@testing-library/react";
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
  it("fetches canonical encoded endpoints and renders stats, losses calculation, form, and leaders", async () => {
    const { counts } = mockTeamEndpoints();

    renderTeam();

    expect(
      await screen.findByText("Royal Challengers Bengaluru"),
    ).toBeInTheDocument();
    expect(screen.getByText("286")).toBeInTheDocument();
    expect(screen.getByText("145")).toBeInTheDocument();
    // 286 - 145 - 3 = 138 losses
    expect(screen.getByText("138")).toBeInTheDocument();
    expect(screen.getByText("51.24%")).toBeInTheDocument();
    expect(screen.getByText("263")).toBeInTheDocument();
    expect(screen.getByText("2")).toBeInTheDocument();

    expect(await screen.findByText("W")).toBeInTheDocument();
    expect(screen.getByText("NR")).toBeInTheDocument();
    expect(screen.getByText("L")).toBeInTheDocument();
    expect(await screen.findByText("V Kohli")).toBeInTheDocument();
    expect(await screen.findByText("YS Chahal")).toBeInTheDocument();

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
      await screen.findByText("Royal Challengers Bengaluru"),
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
        await screen.findByText("Royal Challengers Bengaluru"),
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

  it.todo("known defect: renders raw <img> without monogram fallback for unmapped teams");
  it.todo("known defect: no_results is not shown as a stat card alongside Matches, Wins, and Losses");
  it.todo("known defect: Recent Form pills omit accessible season and opponent labels");
  it.todo("known defect: top batters and bowlers tables lack overflow-x-auto wrappers");
});
