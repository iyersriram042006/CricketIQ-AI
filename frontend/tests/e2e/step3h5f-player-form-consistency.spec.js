import { expect, test } from "@playwright/test";
import { installMockApi } from "./helpers/mockApi.js";
for (const theme of ["light", "dark"]) for (const width of [390, 768, 1440]) {
  test(`${theme} ${width}px form and consistency`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.addInitScript((value) => localStorage.setItem("ciq-theme", value), theme);
    const api = await installMockApi(page);
    await page.goto("/players/ba607b88?tab=form");
    await expect(page.getByRole("tab", { name: "Form & Consistency" })).toHaveAttribute("aria-selected", "true");
    await expect(page.getByRole("heading", { name: "Player Form & Consistency" })).toBeVisible();
    await expect(page.getByRole("img", { name: /Chronological batting innings/ })).toBeVisible();
    await expect(page.getByRole("list", { name: "Chart series" })).toContainText("Individual runs");
    await expect(page.getByRole("img", { name: /Scoring quartile summary/ })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
    await page.getByRole("combobox", { name: "Form history" }).selectOption("20");
    await expect.poll(() => api.requests.some((r) => r.path.endsWith("/batting/form") && r.searchParams.limit === "20")).toBe(true);
    await page.getByRole("combobox", { name: "Consistency cohort" }).selectOption("50");
    await expect.poll(() => api.requests.some((r) => r.path.endsWith("/batting/consistency") && r.searchParams.recent_innings === "50")).toBe(true);
    await page.getByRole("combobox", { name: "Form role" }).selectOption("bowling");
    await expect.poll(() => api.requests.some((r) => r.path.endsWith("/bowling/form"))).toBe(true);
    await expect(page.getByRole("img", { name: /Wicket quartile summary/ })).toBeVisible();
    await expect(page.getByRole("list", { name: "Chart series" })).toContainText("Individual wickets");
    api.assertClean();
  });
}
