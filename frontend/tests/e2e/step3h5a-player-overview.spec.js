import { expect, test } from "@playwright/test";
import { installMockApi } from "./helpers/mockApi.js";

for (const theme of ["light", "dark", "system"]) {
  for (const width of [390, 768, 1440]) {
    test(`${theme} ${width}px overview`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.addInitScript((value) => localStorage.setItem("ciq-theme", value), theme);
      const api = await installMockApi(page);
      await page.goto("/players/ba607b88");
      await expect(page.getByRole("heading", { name: "V Kohli" })).toBeVisible();
      await expect(page.getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true");
      await expect(page.getByText("113*")).toBeVisible();
      await expect(page.getByRole("img", { name: /Line chart showing cumulative career runs/ })).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
      await page.getByRole("tab", { name: "Form & Consistency" }).click();
      await expect(page.getByRole("heading", { name: "Player Form & Consistency" })).toBeVisible();
      await expect.poll(() => api.requests.filter((request) => /\/batting\/(form|consistency)$/.test(request.path)).length).toBe(2);
      expect(api.requests.some((request) => /\/phases|\/matchups|\/bowling\/(form|consistency)$/.test(request.path))).toBe(false);
      api.assertClean();
    });
  }
}
