import { expect, test } from "@playwright/test";
import { APP_ORIGIN, installMockApi } from "./helpers/mockApi.js";

test.describe("Step 2N route-level code splitting, caching, and chunk failure recovery", () => {
  test("lightweight routes never download the chart chunk; navigating to Analytics loads it lazily with persistent shell", async ({
    page,
  }) => {
    const jsRequests = [];
    page.on("response", (res) => {
      const url = res.url();
      if (url.startsWith(APP_ORIGIN) && url.endsWith(".js")) {
        jsRequests.push(url.replace(APP_ORIGIN, ""));
      }
    });

    const apiSpy = await installMockApi(page);

    for (const lightweight of [
      "/players",
      "/teams",
      `/teams/${encodeURIComponent("Royal Challengers Bengaluru")}`,
      "/matches",
      "/matches/335982",
      "/compare",
      "/team-comparison",
    ]) {
      jsRequests.length = 0;
      await page.goto(lightweight, { waitUntil: "networkidle" });
      expect(
        jsRequests.some((name) => name.includes("chartTheme-")),
        `Unexpected Recharts chunk loaded on ${lightweight}: ${jsRequests.join(", ")}`,
      ).toBe(false);
    }

    for (const chartRoute of ["/", "/analytics", "/players/ba607b88"]) {
      jsRequests.length = 0;
      await page.goto(chartRoute, { waitUntil: "networkidle" });
      expect(
        jsRequests.some((name) => name.includes("chartTheme-")),
        `Expected Recharts chunk on ${chartRoute}: ${jsRequests.join(", ")}`,
      ).toBe(true);
    }

    // Warm navigation from /players -> /analytics fetches chart chunk lazily while keeping header/footer mounted
    await page.goto("/players", { waitUntil: "networkidle" });
    await expect(page.getByText("Total Players: 60")).toBeVisible();
    await page.evaluate(() => {
      window.__ciqShellHeader = document.querySelector("header");
    });

    jsRequests.length = 0;
    await page.getByRole("link", { name: "Analytics" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "IPL Analytics" })).toBeVisible();
    await page.waitForLoadState("networkidle");

    expect(await page.evaluate(() => document.querySelector("header") === window.__ciqShellHeader)).toBe(true);
    expect(jsRequests.some((name) => name.includes("Analytics-"))).toBe(true);
    expect(jsRequests.some((name) => name.includes("chartTheme-"))).toBe(true);

    // Navigating back via history reuses cached chunks and preserves header
    jsRequests.length = 0;
    await page.goBack();
    await expect(page.getByText("Total Players: 60")).toBeVisible();
    expect(await page.evaluate(() => document.querySelector("header") === window.__ciqShellHeader)).toBe(true);
    expect(jsRequests).toEqual([]);

    apiSpy.assertClean();
  });

  test("slow lazy chunk shows accessible RouteFallback inside persistent shell and preserves theme across reload", async ({
    page,
  }) => {
    await page.addInitScript(() => {
      window.localStorage.setItem("ciq-theme", "dark");
    });
    const apiSpy = await installMockApi(page);
    await page.goto("/players", { waitUntil: "networkidle" });
    await expect(page.getByText("Total Players: 60")).toBeVisible();

    let releaseChunk;
    const gate = new Promise((resolve) => {
      releaseChunk = resolve;
    });
    await page.route("**/assets/Teams-*.js", async (route) => {
      await gate;
      await route.continue();
    });

    await page.getByRole("link", { name: "Teams" }).click();
    await expect(page.getByTestId("route-fallback")).toBeVisible();
    await expect(page.locator("header")).toBeVisible();
    await expect(page.locator("footer")).toBeVisible();

    releaseChunk();
    await expect(page.getByRole("heading", { level: 1, name: "Teams" })).toBeVisible();
    await page.reload({ waitUntil: "networkidle" });
    await expect(page.getByRole("heading", { level: 1, name: "Teams" })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.classList.contains("dark"))).toBe(true);

    apiSpy.assertClean();
  });

  test("failed lazy chunk renders RouteErrorBoundary inside persistent shell without auto-reload loops", async ({
    page,
  }) => {
    const apiSpy = await installMockApi(page, { allowConsoleErrors: true });
    let shouldFail = true;
    let navCount = 0;
    page.on("framenavigated", (frame) => {
      if (frame === page.mainFrame()) navCount += 1;
    });

    await page.route("**/assets/Teams-*.js", async (route) => {
      if (shouldFail) {
        shouldFail = false;
        await route.abort("failed");
        return;
      }
      await route.continue();
    });

    await page.goto("/teams");
    await expect(page.getByText("Unable to load this page")).toBeVisible();
    await expect(page.locator("header")).toBeVisible();
    await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Reload page" })).toBeVisible();
    // Must not auto-reload endlessly
    expect(navCount).toBeLessThanOrEqual(2);

    // Note: browsers cache rejected dynamic ES module imports per URL until reload,
    // so verify explicit Reload page button recovers cleanly without looping.
    await page.getByRole("button", { name: "Reload page" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Teams" })).toBeVisible();
    expect(apiSpy.unexpectedRequests).toEqual([]);
  });
});
