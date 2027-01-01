import fs from "node:fs";
import path from "node:path";
import { test } from "@playwright/test";
import { installMockApi } from "./helpers/mockApi.js";
import { expectRouteMarker } from "./helpers/profileMarker.js";

const VIEWPORTS = [
  { width: 1440, height: 900, label: "1440x900" },
  { width: 1024, height: 768, label: "1024x768" },
  { width: 768, height: 1024, label: "768x1024" },
  { width: 390, height: 844, label: "390x844" },
];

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

const OUTPUT_ROOT = path.resolve("test-results/baseline-screenshots");
const overflowResults = [];

test.describe("Baseline 4-viewport screenshots and overflow measurements", () => {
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

  for (const vp of VIEWPORTS) {
    for (const route of ROUTES) {
      test(`${vp.label} — ${route.name}`, async ({ page }) => {
        await page.setViewportSize({ width: vp.width, height: vp.height });
        const apiSpy = await installMockApi(page);

        await page.goto(route.path);
        await expectRouteMarker(page, route);
        await page.waitForTimeout(150);

        const measurement = await page.evaluate(() => {
          const innerWidth = window.innerWidth;
          const scrollWidth = document.documentElement.scrollWidth;
          const offenders = [];
          for (const el of document.querySelectorAll("body *")) {
            const rect = el.getBoundingClientRect();
            if (rect.width === 0 || rect.height === 0) continue;
            if (rect.right > innerWidth + 1) {
              const cls = typeof el.className === "string" ? el.className.slice(0, 60) : "";
              offenders.push({
                tag: el.tagName.toLowerCase(),
                right: Math.round(rect.right),
                width: Math.round(rect.width),
                className: cls,
                text: (el.textContent || "").trim().replace(/\s+/g, " ").slice(0, 40),
              });
            }
          }
          // Deduplicate nested repeats and keep widest offenders
          offenders.sort((a, b) => b.right - a.right);
          return {
            innerWidth,
            scrollWidth,
            overflow: Math.max(0, scrollWidth - innerWidth),
            offenderCount: offenders.length,
            topOffenders: offenders.slice(0, 5),
          };
        });

        overflowResults.push({
          viewport: vp.label,
          route: route.name,
          path: route.path,
          ...measurement,
        });

        const dir = path.join(OUTPUT_ROOT, vp.label);
        fs.mkdirSync(dir, { recursive: true });
        await page.screenshot({
          path: path.join(dir, `${route.name}.png`),
          fullPage: true,
        });

        apiSpy.assertClean();
      });
    }
  }
});
