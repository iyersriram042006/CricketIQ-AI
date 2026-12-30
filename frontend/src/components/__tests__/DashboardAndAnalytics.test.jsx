import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import api from "../../services/api";
import Dashboard from "../../pages/Dashboard";
import Analytics from "../../pages/Analytics";
import OrangeCapTable from "../OrangeCapTable";
import PurpleCapTable from "../PurpleCapTable";
import TopBattersChart from "../TopBattersChart";
import TopBattersTable from "../TopBattersTable";
import TopBowlersTable from "../TopBowlersTable";
import TopTeamsTable from "../TopTeamsTable";
import {
  DASHBOARD_FIXTURE,
  ORANGE_CAP_FIXTURE,
  PURPLE_CAP_FIXTURE,
  TOP_BATTERS_FIXTURE,
  TOP_BOWLERS_FIXTURE,
  TOP_TEAMS_FIXTURE,
  createAxiosError,
  createDeferred,
} from "../../test/fixtures";

function mockEndpointMap(overrides = {}) {
  return vi.spyOn(api, "get").mockImplementation((url, config) => {
    if (url in overrides) return overrides[url](config);
    switch (url) {
      case "/analytics/dashboard":
        return Promise.resolve({ data: DASHBOARD_FIXTURE });
      case "/analytics/top-batters":
        return Promise.resolve({ data: TOP_BATTERS_FIXTURE });
      case "/analytics/top-bowlers":
        return Promise.resolve({ data: TOP_BOWLERS_FIXTURE });
      case "/analytics/top-teams":
        return Promise.resolve({ data: TOP_TEAMS_FIXTURE });
      case "/analytics/orange-cap":
        return Promise.resolve({ data: ORANGE_CAP_FIXTURE });
      case "/analytics/purple-cap":
        return Promise.resolve({ data: PURPLE_CAP_FIXTURE });
      default:
        return Promise.reject(new Error(`Unexpected URL: ${url}`));
    }
  });
}

