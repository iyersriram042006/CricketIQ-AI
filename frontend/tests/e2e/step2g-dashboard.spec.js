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
const OUTPUT_ROOT = path.resolve(
  process.env.CIQ_SCREENSHOT_ROOT || "test-artifacts/latest-run",
  "step2g-dashboard",
);
const overflowResults = [];

test.describe("Step 2G Dashboard redesign — themes, chart SVG tokens, and 12-capture matrix", () => {
  test.beforeAll(() => {
    fs.mkdirSync(OUTPUT_ROOT, { recursive: true });
  });

  test.afterAll(() => {
    fs.writeFileSync(
      path.join(OUTPUT_ROOT, "overflow-report.json"),
      JSON.stringify(overflowResults, null, 2),
      "utf8",
    );
  });

  test("removes dark compatibility wrapper on Dashboard only, resolves real Recharts bar fill in both themes, and preserves loaded data across theme switch", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    const apiSpy = await installMockApi(page);

    await page.goto("/");
    await expect(page.getByText("295,732")).toBeVisible();
    await expect(
      page.getByRole("img", { name: /Bar chart showing top 2/ }),
    ).toBeVisible();

    // Dashboard omits temporary bg-slate-950 wrapper
    const dashboardWrapperHasDarkFallback = await page.evaluate(() => {
      const inner = document.querySelector("#main-content")?.firstElementChild;
      return Boolean(inner?.className?.includes("bg-slate-950"));
    });
    expect(dashboardWrapperHasDarkFallback).toBe(false);

    // Light theme Recharts bar fill resolves cleanly
    await page.getByRole("radio", { name: "Light theme" }).first().click();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains("light")))
      .toBe(true);
    const barSelector = ".recharts-bar-rectangle path.recharts-rectangle";
    await expect(page.locator(barSelector).first()).toBeVisible();
    await expect
      .poll(() =>
        page
          .locator(barSelector)
          .first()
          .evaluate((el) => getComputedStyle(el).fill),
      )
      .toBe("rgb(0, 75, 211)");

    const requestCountBeforeSwitch = apiSpy.requests.length;

    // Switching to Dark preserves data (no extra API requests) & updates Recharts bar fill
    await page.getByRole("radio", { name: "Dark theme" }).first().click();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains("dark")))
      .toBe(true);
    await expect(page.getByText("295,732")).toBeVisible();
    await expect
      .poll(() =>
        page
          .locator(barSelector)
          .first()
          .evaluate((el) => getComputedStyle(el).fill),
      )
      .toBe("rgb(96, 165, 250)");
    expect(apiSpy.requests.length).toBe(requestCountBeforeSwitch);

    // All routes including /compare are migrated (no temporary bg-slate-950 wrapper)
    await page.goto("/compare");
    await expect(page.getByText("Player Comparison")).toBeVisible();
    const compareHasDarkWrapper = await page.evaluate(() => {
      const inner = document.querySelector("#main-content")?.firstElementChild;
      return Boolean(inner?.className?.includes("bg-slate-950"));
    });
    expect(compareHasDarkWrapper).toBe(false);

    apiSpy.assertClean();
  });

  for (const theme of THEMES) {
    for (const vp of VIEWPORTS) {
      test(`${theme} ${vp.label} — dashboard`, async ({ page }) => {
        await page.setViewportSize({ width: vp.width, height: vp.height });
        await page.addInitScript((t) => {
          window.localStorage.setItem("ciq-theme", t);
        }, theme);
        const apiSpy = await installMockApi(page);

        await page.goto("/");
        await expect(
          page.getByRole("heading", { level: 1, name: "Cricket. Beyond the Scorecard." }),
        ).toBeVisible();
        await expect(page.getByText("295,732")).toBeVisible();
        await expect(
          page.getByRole("img", { name: /Bar chart showing top 2/ }),
        ).toBeVisible();
        await page.waitForTimeout(200);

        const measurement = await page.evaluate(() => {
          const innerWidth = window.innerWidth;
          const scrollWidth = document.documentElement.scrollWidth;
          const header = document.querySelector("header");
          const footer = document.querySelector("footer");
          const headerRight = header ? Math.round(header.getBoundingClientRect().right) : 0;
          const footerRight = footer ? Math.round(footer.getBoundingClientRect().right) : 0;
          return {
            innerWidth,
            scrollWidth,
            overflow: Math.max(0, scrollWidth - innerWidth),
            headerRight,
            footerRight,
            shellOverflow: Math.max(headerRight, footerRight) > innerWidth + 1,
          };
        });

        expect(measurement.overflow).toBe(0);
        expect(measurement.shellOverflow).toBe(false);

        overflowResults.push({
          theme,
          viewport: vp.label,
          ...measurement,
        });

        const filePath = path.join(OUTPUT_ROOT, `${theme}-${vp.label}.png`);
        await page.screenshot({ path: filePath, fullPage: true });

        apiSpy.assertClean();
      });
    }
  }
});
