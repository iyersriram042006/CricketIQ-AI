import fs from "node:fs";
import path from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { installMockApi } from "./helpers/mockApi.js";
import { expectRouteMarker } from "./helpers/profileMarker.js";

const REPORT_DIR = path.resolve(
  process.env.CIQ_SCREENSHOT_ROOT || "test-artifacts/step2o-release-candidate",
);
const REPORT_PATH = path.join(REPORT_DIR, "axe-report.json");
const WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

const ROUTES = [
  { name: "dashboard", path: "/", marker: "295,732" },
  { name: "players", path: "/players", marker: "Total Players: 60" },
  { name: "player-profile", path: "/players/ba607b88", marker: "M Chinnaswamy Stadium" },
  { name: "teams", path: "/teams", marker: "Royal Challengers Bengaluru" },
  {
    name: "team-profile",
    path: `/teams/${encodeURIComponent("Royal Challengers Bengaluru")}`,
    marker: "51.24%",
  },
  { name: "matches", path: "/matches", marker: "Total Matches: 60" },
  { name: "match-scorecard", path: "/matches/1082625", marker: "Mumbai Indians (Super Over)" },
  { name: "analytics", path: "/analytics", marker: "Top Run Scorers" },
  { name: "player-comparison", path: "/compare", marker: "Player Comparison" },
  { name: "team-comparison", path: "/team-comparison", marker: "Team Comparison" },
];

const MOBILE_ROUTES = [
  { name: "dashboard", path: "/", marker: "295,732" },
  { name: "player-profile", path: "/players/ba607b88", marker: "M Chinnaswamy Stadium" },
  { name: "match-scorecard", path: "/matches/1082625", marker: "Mumbai Indians (Super Over)" },
  { name: "teams", path: "/teams", marker: "Royal Challengers Bengaluru" },
];

function summarizeAxe(results, context) {
  return {
    ...context,
    violations: results.violations.map((v) => ({
      id: v.id,
      impact: v.impact,
      help: v.help,
      description: v.description,
      tags: v.tags,
      nodeCount: v.nodes.length,
      nodes: v.nodes.map((n) => ({
        target: n.target,
        html: n.html.slice(0, 180),
        failureSummary: n.failureSummary,
      })),
    })),
    incompleteCount: results.incomplete.length,
    passesCount: results.passes.length,
  };
}

function appendReport(entries) {
  fs.mkdirSync(REPORT_DIR, { recursive: true });
  let existing = [];
  if (fs.existsSync(REPORT_PATH)) {
    try {
      existing = JSON.parse(fs.readFileSync(REPORT_PATH, "utf8"));
    } catch {
      existing = [];
    }
  }
  const byKey = new Map(existing.map((e) => [`${e.scan}:${e.theme}:${e.viewport}`, e]));
  for (const entry of entries) {
    byKey.set(`${entry.scan}:${entry.theme}:${entry.viewport}`, entry);
  }
  fs.writeFileSync(REPORT_PATH, JSON.stringify([...byKey.values()], null, 2), "utf8");
}

function assertNoSeriousOrCritical(summary) {
  const severe = summary.violations.filter(
    (v) => v.impact === "critical" || v.impact === "serious",
  );
  expect(
    severe,
    `Axe critical/serious violations in ${summary.scan} (${summary.theme}, ${summary.viewport}): ${JSON.stringify(severe, null, 2)}`,
  ).toEqual([]);
}