describe("Dashboard and Analytics widgets", () => {
  it("keeps Dashboard leaderboards visible when KPI request fails, and retries KPIs independently", async () => {
    const user = userEvent.setup();
    let kpiCalls = 0;

    mockEndpointMap({
      "/analytics/dashboard": () => {
        kpiCalls += 1;
        return kpiCalls === 1
          ? Promise.reject(createAxiosError(500))
          : Promise.resolve({
              data: { ...DASHBOARD_FIXTURE, wickets: 0, matches: null },
            });
      },
    });

    render(<Dashboard />);

    expect(
      await screen.findByText("Unable to load data. Please try again."),
    ).toBeInTheDocument();
    expect(await screen.findByText("V Kohli")).toBeInTheDocument();
    expect(screen.getByText("YS Chahal")).toBeInTheDocument();
    expect(screen.getByText("Mumbai Indians")).toBeInTheDocument();
    // Canonical Pune Warriors logo now resolves; unmapped Zero Wins XI uses monogram fallback
    expect(screen.getByRole("img", { name: "Pune Warriors" })).toBeInTheDocument();
    expect(screen.getByText("Z")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("295732")).toBeInTheDocument();
    const matchesCard = screen.getByText("Matches", { selector: "p" }).parentElement;
    const wicketsCard = screen.getByText("Wickets", { selector: "p" }).parentElement;
    expect(within(matchesCard).getByText("–")).toBeInTheDocument();
    expect(within(wicketsCard).getByText("0")).toBeInTheDocument();
    expect(kpiCalls).toBe(2);
  });

  it("keeps Dashboard KPIs visible when a leaderboard fails and renders all Analytics sections", async () => {
    mockEndpointMap({
      "/analytics/top-bowlers": () => Promise.reject(createAxiosError(503)),
    });

    const { unmount } = render(<Dashboard />);
    expect(await screen.findByText("1243")).toBeInTheDocument();
    expect(
      await screen.findByText(
        "Service temporarily unavailable. Please try again shortly.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("V Kohli")).toBeInTheDocument();
    unmount();

    mockEndpointMap();
    render(<Analytics />);
    expect(await screen.findByText("Top 10 Batters")).toBeInTheDocument();
    expect(await screen.findByText("Top 10 Bowlers")).toBeInTheDocument();
    expect(await screen.findByText("🟠 Orange Cap")).toBeInTheDocument();
    expect(await screen.findByText("🟣 Purple Cap")).toBeInTheDocument();
    expect(await screen.findByText("Top Teams")).toBeInTheDocument();
    expect(screen.getByText("Top Run Scorers")).toBeInTheDocument();
  });

  it("handles empty, malformed, error, retry, and 0 vs null values across all leaderboard components", async () => {
    const user = userEvent.setup();
    const cases = [
      {
        name: "TopBattersTable",
        Component: TopBattersTable,
        data: TOP_BATTERS_FIXTURE,
        empty: "No batting statistics available.",
        present: "9,336",
      },
      {
        name: "TopBowlersTable",
        Component: TopBowlersTable,
        data: TOP_BOWLERS_FIXTURE,
        empty: "No bowling statistics available.",
        present: "233",
      },
      {
        name: "OrangeCapTable",
        Component: OrangeCapTable,
        data: ORANGE_CAP_FIXTURE,
        empty: "No Orange Cap data available.",
        present: "9336",
      },
      {
        name: "PurpleCapTable",
        Component: PurpleCapTable,
        data: PURPLE_CAP_FIXTURE,
        empty: "No Purple Cap data available.",
        present: "233",
      },
      {
        name: "TopTeamsTable",
        Component: TopTeamsTable,
        data: TOP_TEAMS_FIXTURE,
        empty: "No team statistics available.",
        present: "157",
      },
    ];

    for (const { Component, data, empty, present } of cases) {
      const spy = vi
        .spyOn(api, "get")
        .mockResolvedValueOnce({ data: ["bad"] })
        .mockResolvedValueOnce({ data: [] })
        .mockResolvedValueOnce({ data });

      const { unmount } = render(<Component />);
      expect(
        await screen.findByText("Unable to load data. Please try again."),
      ).toBeInTheDocument();

      await user.click(screen.getByRole("button", { name: "Retry" }));
      expect(await screen.findByText(empty)).toBeInTheDocument();
      unmount();

      const { unmount: unmount2 } = render(<Component />);
      expect(await screen.findByText(present)).toBeInTheDocument();
      expect(screen.getAllByText("0").length).toBeGreaterThan(0);
      unmount2();
      spy.mockRestore();
    }
  });

  it("handles TopBattersChart limit switching, out-of-order responses, non-finite filtering, empty, and retry", async () => {
    const user = userEvent.setup();
    const first = createDeferred();
    const second = createDeferred();
    let calls = 0;

    const spy = vi.spyOn(api, "get").mockImplementation((_url, config) => {
      calls += 1;
      if (calls === 1) {
        expect(config.params).toEqual({ limit: 10 });
        return first.promise;
      }
      if (calls === 2) {
        expect(config.params).toEqual({ limit: 20 });
        return second.promise;
      }
      if (calls === 3) {
        return Promise.resolve({
          data: [{ player_id: "x", batter: "Null Runs", runs: null }],
        });
      }
      return Promise.reject(createAxiosError(500));
    });

    render(<TopBattersChart />);
    await user.selectOptions(screen.getByRole("combobox"), "20");

    await act(async () => {
      second.resolve({ data: TOP_BATTERS_FIXTURE });
    });
    expect(
      screen.queryByText("No batting chart data available."),
    ).not.toBeInTheDocument();

    // Resolving stale first response with empty array must NOT wipe chart
    await act(async () => {
      first.resolve({ data: [] });
    });
    expect(
      screen.queryByText("No batting chart data available."),
    ).not.toBeInTheDocument();

    // Switch to Top 5 -> non-finite/null runs filtered -> empty state
    await user.selectOptions(screen.getByRole("combobox"), "5");
    expect(
      await screen.findByText("No batting chart data available."),
    ).toBeInTheDocument();

    // Switching back triggers error + retry
    await user.selectOptions(screen.getByRole("combobox"), "10");
    expect(
      await screen.findByText("Unable to load data. Please try again."),
    ).toBeInTheDocument();
    expect(spy).toHaveBeenCalledTimes(4);
  });

  it.todo("known defect: TopBattersChart <Bar> omits fill color (renders pitch-black on dark card)");
  it.todo("known defect: TopBowlersTable and TopBattersChart hardcode outer mt-10 causing grid misalignment");
  it.todo("known defect: leaderboard tables lack overflow-x-auto wrappers and populated root text-white");
  it.todo("known defect: TopBattersChart <select> lacks id, name, or accessible label");
});
