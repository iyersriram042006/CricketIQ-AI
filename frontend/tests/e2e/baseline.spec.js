import { expect, test } from "@playwright/test";
import { installMockApi } from "./helpers/mockApi.js";
import { expectRouteMarker } from "./helpers/profileMarker.js";

const ALL_ROUTES = [
  {
    name: "dashboard",
    path: "/",
    heading: "Cricket. Beyond the Scorecard.",
    marker: "V Kohli",
  },
  {
    name: "players",
    path: "/players",
    heading: "Players",
    marker: "Total Players: 60",
  },
  {
    name: "player-profile",
    path: "/players/ba607b88",
    heading: "Player Profile",
    marker: "M Chinnaswamy Stadium",
  },
  {
    name: "teams",
    path: "/teams",
    heading: "Teams",
    marker: "Royal Challengers Bengaluru",
  },
  {
    name: "team-profile",
    path: `/teams/${encodeURIComponent("Royal Challengers Bengaluru")}`,
    heading: "Team Profile",
    marker: "51.24%",
  },
  {
    name: "matches",
    path: "/matches",
    heading: "Matches",
    marker: "Total Matches: 60",
  },
  {
    name: "match-scorecard-super-over",
    path: "/matches/1082625",
    heading: "Match Scorecard",
    marker: "Mumbai Indians (Super Over)",
  },
  {
    name: "analytics",
    path: "/analytics",
    heading: "Analytics",
    marker: "Top Run Scorers",
  },
  {
    name: "player-comparison",
    path: "/compare",
    heading: "Player Comparison",
    marker: "Compare",
  },
  {
    name: "team-comparison",
    path: "/team-comparison",
    heading: "Team Comparison",
    marker: "Compare",
  },
];

