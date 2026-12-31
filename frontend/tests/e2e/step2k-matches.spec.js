import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { installMockApi } from "./helpers/mockApi.js";

const VIEWPORTS = [
  { width: 1440, height: 900, label: "1440x900" },
  { width: 1280, height: 800, label: "1280x800" },
  { width: 1024, height: 768, label: "1024x768" },
  { width: 768, height: 1024, label: "768x1024" },
  { width: 390, height: 844, label: "390x844" },
  { width: 320, height: 568, label: "320x568" },
];

const THEMES = ["light", "dark"];
const SUPER_OVER_VIEWPORTS = [
  { width: 1440, height: 900, label: "1440x900" },
  { width: 390, height: 844, label: "390x844" },
];

const ARTIFACT_ROOT = process.env.CIQ_SCREENSHOT_ROOT || "test-artifacts/latest-run";
const MATCHES_OUT = path.resolve(ARTIFACT_ROOT, "step2k-matches");
const SCORECARD_OUT = path.resolve(ARTIFACT_ROOT, "step2k-match-scorecard");
const matchesOverflow = [];
const scorecardOverflow = [];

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

test.describe("Step 2K Matches directory and Match Scorecard — themes, wrapper removal, Super Over, and 28-capture matrix", () => {
  test.beforeAll(() => {
    fs.mkdirSync(MATCHES_OUT, { recursive: true });
    fs.mkdirSync(SCORECARD_OUT, { recursive: true });
  });

  test.afterAll(() => {
    fs.writeFileSync(
      path.join(MATCHES_OUT, "overflow-report.json"),
      JSON.stringify(matchesOverflow, null, 2),
      "utf8",
    );
    fs.writeFileSync(
      path.join(SCORECARD_OUT, "overflow-report.json"),
      JSON.stringify(scorecardOverflow, null, 2),
      "utf8",
    );
  });

  test("removes dark wrapper on /matches and /matches/:matchId, preserves data across theme switch, supports keyboard link nav, and confirms /compare is migrated", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    const apiSpy = await installMockApi(page);

    await page.goto("/matches");
    await expect(page.getByRole("heading", { level: 1, name: "Matches" })).toBeVisible();
    await expect(page.getByText("Total Matches: 60")).toBeVisible();

    expect(
      await page.evaluate(() =>
        Boolean(document.querySelector("#main-content")?.firstElementChild?.className?.includes("bg-slate-950")),
      ),
    ).toBe(false);

    const matchesReqCount = apiSpy.requests.length;
    await page.getByRole("radio", { name: "Dark theme" }).first().click();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains("dark")))
      .toBe(true);
    expect(apiSpy.requests.length).toBe(matchesReqCount);

    // Keyboard activation of semantic match card link
    const firstMatchLink = page.getByRole("link", {
      name: /Royal Challengers Bangalore vs Kolkata Knight Riders/,
    });
    await firstMatchLink.focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/matches\/335982$/);
    await expect(page.getByText("222/3 (20.0 overs)")).toBeVisible();
    await expect(page.getByText(/Super Over/)).toHaveCount(0);

    expect(
      await page.evaluate(() =>
        Boolean(document.querySelector("#main-content")?.firstElementChild?.className?.includes("bg-slate-950")),
      ),
    ).toBe(false);

    const scorecardReqCount = apiSpy.requests.length;
    await page.getByRole("radio", { name: "Light theme" }).first().click();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains("light")))
      .toBe(true);
    expect(apiSpy.requests.length).toBe(scorecardReqCount);

    // /compare is now migrated (no temporary dark wrapper)
    await page.goto("/compare");
    await expect(page.getByText("Player Comparison")).toBeVisible();
    expect(
      await page.evaluate(() =>
        Boolean(document.querySelector("#main-content")?.firstElementChild?.className?.includes("bg-slate-950")),
      ),
    ).toBe(false);

    apiSpy.assertClean();
  });

  for (const theme of THEMES) {
    for (const vp of VIEWPORTS) {
      test(`${theme} ${vp.label} — matches`, async ({ page }) => {
        await page.setViewportSize({ width: vp.width, height: vp.height });
        await page.addInitScript((t) => {
          window.localStorage.setItem("ciq-theme", t);
        }, theme);
        const apiSpy = await installMockApi(page);

        await page.goto("/matches");
        await expect(page.getByRole("heading", { level: 1, name: "Matches" })).toBeVisible();
        await expect(page.getByText("Total Matches: 60")).toBeVisible();
        await expect(page.getByText("Showing 1-50 of 60 matches")).toBeVisible();
        await page.waitForTimeout(150);

        const measurement = await page.evaluate(measureLayout);
        expect(measurement.overflow).toBe(0);
        expect(measurement.shellOverflow).toBe(false);
        matchesOverflow.push({ theme, viewport: vp.label, ...measurement });

        await page.screenshot({
          path: path.join(MATCHES_OUT, `${theme}-${vp.label}.png`),
          fullPage: true,
        });
        apiSpy.assertClean();
      });

      test(`${theme} ${vp.label} — match-scorecard (regular 335982)`, async ({ page }) => {
        await page.setViewportSize({ width: vp.width, height: vp.height });
        await page.addInitScript((t) => {
          window.localStorage.setItem("ciq-theme", t);
        }, theme);
        const apiSpy = await installMockApi(page);

        await page.goto("/matches/335982");
        await expect(page.getByRole("heading", { level: 1, name: "Match Scorecard" })).toBeVisible();
        await expect(page.getByText("222/3 (20.0 overs)")).toBeVisible();
        await expect(page.getByText("82/10 (15.1 overs)")).toBeVisible();
        await page.waitForTimeout(150);

        const measurement = await page.evaluate(measureLayout);
        expect(measurement.overflow).toBe(0);
        expect(measurement.shellOverflow).toBe(false);
        scorecardOverflow.push({ theme, variant: "regular", viewport: vp.label, ...measurement });

        await page.screenshot({
          path: path.join(SCORECARD_OUT, `${theme}-${vp.label}.png`),
          fullPage: true,
        });
        apiSpy.assertClean();
      });
    }

    for (const vp of SUPER_OVER_VIEWPORTS) {
      test(`${theme} ${vp.label} — match-scorecard (Super Over 1082625)`, async ({ page }) => {
        await page.setViewportSize({ width: vp.width, height: vp.height });
        await page.addInitScript((t) => {
          window.localStorage.setItem("ciq-theme", t);
        }, theme);
        const apiSpy = await installMockApi(page);

        await page.goto("/matches/1082625");
        await expect(page.getByRole("heading", { level: 1, name: "Match Scorecard" })).toBeVisible();
        await expect(page.getByText("Mumbai Indians (Super Over)")).toBeVisible();
        await expect(page.getByText("Gujarat Lions (Super Over)")).toBeVisible();
        await expect(page.getByText("11/2 (1.0 overs)")).toBeVisible();
        await page.waitForTimeout(150);

        const measurement = await page.evaluate(measureLayout);
        expect(measurement.overflow).toBe(0);
        expect(measurement.shellOverflow).toBe(false);
        scorecardOverflow.push({ theme, variant: "super-over", viewport: vp.label, ...measurement });

        await page.screenshot({
          path: path.join(SCORECARD_OUT, `super-over-${theme}-${vp.label}.png`),
          fullPage: true,
        });
        apiSpy.assertClean();
      });
    }
  }
});
