import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { installMockApi } from "./helpers/mockApi.js";
import { expectRouteMarker } from "./helpers/profileMarker.js";

const VIEWPORTS = [
  { width: 1440, height: 900, label: "1440x900" },
  { width: 1280, height: 800, label: "1280x800" },
  { width: 1024, height: 768, label: "1024x768" },
  { width: 768, height: 1024, label: "768x1024" },
  { width: 390, height: 844, label: "390x844" },
  { width: 320, height: 568, label: "320x568" },
];

const THEMES = ["light", "dark"];
const ALL_ROUTES = [
  { path: "/", marker: "295,732" },
  { path: "/players", marker: "Total Players: 60" },
  { path: "/players/ba607b88", marker: "M Chinnaswamy Stadium" },
  { path: "/teams", marker: "Total Teams: 5" },
  { path: `/teams/${encodeURIComponent("Royal Challengers Bengaluru")}`, marker: "51.24%" },
  { path: "/matches", marker: "Total Matches: 60" },
  { path: "/matches/335982", marker: "222/3 (20.0 overs)" },
  { path: "/analytics", marker: "IPL Analytics" },
  { path: "/compare", marker: "Player Comparison" },
  { path: "/team-comparison", marker: "Team Comparison" },
];

const ARTIFACT_ROOT = process.env.CIQ_SCREENSHOT_ROOT || "test-artifacts/latest-run";
const PLAYER_OUT = path.resolve(ARTIFACT_ROOT, "step2m-player-comparison");
const TEAM_OUT = path.resolve(ARTIFACT_ROOT, "step2m-team-comparison");
const playerOverflow = [];
const teamOverflow = [];

function measureLayout() {
  const innerWidth = window.innerWidth;
  const scrollWidth = document.documentElement.scrollWidth;
  const headerRight = Math.round(document.querySelector("header")?.getBoundingClientRect().right || 0);
  const footerRight = Math.round(document.querySelector("footer")?.getBoundingClientRect().right || 0);
  return {
    innerWidth,
    scrollWidth,
    overflow: Math.max(0, scrollWidth - innerWidth),
    headerRight,
    footerRight,
    shellOverflow: Math.max(headerRight, footerRight) > innerWidth + 1,
  };
}

async function populatePlayerComparison(page) {
  const inputs = page.getByPlaceholder("Search player...");
  await inputs.nth(0).fill("koh");
  await page.getByRole("option", { name: "V Kohli" }).click();
  await inputs.nth(1).fill("sharma");
  await page.getByRole("option", { name: "RG Sharma" }).click();
  await page.locator("#main-content").getByRole("button", { name: "Compare" }).click();
  await expect(page.getByRole("region", { name: "Player comparison table" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "RG Sharma" })).toBeVisible();
}

async function populateTeamComparison(page) {
  const inputs = page.getByPlaceholder("Search team...");
  await inputs.nth(0).fill("roy");
  await page.getByRole("option", { name: "Royal Challengers Bengaluru" }).click();
  await inputs.nth(1).fill("mum");
  await page.getByRole("option", { name: "Mumbai Indians" }).click();
  await page.locator("#main-content").getByRole("button", { name: "Compare" }).click();
  await expect(page.getByRole("heading", { name: "Head to Head" })).toBeVisible();
  await expect(page.getByText("Mumbai Indians Wins")).toBeVisible();
}