test.describe("Baseline functional E2E regression suite", () => {
  for (const route of ALL_ROUTES) {
    test(`loads and refreshes cleanly: ${route.path}`, async ({ page }) => {
      const apiSpy = await installMockApi(page);

      await page.goto(route.path);
      await expect(
        page.getByRole("heading", { level: 1, name: route.heading }),
      ).toBeVisible();
      await expectRouteMarker(page, route);

      await page.reload();
      await expect(
        page.getByRole("heading", { level: 1, name: route.heading }),
      ).toBeVisible();
      await expectRouteMarker(page, route);

      apiSpy.assertClean();
    });
  }

  test("navigates across floating navbar and Compare menu cleanly", async ({ page }) => {
    const apiSpy = await installMockApi(page);
    await page.goto("/");

    const primaryChecks = [
      ["Players", "/players", "Total Players: 60"],
      ["Teams", "/teams", "Total Teams: 5"],
      ["Matches", "/matches", "Total Matches: 60"],
      ["Analytics", "/analytics", "Top Run Scorers"],
      ["Dashboard", "/", "295,732"],
    ];

    for (const [linkName, expectedPath, marker] of primaryChecks) {
      await page.getByRole("link", { name: linkName, exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`${expectedPath.replace("/", "\\/")}$`));
      await expect(page.getByText(marker).first()).toBeVisible();
    }

    const primaryNav = page.getByRole("navigation", { name: "Primary navigation" });
    await primaryNav.getByRole("button", { name: "Compare" }).click();
    await page.getByRole("menuitem", { name: /Player Comparison/ }).click();
    await expect(page).toHaveURL(/\/compare$/);
    await expect(page.getByRole("heading", { level: 1, name: "Player Comparison" })).toBeVisible();

    await primaryNav.getByRole("button", { name: "Compare" }).click();
    await page.getByRole("menuitem", { name: /Team Comparison/ }).click();
    await expect(page).toHaveURL(/\/team-comparison$/);
    await expect(page.getByRole("heading", { level: 1, name: "Team Comparison" })).toBeVisible();

    apiSpy.assertClean();
  });

  test("Players pagination, page sizes, search debounce, and sorting work via X-Total-Count", async ({
    page,
  }) => {
    const apiSpy = await installMockApi(page);
    await page.goto("/players");

    await expect(page.getByText("Showing 1-50 of 60 players")).toBeVisible();
    await page.getByRole("button", { name: "Next" }).click();
    await expect(page.getByText("Showing 51-60 of 60 players")).toBeVisible();

    await page.getByRole("combobox").selectOption("25");
    await expect(page.getByText("Showing 1-25 of 60 players")).toBeVisible();

    await page.getByRole("button", { name: "A → Z" }).click();
    await expect(page.getByRole("button", { name: "Z → A" })).toBeVisible();
    const lastSorted = apiSpy.requests.filter((r) => r.path === "/players").at(-1);
    expect(lastSorted.searchParams).toEqual({ skip: "0", limit: "25", sort: "desc" });

    await page.getByPlaceholder("Search player...").fill("Kohli");
    await expect(page.getByText("Showing 1-1 of 1 players")).toBeVisible();
    const lastSearch = apiSpy.requests.filter((r) => r.path === "/players").at(-1);
    expect(lastSearch.searchParams.q).toBe("Kohli");

    apiSpy.assertClean();
  });

  test("Matches pagination, search, and regular vs Super Over scorecards", async ({
    page,
  }) => {
    const apiSpy = await installMockApi(page);
    await page.goto("/matches");

    await expect(page.getByText("Showing 1-50 of 60 matches")).toBeVisible();
    await page.getByRole("button", { name: "Next" }).click();
    await expect(page.getByText("Showing 51-60 of 60 matches")).toBeVisible();

    await page.getByPlaceholder("Search by team, venue or season...").fill("2007/08");
    await expect(page.getByText("Showing 1-1 of 1 matches")).toBeVisible();
    await page.getByText("Royal Challengers Bangalore vs Kolkata Knight Riders").click();

    await expect(page).toHaveURL(/\/matches\/335982$/);
    await expect(page.getByText("222/3 (20.0 overs)")).toBeVisible();
    await expect(page.getByText("82/10 (15.1 overs)")).toBeVisible();
    await expect(page.getByText(/Super Over/)).toHaveCount(0);

    await page.goto("/matches/1082625");
    await expect(page.getByText("Mumbai Indians (Super Over)")).toBeVisible();
    await expect(page.getByText("Gujarat Lions (Super Over)")).toBeVisible();
    await expect(page.getByText("11/2 (1.0 overs)")).toBeVisible();

    apiSpy.assertClean();
  });

  test("PlayerComparison and TeamComparison replay exact retry parameters after edits", async ({
    page,
  }) => {
    let pCalls = 0;
    let tCalls = 0;
    const pParams = [];
    const tParams = [];

    const apiSpy = await installMockApi(page, {
      allowConsoleErrors: true,
      handler: (req) => {
        if (req.path === "/player-comparison") {
          pCalls += 1;
          pParams.push(req.searchParams);
          if (pCalls === 1) return { status: 503, body: { detail: "Unavailable" } };
        }
        if (req.path === "/teams/compare") {
          tCalls += 1;
          tParams.push(req.searchParams);
          if (tCalls === 1) return { status: 500, body: { detail: "Internal server error" } };
        }
        return false;
      },
    });

    await page.goto("/compare");
    const pInputs = page.getByPlaceholder("Search player...");
    await pInputs.nth(0).fill("koh");
    await page.getByRole("option", { name: "V Kohli" }).click();
    await pInputs.nth(1).fill("sharma");
    await page.getByRole("option", { name: "RG Sharma" }).click();
    await page.locator("#main-content").getByRole("button", { name: "Compare" }).click();

    await expect(
      page.getByText("Service temporarily unavailable. Please try again shortly."),
    ).toBeVisible();

    await pInputs.nth(1).fill("dhoni");
    await page.getByRole("option", { name: "MS Dhoni" }).click();
    await page.getByRole("button", { name: "Retry" }).click();

    await expect(page.getByRole("cell", { name: "RG Sharma" })).toBeVisible();
    expect(pParams).toEqual([
      { player1: "ba607b88", player2: "rg000001" },
      { player1: "ba607b88", player2: "rg000001" },
    ]);

    await page.goto("/team-comparison");
    const tInputs = page.getByPlaceholder("Search team...");
    await tInputs.nth(0).fill("roy");
    await page.getByRole("option", { name: "Royal Challengers Bengaluru" }).click();
    await tInputs.nth(1).fill("mum");
    await page.getByRole("option", { name: "Mumbai Indians" }).click();
    await page.locator("#main-content").getByRole("button", { name: "Compare" }).click();

    await expect(page.getByText("Unable to load data. Please try again.")).toBeVisible();

    await tInputs.nth(1).fill("che");
    await page.getByRole("option", { name: "Chennai Super Kings" }).click();
    await page.getByRole("button", { name: "Retry" }).click();

    await expect(page.getByText("Mumbai Indians Wins")).toBeVisible();
    expect(tParams).toEqual([
      { team1: "Royal Challengers Bengaluru", team2: "Mumbai Indians" },
      { team1: "Royal Challengers Bengaluru", team2: "Mumbai Indians" },
    ]);

    expect(apiSpy.unexpectedRequests).toEqual([]);
    expect(apiSpy.pageErrors).toEqual([]);
  });

  test("Loading, empty, error, retry, and independent profile section failures", async ({
    page,
  }) => {
    let failVenues = true;
    let releaseSeasonStats;
    const seasonStatsGate = new Promise((resolve) => {
      releaseSeasonStats = resolve;
    });
    const apiSpy = await installMockApi(page, {
      allowConsoleErrors: true,
      handler: async (req, route, corsHeaders) => {
        if (req.path === "/players/ba607b88/venues" && failVenues) {
          failVenues = false;
          await route.fulfill({
            status: 500,
            headers: corsHeaders(),
            body: JSON.stringify({ detail: "Internal server error" }),
          });
          return true;
        }
        if (req.path === "/players/ba607b88/opponents") {
          return { body: [] };
        }
        if (req.path === "/players/ba607b88/season-stats") {
          await seasonStatsGate;
          return false;
        }
        return false;
      },
    });

    await page.goto("/players/ba607b88");
    await expect(page.getByText("Loading season statistics...")).toBeVisible();
    await expect(page.getByRole("heading", { level: 2, name: "V Kohli" })).toBeVisible();
    await page.getByRole("button", { name: "Show opponent and venue statistics" }).click();
    await expect(page.getByRole("button", { name: "Hide opponent and venue statistics", expanded: true })).toBeVisible();
    await expect(page.getByText("No opponent statistics available.")).toBeVisible();
    await expect(page.getByText("Unable to load data. Please try again.")).toBeVisible();
    await expect(page.getByText("75*")).toBeVisible();
    releaseSeasonStats();
    await expect(page.getByText("165.85")).toBeVisible();

    const venueCallsBefore = apiSpy.requests.filter(
      (r) => r.path === "/players/ba607b88/venues",
    ).length;
    const overviewCallsBefore = apiSpy.requests.filter(
      (r) => r.path === "/players/ba607b88/batting/overview",
    ).length;

    await page.getByRole("button", { name: "Retry" }).click();
    await expect(page.getByText("M Chinnaswamy Stadium")).toBeVisible();

    expect(
      apiSpy.requests.filter((r) => r.path === "/players/ba607b88/venues").length,
    ).toBe(venueCallsBefore + 1);
    expect(
      apiSpy.requests.filter((r) => r.path === "/players/ba607b88/batting/overview").length,
    ).toBe(overviewCallsBefore);

    expect(apiSpy.unexpectedRequests).toEqual([]);
    expect(apiSpy.pageErrors).toEqual([]);
  });
});
