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
const OUT_DIR = path.resolve(
  process.env.CIQ_SCREENSHOT_ROOT || "test-artifacts/latest-run",
  "step2l-analytics",
);
const overflowResults = [];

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

test.describe("Step 2L IPL Analytics — themes, chart tokens, wrapper removal, and 12-capture matrix", () => {
  test.beforeAll(() => {
    fs.mkdirSync(OUT_DIR, { recursive: true });
  });

  test.afterAll(() => {
    fs.writeFileSync(
      path.join(OUT_DIR, "overflow-report.json"),
      JSON.stringify(overflowResults, null, 2),
      "utf8",
    );
  });

  test("removes dark wrapper on /analytics, updates semantic chart colors without refetch, switches chart limit, and confirms comparison routes are migrated", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    const apiSpy = await installMockApi(page);

    await page.goto("/analytics");
    await expect(page.getByRole("heading", { level: 1, name: "IPL Analytics" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Orange Cap" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Purple Cap" })).toBeVisible();
    await expect(page.getByText("All-Time Runs")).toBeVisible();
    await expect(page.getByText("All-Time Wickets")).toBeVisible();

    expect(
      await page.evaluate(() =>
        Boolean(document.querySelector("#main-content")?.firstElementChild?.className?.includes("bg-slate-950")),
      ),
    ).toBe(false);

    const barSelector = ".recharts-bar-rectangle path";
    await expect
      .poll(() =>
        page
          .locator(barSelector)
          .first()
          .evaluate((el) => getComputedStyle(el).fill),
      )
      .toBe("rgb(0, 75, 211)");

    const reqCountBeforeSwitch = apiSpy.requests.length;
    await page.getByRole("radio", { name: "Dark theme" }).first().click();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains("dark")))
      .toBe(true);
    await expect
      .poll(() =>
        page
          .locator(barSelector)
          .first()
          .evaluate((el) => getComputedStyle(el).fill),
      )
      .toBe("rgb(96, 165, 250)");
    expect(apiSpy.requests.length).toBe(reqCountBeforeSwitch);

    // Chart limit switch issues /analytics/top-batters?limit=20 cleanly
    await page.getByLabel("Show", { exact: true }).selectOption("20");
    await expect
      .poll(() =>
        apiSpy.requests.some(
          (r) => r.path === "/analytics/top-batters" && r.searchParams.limit === "20",
        ),
      )
      .toBe(true);

    // Comparison routes are now migrated (no temporary dark wrapper)
    await page.goto("/compare");
    await expect(page.getByText("Player Comparison")).toBeVisible();
    expect(
      await page.evaluate(() =>
        Boolean(document.querySelector("#main-content")?.firstElementChild?.className?.includes("bg-slate-950")),
      ),
    ).toBe(false);

    await page.goto("/team-comparison");
    await expect(page.getByText("Team Comparison")).toBeVisible();
    expect(
      await page.evaluate(() =>
        Boolean(document.querySelector("#main-content")?.firstElementChild?.className?.includes("bg-slate-950")),
      ),
    ).toBe(false);

    apiSpy.assertClean();
  });

  for (const theme of THEMES) {
    for (const vp of VIEWPORTS) {
      test(`${theme} ${vp.label} — analytics`, async ({ page }) => {
        await page.setViewportSize({ width: vp.width, height: vp.height });
        await page.addInitScript((t) => {
          window.localStorage.setItem("ciq-theme", t);
        }, theme);
        const apiSpy = await installMockApi(page);

        await page.goto("/analytics");
        await expect(page.getByRole("heading", { level: 1, name: "IPL Analytics" })).toBeVisible();
        await expect(page.getByRole("heading", { name: "Orange Cap" })).toBeVisible();
        await expect(page.getByRole("heading", { name: "Purple Cap" })).toBeVisible();
        await expect(page.getByRole("heading", { name: "Top Teams" })).toBeVisible();
        await page.waitForTimeout(200);

        const measurement = await page.evaluate(measureLayout);
        expect(measurement.overflow).toBe(0);
        expect(measurement.shellOverflow).toBe(false);
        overflowResults.push({ theme, viewport: vp.label, ...measurement });

        await page.screenshot({
          path: path.join(OUT_DIR, `${theme}-${vp.label}.png`),
          fullPage: true,
        });
        apiSpy.assertClean();
      });
    }
  }
});
