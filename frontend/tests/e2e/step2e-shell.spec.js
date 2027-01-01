import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { installMockApi } from "./helpers/mockApi.js";
import { expectRouteMarker } from "./helpers/profileMarker.js";

const VIEWPORTS = [
  { width: 1440, height: 900, label: "1440x900" },
  { width: 1024, height: 768, label: "1024x768" },
  { width: 768, height: 1024, label: "768x1024" },
  { width: 390, height: 844, label: "390x844" },
];

const THEMES = ["light", "dark"];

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

const OUTPUT_ROOT = path.resolve(
  process.env.CIQ_SCREENSHOT_ROOT || "test-artifacts/latest-run",
  "step2e-screenshots",
);
const overflowResults = [];

test.describe("Step 2E shell, navigation, theme, and 80-capture matrix", () => {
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

  test("serves CricketIQ AI title, original SVG favicon, and non-overlapping 1280px nav", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    const apiSpy = await installMockApi(page);

    const faviconRes = await page.request.get("http://127.0.0.1:4173/cricketiq-favicon.svg");
    expect(faviconRes.status()).toBe(200);
    expect(await faviconRes.text()).toContain("CricketIQ AI");

    await page.goto("/");
    await expect(page).toHaveTitle("CricketIQ AI");
    await expect(page.locator('link[rel="icon"]')).toHaveAttribute(
      "href",
      "/cricketiq-favicon.svg",
    );

    const headerCheck = await page.evaluate(() => {
      const header = document.querySelector("header");
      const items = [...header.querySelectorAll("nav a, nav button, header a, header button")].filter(
        (el) => el.getBoundingClientRect().width > 0,
      );
      const headerRight = header.getBoundingClientRect().right;
      const clipped = items.filter((el) => el.getBoundingClientRect().right > headerRight + 1);
      return {
        scrollWidth: document.documentElement.scrollWidth,
        innerWidth: window.innerWidth,
        headerOverflow: header.scrollWidth - header.clientWidth,
        clippedCount: clipped.length,
      };
    });
    expect(headerCheck.headerOverflow).toBeLessThanOrEqual(1);
    expect(headerCheck.clippedCount).toBe(0);
    expect(headerCheck.scrollWidth).toBeLessThanOrEqual(headerCheck.innerWidth);

    // Immediately below breakpoint (1279px) switches to compact header + menu trigger
    await page.setViewportSize({ width: 1279, height: 800 });
    await expect(page.getByRole("navigation", { name: "Primary navigation" })).toBeHidden();
    await expect(page.getByRole("button", { name: "Open navigation menu" })).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
    ).toBe(true);
    await page.setViewportSize({ width: 1280, height: 800 });

    // Footer omits hardcoded dataset counts
    const footer = page.getByRole("contentinfo");
    await expect(footer).toContainText("IPL Historical Analytics");
    await expect(footer).not.toContainText("1,243");
    await expect(footer).not.toContainText("295,732");

    // Theme selector UI switches, supports arrow keys, & persists across reload
    const radiogroup = page.getByRole("radiogroup", { name: "Theme preference" }).first();
    const darkRadio = radiogroup.getByRole("radio", { name: "Dark theme" });
    await darkRadio.click();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains("dark")))
      .toBe(true);
    await darkRadio.focus();
    await page.keyboard.press("ArrowLeft");
    await expect(radiogroup.getByRole("radio", { name: "Light theme" })).toBeFocused();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains("light")))
      .toBe(true);
    await page.keyboard.press("ArrowRight");
    await expect(darkRadio).toBeFocused();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains("dark")))
      .toBe(true);
    await page.reload();
    expect(await page.evaluate(() => document.documentElement.classList.contains("dark"))).toBe(
      true,
    );

    apiSpy.assertClean();
  });

  test("resolves semantic chart CSS custom properties inside rendered SVG elements in both themes", async ({
    page,
  }) => {
    const apiSpy = await installMockApi(page);
    await page.goto("/");

    const readChartSvgTokens = () =>
      page.evaluate(() => {
        const probe = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
        const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
        const text = document.createElementNS("http://www.w3.org/2000/svg", "text");
        const box = document.createElement("div");
        box.style.backgroundColor = "var(--ciq-chart-tooltip-bg)";
        box.style.borderColor = "var(--ciq-chart-tooltip-border)";
        box.style.borderStyle = "solid";
        box.style.borderWidth = "1px";
        rect.setAttribute("fill", "var(--ciq-chart-1)");
        line.setAttribute("stroke", "var(--ciq-chart-grid)");
        text.setAttribute("fill", "var(--ciq-chart-axis)");
        probe.append(rect, line, text);
        document.body.append(probe, box);
        const result = {
          series1: getComputedStyle(rect).fill,
          grid: getComputedStyle(line).stroke,
          axis: getComputedStyle(text).fill,
          tooltipBg: getComputedStyle(box).backgroundColor,
          tooltipBorder: getComputedStyle(box).borderTopColor,
        };
        probe.remove();
        box.remove();
        return result;
      });

    await page.getByRole("radio", { name: "Light theme" }).first().click();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains("light")))
      .toBe(true);
    const light = await readChartSvgTokens();

    await page.getByRole("radio", { name: "Dark theme" }).first().click();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains("dark")))
      .toBe(true);
    const dark = await readChartSvgTokens();

    expect(light.series1).toBe("rgb(0, 75, 211)");
    expect(dark.series1).toBe("rgb(96, 165, 250)");
    expect(light.axis).toBe("rgb(67, 70, 86)");
    expect(dark.axis).toBe("rgb(195, 197, 216)");
    expect(light.grid).not.toBe(dark.grid);
    expect(light.tooltipBg).toBe("rgb(255, 255, 255)");
    expect(dark.tooltipBg).toBe("rgb(17, 28, 45)");
    expect(light.tooltipBorder).not.toBe(dark.tooltipBorder);

    apiSpy.assertClean();
  });

  test("below 1280px uses compact header and accessible drawer with Escape, focus, and resize scroll restoration", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    const apiSpy = await installMockApi(page);

    await page.goto("/");
    const menuBtn = page.getByRole("button", { name: "Open navigation menu" });
    await expect(menuBtn).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Primary navigation" })).toBeHidden();

    await menuBtn.click();
    const dialog = page.getByRole("dialog", { name: "Navigation menu" });
    await expect(dialog).toBeVisible();
    expect(await page.evaluate(() => document.body.style.overflow)).toBe("hidden");

    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(menuBtn).toBeFocused();
    expect(await page.evaluate(() => document.body.style.overflow)).toBe("");

    // Resizing past 1280px while drawer is open unmounts it and restores body scroll + clears inert
    await menuBtn.click();
    await expect(dialog).toBeVisible();
    expect(await page.evaluate(() => document.body.style.overflow)).toBe("hidden");
    await page.setViewportSize({ width: 1280, height: 800 });
    await expect(dialog).toHaveCount(0);
    await expect
      .poll(() => page.evaluate(() => document.body.style.overflow))
      .toBe("");
    expect(
      await page.evaluate(() => document.querySelector("#main-content").parentElement.hasAttribute("inert")),
    ).toBe(false);

    await page.setViewportSize({ width: 390, height: 844 });
    await menuBtn.click();
    await dialog.getByRole("link", { name: "Matches" }).click();
    await expect(page).toHaveURL(/\/matches$/);
    await expect(dialog).toBeHidden();

    apiSpy.assertClean();
  });

  for (const theme of THEMES) {
    for (const vp of VIEWPORTS) {
      for (const route of ROUTES) {
        test(`${theme} ${vp.label} — ${route.name}`, async ({ page }) => {
          await page.setViewportSize({ width: vp.width, height: vp.height });
          await page.addInitScript((t) => {
            window.localStorage.setItem("ciq-theme", t);
          }, theme);
          const apiSpy = await installMockApi(page);

          await page.goto(route.path);
          await expectRouteMarker(page, route);
          await page.waitForTimeout(100);

          const measurement = await page.evaluate(() => {
            const innerWidth = window.innerWidth;
            const scrollWidth = document.documentElement.scrollWidth;
            const header = document.querySelector("header");
            const footer = document.querySelector("footer");
            const main = document.querySelector("main");
            const headerRight = header ? Math.round(header.getBoundingClientRect().right) : 0;
            const footerRight = footer ? Math.round(footer.getBoundingClientRect().right) : 0;
            const shellOverflow =
              Math.max(headerRight, footerRight) > innerWidth + 1;

            const offenders = [];
            if (main) {
              for (const el of main.querySelectorAll("*")) {
                const rect = el.getBoundingClientRect();
                if (rect.width === 0 || rect.height === 0) continue;
                if (rect.right > innerWidth + 1) {
                  offenders.push({
                    tag: el.tagName.toLowerCase(),
                    right: Math.round(rect.right),
                    width: Math.round(rect.width),
                    text: (el.textContent || "").trim().replace(/\s+/g, " ").slice(0, 35),
                  });
                }
              }
            }
            offenders.sort((a, b) => b.right - a.right);
            return {
              innerWidth,
              scrollWidth,
              overflow: Math.max(0, scrollWidth - innerWidth),
              headerRight,
              footerRight,
              shellOverflow,
              offenderCount: offenders.length,
              topOffender: offenders[0] || null,
            };
          });

          // Enforce ZERO shell-induced overflow across all 80 captures
          expect(measurement.shellOverflow).toBe(false);

          overflowResults.push({
            theme,
            viewport: vp.label,
            route: route.name,
            ...measurement,
          });

          const dir = path.join(OUTPUT_ROOT, theme, vp.label);
          fs.mkdirSync(dir, { recursive: true });
          await page.screenshot({
            path: path.join(dir, `${route.name}.png`),
            fullPage: true,
          });

          apiSpy.assertClean();
        });
      }
    }
  }
});
