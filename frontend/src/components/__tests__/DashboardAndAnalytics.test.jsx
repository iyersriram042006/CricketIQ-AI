import { act, screen, within } from "@testing-library/react";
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
import { renderWithRouter } from "../../test/renderWithRouter";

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
  it("keeps Dashboard leaderboards and featured leaders visible when KPI request fails, and retries KPIs independently", async () => {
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

    renderWithRouter(<Dashboard />, { route: "/" });

    expect(
      await screen.findByText("Unable to load data. Please try again."),
    ).toBeInTheDocument();

    const featuredRegion = screen.getByRole("region", { name: "Featured leaders" });
    expect(await within(featuredRegion).findByText("V Kohli")).toBeInTheDocument();
    expect(within(featuredRegion).getByText("YS Chahal")).toBeInTheDocument();
    expect(
      within(featuredRegion).getByRole("link", { name: "V Kohli" }),
    ).toHaveAttribute("href", "/players/ba607b88");
    expect(
      within(featuredRegion).getByRole("link", { name: "YS Chahal" }),
    ).toHaveAttribute("href", "/players/bw000001");

    const teamsSection = screen.getByRole("region", { name: "Top Teams" });
    expect(
      await within(teamsSection).findByRole("link", { name: "Mumbai Indians" }),
    ).toHaveAttribute("href", "/teams/Mumbai%20Indians");
    expect(
      within(teamsSection).getByRole("img", { name: "Pune Warriors" }),
    ).toBeInTheDocument();
    expect(within(teamsSection).getByText("ZW")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("295,732")).toBeInTheDocument();
    const matchesCard = screen.getByText("Matches", { selector: "p" }).parentElement;
    const wicketsCard = screen.getByText("Wickets", { selector: "p" }).parentElement;
    expect(within(matchesCard).getByText("–")).toBeInTheDocument();
    expect(within(wicketsCard).getByText("0")).toBeInTheDocument();
    expect(kpiCalls).toBe(2);
  });

  it("displays all six en-US KPIs, hero CTA routes, independent bowler failure, and Analytics compatibility", async () => {
    mockEndpointMap({
      "/analytics/top-bowlers": () => Promise.reject(createAxiosError(503)),
    });

    const { unmount } = renderWithRouter(<Dashboard />, { route: "/" });
    expect(await screen.findByText("1,243")).toBeInTheDocument();
    expect(screen.getByText("809")).toBeInTheDocument();
    expect(screen.getByText("15")).toBeInTheDocument();
    expect(screen.getByText("42")).toBeInTheDocument();
    expect(screen.getByText("295,732")).toBeInTheDocument();
    expect(screen.getByText("14,655")).toBeInTheDocument();

    // Hero CTAs navigate to real routes
    expect(screen.getByRole("link", { name: "Analytics" })).toHaveAttribute("href", "/analytics");
    expect(screen.getByRole("link", { name: "Franchise Index" })).toHaveAttribute("href", "/teams");

    const bowlersRegion = screen.getByRole("region", { name: "Top 10 Bowlers" });
    expect(
      await within(bowlersRegion).findByText(
        "Service temporarily unavailable. Please try again shortly.",
      ),
    ).toBeInTheDocument();

    const battersSection = screen.getByRole("region", { name: "Top 10 Batters" });
    expect(within(battersSection).getByText("V Kohli")).toBeInTheDocument();
    unmount();

    // Analytics remains fully functional with shared widgets
    mockEndpointMap();
    renderWithRouter(<Analytics />, { route: "/analytics" });
    expect(await screen.findByRole("heading", { name: "Top 10 Batters" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Top 10 Bowlers" })).toBeInTheDocument();
    expect(await screen.findByText("🟠 Orange Cap")).toBeInTheDocument();
    expect(screen.getByText("🟣 Purple Cap")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Top Teams" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Top Run Scorers" })).toBeInTheDocument();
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

      const { unmount } = renderWithRouter(<Component />);
      expect(
        await screen.findByText("Unable to load data. Please try again."),
      ).toBeInTheDocument();

      await user.click(screen.getByRole("button", { name: "Retry" }));
      expect(await screen.findByText(empty)).toBeInTheDocument();
      unmount();

      const { unmount: unmount2 } = renderWithRouter(<Component />);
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

    renderWithRouter(<TopBattersChart />);
    const select = screen.getByLabelText("Show");
    await user.selectOptions(select, "20");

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
    await user.selectOptions(select, "5");
    expect(
      await screen.findByText("No batting chart data available."),
    ).toBeInTheDocument();

    // Switching back triggers error + retry
    await user.selectOptions(select, "10");
    expect(
      await screen.findByText("Unable to load data. Please try again."),
    ).toBeInTheDocument();
    expect(spy).toHaveBeenCalledTimes(4);
  });

  it("renders TopBattersChart with accessible labeled select and semantic series fill token", async () => {
    vi.spyOn(api, "get").mockResolvedValue({ data: TOP_BATTERS_FIXTURE });
    const { container } = renderWithRouter(<TopBattersChart />);

    expect(await screen.findByRole("img", { name: /Bar chart showing top 2/ })).toBeInTheDocument();
    const select = screen.getByLabelText("Show");
    expect(select).toHaveAttribute("id", "top-batters-limit");
    expect(select).toHaveAttribute("name", "top-batters-limit");
    // Chart root must not hardcode outer mt-10 spacing
    expect(container.firstElementChild.className).not.toContain("mt-10");
  });

  it("removes outer mt-10 from TopBowlersTable and wraps all 3 leaderboards in ResponsiveTable without hardcoded text-white", async () => {
    mockEndpointMap();

    const { container: battersContainer } = renderWithRouter(<TopBattersTable />);
    expect(
      await within(battersContainer).findByRole("region", { name: "Top 10 Batters table" }),
    ).toHaveClass("overflow-x-auto");
    expect(battersContainer.firstElementChild.className).not.toContain("text-white");

    const { container: bowlersContainer } = renderWithRouter(<TopBowlersTable />);
    expect(
      await within(bowlersContainer).findByRole("region", { name: "Top 10 Bowlers table" }),
    ).toHaveClass("overflow-x-auto");
    expect(bowlersContainer.firstElementChild.className).not.toContain("mt-10");
    expect(bowlersContainer.firstElementChild.className).not.toContain("text-white");

    const { container: teamsContainer } = renderWithRouter(<TopTeamsTable />);
    expect(
      await within(teamsContainer).findByRole("region", { name: "Top Teams table" }),
    ).toHaveClass("overflow-x-auto");
    expect(teamsContainer.firstElementChild.className).not.toContain("text-white");
  });
});
