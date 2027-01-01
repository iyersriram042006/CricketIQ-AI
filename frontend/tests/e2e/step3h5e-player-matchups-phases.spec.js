import { expect, test } from "@playwright/test";
import { installMockApi } from "./helpers/mockApi.js";
for (const theme of ["light", "dark"]) for (const width of [390, 768, 1440]) {
  test(`${theme} ${width}px matchups`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 }); await page.addInitScript((v) => localStorage.setItem("ciq-theme", v), theme);
    const api = await installMockApi(page); await page.goto("/players/ba607b88?tab=matchups");
    await expect(page.getByRole("heading", { name: "Player Matchup Analysis" })).toBeVisible();
    await expect(page.getByRole("region", { name: "Detailed opponent matchup statistics" })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
    await page.getByRole("combobox", { name: "Matchup role" }).selectOption("bowling");
    await expect.poll(() => api.requests.some((r) => r.path.endsWith("/bowling/matchups"))).toBe(true);
    expect(api.requests.filter((r) => r.path.endsWith("/batting/matchups"))).toHaveLength(1);
    api.assertClean();
  });
  test(`${theme} ${width}px phases`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 }); await page.addInitScript((v) => localStorage.setItem("ciq-theme", v), theme);
    const api = await installMockApi(page); await page.goto("/players/ba607b88?tab=phases");
    await expect(page.getByRole("heading", { name: "Phase-wise Performance" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Eligible full-20-over innings cohort" })).toBeVisible();
    await expect(page.getByRole("region", { name: "Detailed phase statistics" })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
    await page.getByRole("combobox", { name: "Phase role" }).selectOption("bowling");
    await expect.poll(() => api.requests.some((r) => r.path.endsWith("/bowling/phases"))).toBe(true);
    expect(api.requests.some((r) => r.rawUrl.includes("include_shortened"))).toBe(false);
    api.assertClean();
  });
}