test.describe("Step 2M Comparisons — 10-route migration, zero-refetch theme switch, and 24-capture matrix", () => {
  test.beforeAll(() => {
    fs.mkdirSync(PLAYER_OUT, { recursive: true });
    fs.mkdirSync(TEAM_OUT, { recursive: true });
  });

  test.afterAll(() => {
    fs.writeFileSync(
      path.join(PLAYER_OUT, "overflow-report.json"),
      JSON.stringify(playerOverflow, null, 2),
      "utf8",
    );
    fs.writeFileSync(
      path.join(TEAM_OUT, "overflow-report.json"),
      JSON.stringify(teamOverflow, null, 2),
      "utf8",
    );
  });

  test("all 10 routes are migrated with zero dark compatibility wrappers", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    const apiSpy = await installMockApi(page);

    for (const route of ALL_ROUTES) {
      await page.goto(route.path);
      await expectRouteMarker(page, route);
      const hasWrapper = await page.evaluate(() =>
        Boolean(document.querySelector("#main-content")?.firstElementChild?.className?.includes("bg-slate-950")),
      );
      expect(hasWrapper, `Unexpected bg-slate-950 wrapper on ${route.path}`).toBe(false);
    }

    apiSpy.assertClean();
  });

  test("populated comparisons preserve results across theme switch with zero refetching and support keyboard combobox selection", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    const apiSpy = await installMockApi(page);

    // Keyboard combobox selection on Player Comparison
    await page.goto("/compare");
    const inputs = page.getByPlaceholder("Search player...");
    await inputs.nth(0).fill("koh");
    await expect(page.getByRole("option", { name: "V Kohli" })).toBeVisible();
    await inputs.nth(0).press("ArrowDown");
    await inputs.nth(0).press("Enter");
    await inputs.nth(1).fill("sharma");
    await expect(page.getByRole("option", { name: "RG Sharma" })).toBeVisible();
    await inputs.nth(1).press("ArrowDown");
    await inputs.nth(1).press("Enter");
    await page.locator("#main-content").getByRole("button", { name: "Compare" }).click();
    await expect(page.getByRole("cell", { name: "RG Sharma" })).toBeVisible();

    const pReqCount = apiSpy.requests.length;
    await page.getByRole("radio", { name: "Dark theme" }).first().click();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains("dark")))
      .toBe(true);
    expect(apiSpy.requests.length).toBe(pReqCount);

    await page.goto("/team-comparison");
    await populateTeamComparison(page);
    const tReqCount = apiSpy.requests.length;
    await page.getByRole("radio", { name: "Light theme" }).first().click();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains("light")))
      .toBe(true);
    expect(apiSpy.requests.length).toBe(tReqCount);

    apiSpy.assertClean();
  });

  for (const theme of THEMES) {
    for (const vp of VIEWPORTS) {
      test(`${theme} ${vp.label} — player-comparison`, async ({ page }) => {
        await page.setViewportSize({ width: vp.width, height: vp.height });
        await page.addInitScript((t) => {
          window.localStorage.setItem("ciq-theme", t);
        }, theme);
        const apiSpy = await installMockApi(page);

        await page.goto("/compare");
        await populatePlayerComparison(page);
        await page.waitForTimeout(150);

        const measurement = await page.evaluate(measureLayout);
        expect(measurement.overflow).toBe(0);
        expect(measurement.shellOverflow).toBe(false);
        playerOverflow.push({ theme, viewport: vp.label, ...measurement });

        await page.screenshot({
          path: path.join(PLAYER_OUT, `${theme}-${vp.label}.png`),
          fullPage: true,
        });
        apiSpy.assertClean();
      });

      test(`${theme} ${vp.label} — team-comparison`, async ({ page }) => {
        await page.setViewportSize({ width: vp.width, height: vp.height });
        await page.addInitScript((t) => {
          window.localStorage.setItem("ciq-theme", t);
        }, theme);
        const apiSpy = await installMockApi(page);

        await page.goto("/team-comparison");
        await populateTeamComparison(page);
        await page.waitForTimeout(150);

        const measurement = await page.evaluate(measureLayout);
        expect(measurement.overflow).toBe(0);
        expect(measurement.shellOverflow).toBe(false);
        teamOverflow.push({ theme, viewport: vp.label, ...measurement });

        await page.screenshot({
          path: path.join(TEAM_OUT, `${theme}-${vp.label}.png`),
          fullPage: true,
        });
        apiSpy.assertClean();
      });
    }
  }
});