test.describe("Step 2O.1 axe-core WCAG 2.0/2.1/2.2 A/AA accessibility audit", () => {
  test.beforeAll(() => {
    fs.mkdirSync(REPORT_DIR, { recursive: true });
    if (fs.existsSync(REPORT_PATH)) {
      fs.unlinkSync(REPORT_PATH);
    }
  });

  test("all 10 routes pass axe audit in light and dark themes (desktop 1280x800)", async ({
    browser,
  }) => {
    const entries = [];
    const severeErrors = [];
    for (const theme of ["light", "dark"]) {
      const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
      const page = await context.newPage();
      await page.addInitScript((t) => window.localStorage.setItem("ciq-theme", t), theme);
      const apiSpy = await installMockApi(page);

      for (const route of ROUTES) {
        await page.goto(route.path);
        await expectRouteMarker(page, route);
        await page.evaluate(() => document.fonts.ready);

        const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
        const summary = summarizeAxe(results, {
          scan: route.name,
          path: route.path,
          theme,
          viewport: "1280x800",
        });
        entries.push(summary);
        appendReport([summary]);
        const severe = summary.violations.filter(
          (v) => v.impact === "critical" || v.impact === "serious",
        );
        if (severe.length > 0) {
          severeErrors.push({ scan: summary.scan, theme, viewport: summary.viewport, severe });
        }
      }

      apiSpy.assertClean();
      await context.close();
    }
    expect(severeErrors, JSON.stringify(severeErrors, null, 2)).toEqual([]);
  });

  test("interactive overlays, comboboxes, populated comparisons, loading, error, and NotFound states pass axe audit", async ({
    browser,
  }) => {
    const entries = [];

    // 1. Compare dropdown open, Player/Team combobox open, populated comparisons
    {
      const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
      const page = await context.newPage();
      const apiSpy = await installMockApi(page);

      await page.goto("/");
      await expect(page.getByText("295,732").first()).toBeVisible();
      await page.getByRole("button", { name: "Compare" }).click();
      await expect(page.getByRole("menu", { name: "Comparison pages" })).toBeVisible();
      const compareMenuSummary = summarizeAxe(
        await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze(),
        { scan: "compare-dropdown-open", path: "/", theme: "light", viewport: "1280x800" },
      );
      entries.push(compareMenuSummary);
      appendReport([compareMenuSummary]);
      assertNoSeriousOrCritical(compareMenuSummary);

      // Player combobox open & populated comparison
      await page.goto("/compare");
      const p1 = page.getByRole("combobox", { name: "Search player 1" });
      await p1.fill("Ko");
      await expect(page.getByRole("option", { name: "V Kohli" })).toBeVisible();
      const playerComboSummary = summarizeAxe(
        await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze(),
        { scan: "player-combobox-open", path: "/compare", theme: "light", viewport: "1280x800" },
      );
      entries.push(playerComboSummary);
      appendReport([playerComboSummary]);
      assertNoSeriousOrCritical(playerComboSummary);

      await page.getByRole("option", { name: "V Kohli" }).click();
      const p2 = page.getByRole("combobox", { name: "Search player 2" });
      await p2.fill("Sh");
      await page.getByRole("option", { name: "RG Sharma" }).click();
      await page.locator("#main-content").getByRole("button", { name: "Compare" }).click();
      await expect(page.getByText("9,336").first()).toBeVisible();
      const playerCompSummary = summarizeAxe(
        await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze(),
        { scan: "player-comparison-populated", path: "/compare", theme: "light", viewport: "1280x800" },
      );
      entries.push(playerCompSummary);
      appendReport([playerCompSummary]);
      assertNoSeriousOrCritical(playerCompSummary);

      // Team combobox open & populated comparison (exact Chennai Super Kings selection)
      await page.goto("/team-comparison");
      const t1 = page.getByRole("combobox", { name: "Search team 1" });
      await t1.fill("Mu");
      await page.getByRole("option", { name: "Mumbai Indians" }).click();
      const t2 = page.getByRole("combobox", { name: "Search team 2" });
      await t2.fill("Ch");
      await expect(page.getByRole("option", { name: "Chennai Super Kings" })).toBeVisible();
      const teamComboSummary = summarizeAxe(
        await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze(),
        { scan: "team-combobox-open", path: "/team-comparison", theme: "light", viewport: "1280x800" },
      );
      entries.push(teamComboSummary);
      appendReport([teamComboSummary]);
      assertNoSeriousOrCritical(teamComboSummary);

      await page.getByRole("option", { name: "Chennai Super Kings" }).click();
      await page.locator("#main-content").getByRole("button", { name: "Compare" }).click();
      await expect(page.getByText("Head-to-Head").first()).toBeVisible();
      const teamCompSummary = summarizeAxe(
        await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze(),
        { scan: "team-comparison-populated", path: "/team-comparison", theme: "light", viewport: "1280x800" },
      );
      entries.push(teamCompSummary);
      appendReport([teamCompSummary]);
      assertNoSeriousOrCritical(teamCompSummary);

      apiSpy.assertClean();
      await context.close();
    }

    // 2. Mobile navigation drawer open (390x844 light & 320x568 dark)
    for (const cfg of [
      { width: 390, height: 844, theme: "light" },
      { width: 320, height: 568, theme: "dark" },
    ]) {
      const context = await browser.newContext({ viewport: { width: cfg.width, height: cfg.height } });
      const page = await context.newPage();
      await page.addInitScript((t) => window.localStorage.setItem("ciq-theme", t), cfg.theme);
      const apiSpy = await installMockApi(page);

      await page.goto("/");
      await expect(page.getByText("295,732").first()).toBeVisible();
      await page.getByRole("button", { name: "Open navigation menu" }).click();
      await expect(page.getByRole("dialog", { name: "Navigation menu" })).toBeVisible();
      const drawerSummary = summarizeAxe(
        await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze(),
        { scan: "mobile-drawer-open", path: "/", theme: cfg.theme, viewport: `${cfg.width}x${cfg.height}` },
      );
      entries.push(drawerSummary);
      appendReport([drawerSummary]);
      assertNoSeriousOrCritical(drawerSummary);

      apiSpy.assertClean();
      await context.close();
    }

    // 3. Loading state
    {
      let release;
      const gate = new Promise((resolve) => {
        release = resolve;
      });
      const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
      const page = await context.newPage();
      const apiSpy = await installMockApi(page, {
        handler: async (req) => {
          if (req.path === "/players") {
            await gate;
          }
          return false;
        },
      });
      await page.goto("/players");
      await expect(page.getByRole("status").first()).toBeVisible();
      const loadingSummary = summarizeAxe(
        await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze(),
        { scan: "loading-state-players", path: "/players", theme: "light", viewport: "1280x800" },
      );
      entries.push(loadingSummary);
      appendReport([loadingSummary]);
      assertNoSeriousOrCritical(loadingSummary);
      release();
      await expect(page.getByText("Total Players: 60")).toBeVisible();
      apiSpy.assertClean();
      await context.close();
    }

    // 4. Error state
    {
      const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
      const page = await context.newPage();
      const apiSpy = await installMockApi(page, {
        allowConsoleErrors: true,
        handler: async (req) => {
          if (req.path === "/players") {
            return { status: 500, body: { detail: "Internal server error" } };
          }
          return false;
        },
      });
      await page.goto("/players");
      await expect(page.getByRole("alert")).toBeVisible();
      const errorSummary = summarizeAxe(
        await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze(),
        { scan: "error-state-players", path: "/players", theme: "light", viewport: "1280x800" },
      );
      entries.push(errorSummary);
      appendReport([errorSummary]);
      assertNoSeriousOrCritical(errorSummary);
      expect(apiSpy.unexpectedRequests).toEqual([]);
      await context.close();
    }

    // 5. NotFound page (light & dark)
    for (const theme of ["light", "dark"]) {
      const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
      const page = await context.newPage();
      await page.addInitScript((t) => window.localStorage.setItem("ciq-theme", t), theme);
      const apiSpy = await installMockApi(page);
      await page.goto("/this-route-does-not-exist");
      await expect(page.getByRole("heading", { level: 1, name: "Page not found" })).toBeVisible();
      const notFoundSummary = summarizeAxe(
        await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze(),
        { scan: "not-found", path: "/this-route-does-not-exist", theme, viewport: "1280x800" },
      );
      entries.push(notFoundSummary);
      appendReport([notFoundSummary]);
      assertNoSeriousOrCritical(notFoundSummary);
      apiSpy.assertClean();
      await context.close();
    }

    appendReport(entries);
  });

  test("representative mobile layouts (320x568 and 390x844) pass axe audit", async ({
    browser,
  }) => {
    const entries = [];
    const severeErrors = [];
    for (const vp of [
      { width: 320, height: 568, label: "320x568", theme: "light" },
      { width: 390, height: 844, label: "390x844", theme: "dark" },
    ]) {
      const context = await browser.newContext({ viewport: { width: vp.width, height: vp.height } });
      const page = await context.newPage();
      await page.addInitScript((t) => window.localStorage.setItem("ciq-theme", t), vp.theme);
      const apiSpy = await installMockApi(page);

      for (const route of MOBILE_ROUTES) {
        await page.goto(route.path);
        await expectRouteMarker(page, route);
        await page.evaluate(() => document.fonts.ready);

        const summary = summarizeAxe(
          await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze(),
          { scan: `mobile-${route.name}`, path: route.path, theme: vp.theme, viewport: vp.label },
        );
        entries.push(summary);
        appendReport([summary]);
        const severe = summary.violations.filter(
          (v) => v.impact === "critical" || v.impact === "serious",
        );
        if (severe.length > 0) {
          severeErrors.push({ scan: summary.scan, theme: vp.theme, viewport: vp.label, severe });
        }
      }

      apiSpy.assertClean();
      await context.close();
    }
    expect(severeErrors, JSON.stringify(severeErrors, null, 2)).toEqual([]);
  });
});
