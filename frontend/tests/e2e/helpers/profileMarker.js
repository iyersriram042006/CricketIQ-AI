import { expect } from "@playwright/test";

export async function expectRouteMarker(page, route) {
  if (route.path === "/players/ba607b88") {
    await expect(page.getByRole("heading", { name: "Career Batting Summary" })).toBeVisible();
    await page.getByRole("button", { name: "Show opponent and venue statistics" }).click();
    await expect(page.getByText("M Chinnaswamy Stadium").first()).toBeVisible();
    return;
  }
  await expect(page.getByText(route.marker).first()).toBeVisible();
}
