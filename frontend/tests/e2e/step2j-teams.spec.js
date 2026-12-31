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
const ARTIFACT_ROOT = process.env.CIQ_SCREENSHOT_ROOT || "test-artifacts/latest-run";
const TEAMS_OUT = path.resolve(ARTIFACT_ROOT, "step2j-teams");
const PROFILE_OUT = path.resolve(ARTIFACT_ROOT, "step2j-team-profile");
const teamsOverflow = [];
const profileOverflow = [];

test.describe("Step 2J Teams directory and Team Profile — themes, wrapper removal, and 24-capture matrix", () => {
  test.beforeAll(() => {
    fs.mkdirSync(TEAMS_OUT, { recursive: true });
    fs.mkdirSync(PROFILE_OUT, { recursive: true });
  });

  test.afterAll(() => {
    fs.writeFileSync(
      path.join(TEAMS_OUT, "overflow-report.json"),
      JSON.stringify(teamsOverflow, null, 2),
      "utf8",
    );
    fs.writeFileSync(
      path.join(PROFILE_OUT, "overflow-report.json"),
      JSON.stringify(profileOverflow, null, 2),
      "utf8",
    );
  });

  test("removes dark wrapper on /teams and /teams/:teamName, preserves data across theme switch, and confirms /compare is migrated", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    const apiSpy = await installMockApi(page);

    await page.goto("/teams");
    await expect(page.getByRole("heading", { level: 1, name: "Teams" })).toBeVisible();
    await expect(page.getByText("Total Teams: 5")).toBeVisible();

    expect(
      await page.evaluate(() =>
        Boolean(document.querySelector("#main-content")?.firstElementChild?.className?.includes("bg-slate-950")),
      ),
    ).toBe(false);

    const teamsReqCount = apiSpy.requests.length;
    await page.getByRole("radio", { name: "Dark theme" }).first().click();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains("dark")))
      .toBe(true);
    expect(apiSpy.requests.length).toBe(teamsReqCount);

    await page.getByRole("link", { name: /Royal Challengers Bengaluru/ }).click();
    await expect(page).toHaveURL(/\/teams\/Royal%20Challengers%20Bengaluru$/);
    await expect(
      page.getByRole("heading", { level: 2, name: "Royal Challengers Bengaluru" }),
    ).toBeVisible();
    await expect(page.getByText("51.24%")).toBeVisible();

    expect(
      await page.evaluate(() =>
        Boolean(document.querySelector("#main-content")?.firstElementChild?.className?.includes("bg-slate-950")),
      ),
    ).toBe(false);

    const profileReqCount = apiSpy.requests.length;
    await page.getByRole("radio", { name: "Light theme" }).first().click();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains("light")))
      .toBe(true);
    expect(apiSpy.requests.length).toBe(profileReqCount);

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
      test(`${theme} ${vp.label} — teams`, async ({ page }) => {
        await page.setViewportSize({ width: vp.width, height: vp.height });
        await page.addInitScript((t) => {
          window.localStorage.setItem("ciq-theme", t);
        }, theme);
        const apiSpy = await installMockApi(page);

        await page.goto("/teams");
        await expect(page.getByRole("heading", { level: 1, name: "Teams" })).toBeVisible();
        await expect(page.getByText("Royal Challengers Bengaluru")).toBeVisible();
        await page.waitForTimeout(150);

        const measurement = await page.evaluate(() => {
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
        });

        expect(measurement.overflow).toBe(0);
        expect(measurement.shellOverflow).toBe(false);
        teamsOverflow.push({ theme, viewport: vp.label, ...measurement });

        await page.screenshot({
          path: path.join(TEAMS_OUT, `${theme}-${vp.label}.png`),
          fullPage: true,
        });
        apiSpy.assertClean();
      });

      test(`${theme} ${vp.label} — team-profile`, async ({ page }) => {
        await page.setViewportSize({ width: vp.width, height: vp.height });
        await page.addInitScript((t) => {
          window.localStorage.setItem("ciq-theme", t);
        }, theme);
        const apiSpy = await installMockApi(page);

        await page.goto(`/teams/${encodeURIComponent("Royal Challengers Bengaluru")}`);
        await expect(
          page.getByRole("heading", { level: 2, name: "Royal Challengers Bengaluru" }),
        ).toBeVisible();
        await expect(page.getByText("51.24%")).toBeVisible();
        await expect(page.getByRole("link", { name: "V Kohli" })).toBeVisible();
        await page.waitForTimeout(150);

        const measurement = await page.evaluate(() => {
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
        });

        expect(measurement.overflow).toBe(0);
        expect(measurement.shellOverflow).toBe(false);
        profileOverflow.push({ theme, viewport: vp.label, ...measurement });

        await page.screenshot({
          path: path.join(PROFILE_OUT, `${theme}-${vp.label}.png`),
          fullPage: true,
        });
        apiSpy.assertClean();
      });
    }
  }
});
