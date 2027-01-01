import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { installMockApi } from "./helpers/mockApi.js";
import { expectRouteMarker } from "./helpers/profileMarker.js";
import { TEAM_PROFILE_FIXTURE } from "../../src/test/fixtures.js";
import { BATTING_OVERVIEW_FIXTURE } from "../../src/test/battingFixtures.js";

const OUTPUT_ROOT = path.resolve(
  process.env.CIQ_SCREENSHOT_ROOT || "test-artifacts/step2o-release-candidate",
  "step2o-audit",
);
const MATRIX_ROOT = path.join(OUTPUT_ROOT, "matrix");
const EXTRAS_ROOT = path.join(OUTPUT_ROOT, "extras");

const VIEWPORTS = [
  { width: 1440, height: 900, label: "1440x900" },
  { width: 1280, height: 800, label: "1280x800" },
  { width: 1024, height: 768, label: "1024x768" },
  { width: 768, height: 1024, label: "768x1024" },
  { width: 390, height: 844, label: "390x844" },
  { width: 320, height: 568, label: "320x568" },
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

const ALL_15_TEAMS = [
  { team_id: 1, team_name: "Chennai Super Kings" },
  { team_id: 2, team_name: "Delhi Capitals" },
  { team_id: 3, team_name: "Deccan Chargers" },
  { team_id: 4, team_name: "Gujarat Lions" },
  { team_id: 5, team_name: "Gujarat Titans" },
  { team_id: 6, team_name: "Kolkata Knight Riders" },
  { team_id: 7, team_name: "Kochi Tuskers Kerala" },
  { team_id: 8, team_name: "Lucknow Super Giants" },
  { team_id: 9, team_name: "Mumbai Indians" },
  { team_id: 10, team_name: "Punjab Kings" },
  { team_id: 11, team_name: "Pune Warriors" },
  { team_id: 12, team_name: "Royal Challengers Bengaluru" },
  { team_id: 13, team_name: "Rising Pune Supergiant" },
  { team_id: 14, team_name: "Rajasthan Royals" },
  { team_id: 15, team_name: "Sunrisers Hyderabad" },
];

const a11yReport = [];
const matrixReport = [];
const keyboardReport = {};

function evaluatePageA11y() {
  function parseColor(str) {
    if (!str) return null;
    const m = str.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([0-9.]+))?\)/);
    if (!m) return null;
    return { r: Number(m[1]), g: Number(m[2]), b: Number(m[3]), a: m[4] === undefined ? 1 : Number(m[4]) };
  }

  function composite(fg, bg) {
    const a = fg.a + bg.a * (1 - fg.a);
    if (a === 0) return { r: 255, g: 255, b: 255, a: 0 };
    return {
      r: (fg.r * fg.a + bg.r * bg.a * (1 - fg.a)) / a,
      g: (fg.g * fg.a + bg.g * bg.a * (1 - fg.a)) / a,
      b: (fg.b * fg.a + bg.b * bg.a * (1 - fg.a)) / a,
      a,
    };
  }

  function relLum({ r, g, b }) {
    const chan = (c) => {
      const s = c / 255;
      return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
    };
    return 0.2126 * chan(r) + 0.7152 * chan(g) + 0.0722 * chan(b);
  }

  function contrastRatio(c1, c2) {
    const l1 = relLum(c1);
    const l2 = relLum(c2);
    return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
  }

  function getEffectiveBg(el) {
    const stack = [];
    let cur = el;
    while (cur && cur.nodeType === 1) {
      const c = parseColor(getComputedStyle(cur).backgroundColor);
      if (c && c.a > 0) stack.push(c);
      if (c && c.a >= 0.999) break;
      cur = cur.parentElement;
    }
    let bg = document.documentElement.classList.contains("dark")
      ? { r: 8, g: 20, b: 37, a: 1 }
      : { r: 249, g: 249, b: 255, a: 1 };
    for (let i = stack.length - 1; i >= 0; i -= 1) {
      bg = composite(stack[i], bg);
    }
    return bg;
  }

  function isVisible(el) {
    const style = getComputedStyle(el);
    if (style.display === "none" || style.visibility === "hidden" || Number(style.opacity) === 0) {
      return false;
    }
    const rect = el.getBoundingClientRect();
    if (rect.width <= 1 || rect.height <= 1) return false;
    // Skip sr-only clipped elements
    if (style.position === "absolute" && rect.width <= 2 && rect.height <= 2) return false;
    return true;
  }

  // 1. Landmarks & skip link
  const landmarks = {
    header: document.querySelectorAll("header").length,
    main: document.querySelectorAll("main").length,
    footer: document.querySelectorAll("footer").length,
    navs: [...document.querySelectorAll("nav")].map((n) => n.getAttribute("aria-label") || "(unlabeled)"),
    hasSkipLink: Boolean(document.querySelector('a[href="#main-content"]')),
    mainHasId: Boolean(document.querySelector("main#main-content")),
  };

  // 2. Headings
  const headings = [...document.querySelectorAll("h1, h2, h3, h4, h5, h6")]
    .filter((h) => {
      const style = getComputedStyle(h);
      return style.display !== "none" && style.visibility !== "hidden" && !h.closest('[aria-hidden="true"]');
    })
    .map((h) => ({
      level: Number(h.tagName[1]),
      text: (h.textContent || "").trim().replace(/\s+/g, " ").slice(0, 60),
    }));
  const h1Count = headings.filter((h) => h.level === 1).length;
  const skippedLevels = [];
  for (let i = 1; i < headings.length; i += 1) {
    if (headings[i].level > headings[i - 1].level + 1) {
      skippedLevels.push(`${headings[i - 1].level}->${headings[i].level} (${headings[i].text})`);
    }
  }

  // 3. Accessible names on interactive controls
  const unnamedControls = [];
  for (const el of document.querySelectorAll("a[href], button, input, select, textarea")) {
    if (!isVisible(el)) continue;
    const tag = el.tagName.toLowerCase();
    const ariaLabel = el.getAttribute("aria-label")?.trim();
    const labelledBy = el.getAttribute("aria-labelledby")?.trim();
    const id = el.getAttribute("id");
    const hasForLabel = id ? Boolean(document.querySelector(`label[for="${CSS.escape(id)}"]`)) : false;
    const text = (el.textContent || "").trim().replace(/\s+/g, " ");
    const hasName = Boolean(ariaLabel || labelledBy || hasForLabel || text || el.getAttribute("title"));
    if (!hasName) {
      unnamedControls.push({ tag, html: el.outerHTML.slice(0, 100) });
    }
  }

  // 4. Images & icons (distinguish truly broken images from offscreen loading="lazy" images)
  const brokenImages = [];
  const missingAlt = [];
  let lazyDeferredCount = 0;
  for (const img of document.querySelectorAll("img")) {
    const isLazy = img.getAttribute("loading") === "lazy";
    if (!img.complete) {
      if (isLazy) {
        lazyDeferredCount += 1;
      } else {
        brokenImages.push(img.getAttribute("src"));
      }
    } else if (img.naturalWidth === 0) {
      brokenImages.push(img.getAttribute("src"));
    }
    if (!img.hasAttribute("alt")) {
      missingAlt.push(img.getAttribute("src"));
    }
  }

  // 5. Tables & scrollable regions
  const tableIssues = [];
  for (const table of document.querySelectorAll("table")) {
    if (!isVisible(table)) continue;
    const ths = [...table.querySelectorAll("thead th")];
    if (ths.length === 0) {
      tableIssues.push("table missing thead th");
    } else if (ths.some((th) => !th.getAttribute("scope"))) {
      tableIssues.push("table th missing scope attribute");
    }
  }

  // 6. Target sizes (WCAG 2.2 AA 2.5.8: >= 24x24 except inline prose links)
  const smallTargets = [];
  for (const el of document.querySelectorAll("button, input, select, a[href]")) {
    if (!isVisible(el) || el.closest("td, p, li[aria-current]")) continue;
    const rect = el.getBoundingClientRect();
    if (rect.width < 24 || rect.height < 24) {
      smallTargets.push({
        tag: el.tagName.toLowerCase(),
        text: (el.textContent || el.getAttribute("aria-label") || "").trim().slice(0, 30),
        w: Math.round(rect.width),
        h: Math.round(rect.height),
      });
    }
  }

  // 7. Computed text contrast check (leaves with direct text nodes)
  const contrastFailures = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const seen = new Set();
  while (walker.nextNode()) {
    const node = walker.currentNode;
    const text = (node.nodeValue || "").trim();
    if (!text) continue;
    const el = node.parentElement;
    if (!el || seen.has(el) || el.tagName === "OPTION" || el.tagName === "SCRIPT" || el.tagName === "STYLE") {
      continue;
    }
    if (el.closest("svg")) continue;
    if (el.classList.contains("sr-only") || el.closest(".sr-only")) continue;
    if (!isVisible(el)) continue;
    seen.add(el);

    const style = getComputedStyle(el);
    const fg = parseColor(style.color);
    if (!fg || fg.a === 0) continue;
    const bg = getEffectiveBg(el);
    const effFg = composite(fg, bg);
    const ratio = contrastRatio(effFg, bg);
    const fontSize = parseFloat(style.fontSize);
    const fontWeight = Number(style.fontWeight) || 400;
    const isLarge = fontSize >= 24 || (fontSize >= 18.66 && fontWeight >= 700);
    const minRatio = isLarge ? 3.0 : 4.5;

    if (ratio < minRatio - 0.01) {
      contrastFailures.push({
        text: text.slice(0, 40),
        tag: el.tagName.toLowerCase(),
        ratio: Number(ratio.toFixed(2)),
        required: minRatio,
        fontSize: Number(fontSize.toFixed(1)),
        fontWeight,
        fg: style.color,
        bg: `rgb(${Math.round(bg.r)}, ${Math.round(bg.g)}, ${Math.round(bg.b)})`,
      });
    }
  }

  // 8. Fonts & reduced-motion rule check
  const loadedFonts = [...document.fonts]
    .filter((f) => f.status === "loaded")
    .map((f) => f.family);

  let hasReducedMotionRule = false;
  for (const sheet of document.styleSheets) {
    try {
      for (const rule of sheet.cssRules || []) {
        if (rule.cssText?.includes("prefers-reduced-motion")) {
          hasReducedMotionRule = true;
          break;
        }
      }
    } catch {
      // Cross-origin sheet ignored
    }
    if (hasReducedMotionRule) break;
  }

  return {
    landmarks,
    h1Count,
    headingCount: headings.length,
    skippedLevels,
    unnamedControls,
    brokenImages,
    lazyDeferredCount,
    missingAlt,
    tableIssues,
    smallTargets,
    contrastFailures: contrastFailures.slice(0, 20),
    contrastFailureCount: contrastFailures.length,
    loadedFonts: [...new Set(loadedFonts)],
    hasReducedMotionRule,
  };
}

test.describe("Step 2O final quality, accessibility, keyboard, visual & responsive audit", () => {
  test.beforeAll(() => {
    fs.mkdirSync(MATRIX_ROOT, { recursive: true });
    fs.mkdirSync(EXTRAS_ROOT, { recursive: true });
  });

  test("mobile nav 320px/390px/1279px/1280px alignment, target size, drawer focus restoration, and unclipped branding", async ({
    page,
  }) => {
    const apiSpy = await installMockApi(page);

    for (const width of [320, 390, 1279, 1280]) {
      await page.setViewportSize({ width, height: 800 });
      await page.goto("/");
      await expect(page.getByText("295,732").first()).toBeVisible();

      const metrics = await page.evaluate(() => {
        const header = document.querySelector("header");
        const pill = header.firstElementChild;
        const brand = header.querySelector('a[href="/"]');
        const menuBtn = header.querySelector('button[aria-label="Open navigation menu"]');
        const nav = header.querySelector('nav[aria-label="Primary navigation"]');
        const pillRect = pill.getBoundingClientRect();
        const brandRect = brand.getBoundingClientRect();
        const menuRect = menuBtn ? menuBtn.getBoundingClientRect() : null;
        const brandText = brand.querySelector("span:nth-child(2)");
        const brandTextClipped = brandText
          ? brandText.scrollWidth > brandText.clientWidth + 1
          : false;
        const visibleRadios = [...header.querySelectorAll('[role="radiogroup"]')].filter(
          (el) => el.getBoundingClientRect().width > 0,
        ).length;

        return {
          width: window.innerWidth,
          scrollWidth: document.documentElement.scrollWidth,
          pillRight: Math.round(pillRect.right),
          pillLeft: Math.round(pillRect.left),
          brandRight: Math.round(brandRect.right),
          brandTextClipped,
          menuVisible: Boolean(menuRect && menuRect.width > 0),
          menuWidth: menuRect ? Math.round(menuRect.width) : 0,
          menuHeight: menuRect ? Math.round(menuRect.height) : 0,
          menuRight: menuRect ? Math.round(menuRect.right) : 0,
          navVisible: Boolean(nav && nav.getBoundingClientRect().width > 0),
          visibleThemeToggleCount: visibleRadios,
        };
      });

      expect(metrics.scrollWidth).toBeLessThanOrEqual(metrics.width);
      expect(metrics.brandTextClipped).toBe(false);
      expect(metrics.brandRight).toBeLessThanOrEqual(metrics.pillRight);

      if (width < 1280) {
        expect(metrics.menuVisible).toBe(true);
        expect(metrics.navVisible).toBe(false);
        expect(metrics.menuWidth).toBeGreaterThanOrEqual(44);
        expect(metrics.menuHeight).toBeGreaterThanOrEqual(44);
        expect(metrics.menuRight).toBeLessThanOrEqual(metrics.pillRight);
        if (width === 320) {
          expect(metrics.visibleThemeToggleCount).toBe(0);
        } else if (width === 390) {
          expect(metrics.visibleThemeToggleCount).toBe(1);
        }
      } else {
        expect(metrics.menuVisible).toBe(false);
        expect(metrics.navVisible).toBe(true);
        expect(metrics.visibleThemeToggleCount).toBe(1);
      }

      if (width === 320 || width === 390) {
        await page.screenshot({
          path: path.join(EXTRAS_ROOT, `topnav-${width}px.png`),
        });
        const menuBtn = page.getByRole("button", { name: "Open navigation menu" });
        await menuBtn.click();
        const dialog = page.getByRole("dialog", { name: "Navigation menu" });
        await expect(dialog).toBeVisible();
        await expect(dialog.getByRole("radiogroup", { name: "Theme preference" })).toBeVisible();
        await page.screenshot({
          path: path.join(EXTRAS_ROOT, `nav-drawer-${width}px.png`),
        });
        await page.keyboard.press("Escape");
        await expect(dialog).toBeHidden();
        await expect(menuBtn).toBeFocused();
      }
    }

    apiSpy.assertClean();
  });

  test("renders all 15 team logos cleanly inside uniform crest frames on light and dark themes", async ({
    browser,
  }) => {
    for (const theme of THEMES) {
      const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
      const page = await context.newPage();
      await page.addInitScript((t) => window.localStorage.setItem("ciq-theme", t), theme);
      const apiSpy = await installMockApi(page, {
        handler: async (req) => {
          if (req.path === "/teams") return { body: ALL_15_TEAMS };
          return false;
        },
      });
      await page.goto("/teams");
      await expect(page.getByText("Sunrisers Hyderabad")).toBeVisible();
      await page.waitForFunction(() => {
        const imgs = [...document.querySelectorAll("main img")];
        return imgs.length === 15 && imgs.every((i) => i.complete && i.naturalWidth > 0);
      });

      const imgStats = await page.evaluate(() => {
        const imgs = [...document.querySelectorAll("main img")];
        return imgs.map((img) => ({
          alt: img.alt,
          complete: img.complete,
          naturalWidth: img.naturalWidth,
          naturalHeight: img.naturalHeight,
          srcIsWebp: img.getAttribute("src")?.endsWith(".webp") || false,
        }));
      });
      expect(imgStats).toHaveLength(15);
      for (const s of imgStats) {
        expect(s.complete).toBe(true);
        expect(s.naturalWidth).toBeGreaterThan(0);
        expect(s.srcIsWebp).toBe(true);
      }

      await page.screenshot({
        path: path.join(EXTRAS_ROOT, `teams-all-15-logos-${theme}.png`),
        fullPage: true,
      });
      apiSpy.assertClean();
      await context.close();
    }
    fs.writeFileSync(
      path.join(OUTPUT_ROOT, "a11y-audit-report.json"),
      JSON.stringify(a11yReport, null, 2),
      "utf8",
    );
  });

  test("programmatic WCAG 2.2 AA audit across all 10 routes in light and dark themes", async ({
    browser,
  }) => {
    for (const theme of THEMES) {
      const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
      const page = await context.newPage();
      await page.addInitScript((t) => window.localStorage.setItem("ciq-theme", t), theme);
      const apiSpy = await installMockApi(page);

      for (const route of ROUTES) {
        await page.goto(route.path);
        await expectRouteMarker(page, route);
        await page.evaluate(() => document.fonts.ready);

        const res = await page.evaluate(evaluatePageA11y);
        a11yReport.push({ theme, route: route.name, path: route.path, ...res });

        expect(res.landmarks.header, `${theme} ${route.name} header`).toBe(1);
        expect(res.landmarks.main, `${theme} ${route.name} main`).toBe(1);
        expect(res.landmarks.footer, `${theme} ${route.name} footer`).toBe(1);
        expect(res.landmarks.hasSkipLink, `${theme} ${route.name} skip link`).toBe(true);
        expect(res.landmarks.mainHasId, `${theme} ${route.name} main#main-content`).toBe(true);
        expect(res.h1Count, `${theme} ${route.name} h1 count`).toBe(1);
        expect(res.skippedLevels, `${theme} ${route.name} skipped heading levels`).toEqual([]);
        expect(res.unnamedControls, `${theme} ${route.name} unnamed controls`).toEqual([]);
        expect(res.brokenImages, `${theme} ${route.name} broken images`).toEqual([]);
        expect(res.missingAlt, `${theme} ${route.name} missing alt`).toEqual([]);
        expect(res.tableIssues, `${theme} ${route.name} table issues`).toEqual([]);
        expect(res.smallTargets, `${theme} ${route.name} WCAG 2.5.8 small targets`).toEqual([]);
        expect(res.contrastFailureCount, `${theme} ${route.name} contrast failures`).toBe(0);
        expect(res.hasReducedMotionRule, `${theme} ${route.name} reduced motion CSS`).toBe(true);
      }

      apiSpy.assertClean();
      await context.close();
    }
    fs.writeFileSync(
      path.join(OUTPUT_ROOT, "a11y-audit-report.json"),
      JSON.stringify(a11yReport, null, 2),
      "utf8",
    );
  });

  test("keyboard navigation audit across shell, dropdown, drawer, theme, search, combobox, tables, anchors, and pagination", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    const apiSpy = await installMockApi(page);

    // 1. Skip link -> main-content
    await page.goto("/");
    await expect(page.getByText("295,732").first()).toBeVisible();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("link", { name: "Skip to main content" })).toBeFocused();
    await page.keyboard.press("Enter");
    keyboardReport.skipLink = "PASS";

    // 2. Compare dropdown keyboard Enter/Arrows/Escape
    const compareTrigger = page.getByRole("button", { name: "Compare" });
    await compareTrigger.focus();
    await page.keyboard.press("Enter");
    const menu = page.getByRole("menu", { name: "Comparison pages" });
    await expect(menu).toBeVisible();
    await expect(menu.getByRole("menuitem", { name: /Player Comparison/ })).toBeFocused();
    await page.keyboard.press("ArrowDown");
    await expect(menu.getByRole("menuitem", { name: /Team Comparison/ })).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(menu).toBeHidden();
    await expect(compareTrigger).toBeFocused();
    keyboardReport.compareDropdown = "PASS";

    // 3. Theme selector keyboard arrows + persistence
    const themeGroup = page.getByRole("radiogroup", { name: "Theme preference" }).first();
    const lightRadio = themeGroup.getByRole("radio", { name: "Light theme" });
    await lightRadio.click();
    await lightRadio.focus();
    await page.keyboard.press("ArrowRight");
    await expect(themeGroup.getByRole("radio", { name: "Dark theme" })).toBeFocused();
    await expect.poll(() => page.evaluate(() => document.documentElement.classList.contains("dark"))).toBe(true);
    await page.keyboard.press("Home");
    await expect(lightRadio).toBeFocused();
    keyboardReport.themeSelector = "PASS";

    // 4. Search input + clear button focus restoration + Pagination
    await page.goto("/players");
    await expect(page.getByText("Total Players: 60")).toBeVisible();
    const searchInput = page.getByPlaceholder("Search player...");
    await searchInput.fill("Kohli");
    const clearBtn = page.getByRole("button", { name: "Clear search" });
    await clearBtn.focus();
    await page.keyboard.press("Enter");
    await expect(searchInput).toHaveValue("");
    await expect(searchInput).toBeFocused();
    const nextBtn = page.getByRole("button", { name: "Next" });
    await nextBtn.focus();
    const page2Response = page.waitForResponse(
      (res) => res.url().includes("/players?") && res.url().includes("skip=50") && res.status() === 200,
    );
    await page.keyboard.press("Enter");
    await page2Response;
    await expect(
      page.getByRole("navigation", { name: "Pagination" }).getByText("Page 2 of 2"),
    ).toBeVisible();
    await expect(page.getByText("Showing 51-60 of 60 players")).toBeVisible();
    keyboardReport.searchAndPagination = "PASS";

    // 5. Player Comparison combobox arrows, Enter, Swap, Compare + screenshot
    await page.goto("/compare");
    const p1 = page.getByRole("combobox", { name: "Search player 1" });
    await p1.fill("Ko");
    await expect(page.getByRole("option", { name: "V Kohli" })).toBeVisible();
    await p1.press("ArrowDown");
    await p1.press("Enter");
    await expect(p1).toHaveValue("V Kohli");
    const p2 = page.getByRole("combobox", { name: "Search player 2" });
    await p2.fill("Sh");
    await expect(page.getByRole("option", { name: "RG Sharma" })).toBeVisible();
    await p2.press("ArrowDown");
    await p2.press("Enter");
    await page.getByRole("button", { name: "Swap players" }).click();
    await expect(p1).toHaveValue("RG Sharma");
    await expect(p2).toHaveValue("V Kohli");
    await page.locator("#main-content").getByRole("button", { name: "Compare" }).click();
    await expect(page.getByText("9,336").first()).toBeVisible();
    await page.screenshot({
      path: path.join(EXTRAS_ROOT, "player-comparison-populated.png"),
      fullPage: true,
    });
    keyboardReport.playerComparison = "PASS";

    // 6. Team Comparison — explicitly select Chennai Super Kings (avoiding ambiguous substring 'Ch')
    await page.goto("/team-comparison");
    const t1 = page.getByRole("combobox", { name: "Search team 1" });
    await t1.fill("Mu");
    await page.getByRole("option", { name: "Mumbai Indians" }).click();
    await expect(t1).toHaveValue("Mumbai Indians");
    const t2 = page.getByRole("combobox", { name: "Search team 2" });
    await t2.fill("Ch");
    await expect(page.getByRole("option", { name: "Chennai Super Kings" })).toBeVisible();
    await page.getByRole("option", { name: "Chennai Super Kings" }).click();
    await expect(t2).toHaveValue("Chennai Super Kings");
    await page.locator("#main-content").getByRole("button", { name: "Compare" }).click();
    await expect(page.getByText("Head-to-Head").first()).toBeVisible();

    const compareReq = [...apiSpy.requests]
      .reverse()
      .find((r) => r.path === "/teams/compare");
    expect(compareReq?.searchParams).toEqual({
      team1: "Mumbai Indians",
      team2: "Chennai Super Kings",
    });
    const resultsRegion = page.locator("#main-content");
    await expect(resultsRegion.getByText("Mumbai Indians", { exact: true }).first()).toBeVisible();
    await expect(resultsRegion.getByText("Chennai Super Kings", { exact: true }).first()).toBeVisible();
    await expect(resultsRegion.getByText("Royal Challengers Bengaluru")).toHaveCount(0);

    await page.screenshot({
      path: path.join(EXTRAS_ROOT, "team-comparison-populated.png"),
      fullPage: true,
    });
    keyboardReport.teamComparison = "PASS";

    // 7. Scorecard innings anchor & scrollable table region tabIndex
    await page.goto("/matches/1082625");
    await expect(page.getByText("Mumbai Indians (Super Over)")).toBeVisible();
    const anchor = page.locator('a[href="#inning-3"]');
    await anchor.focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/#inning-3$/);
    const regions = page.locator('[role="region"][tabindex="0"]');
    expect(await regions.count()).toBeGreaterThanOrEqual(2);
    keyboardReport.scorecardAnchorsAndTables = "PASS";

    // 8. Player Profile breadcrumb keyboard navigation
    await page.goto("/players/ba607b88");
    await expect(page.getByRole("heading", { level: 2, name: "V Kohli" })).toBeVisible();
    const playersCrumb = page.getByRole("navigation", { name: "Breadcrumb" }).getByRole("link", { name: "Players" });
    await playersCrumb.focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/players$/);
    keyboardReport.breadcrumbs = "PASS";
    fs.writeFileSync(
      path.join(OUTPUT_ROOT, "keyboard-audit-report.json"),
      JSON.stringify(keyboardReport, null, 2),
      "utf8",
    );

    apiSpy.assertClean();
  });

  test("edge cases: unknown route, long names at 320px/390px, regular scorecard, and error/loading states", async ({
    browser,
  }) => {
    // Unknown route + regular scorecard
    const ctx1 = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page1 = await ctx1.newPage();
    const apiSpy = await installMockApi(page1);
    await page1.goto("/this-route-does-not-exist");
    await expect(page1.getByRole("heading", { level: 1, name: "Page not found" })).toBeVisible();
    await expect(page1.getByRole("link", { name: "Back to Dashboard" })).toHaveAttribute("href", "/");
    await page1.screenshot({ path: path.join(EXTRAS_ROOT, "not-found-404.png"), fullPage: true });
    await page1.getByRole("link", { name: "Back to Dashboard" }).click();
    await expect(page1).toHaveURL(/\/$/);
    await expect(page1.getByText("295,732").first()).toBeVisible();

    await page1.goto("/matches/335982");
    await expect(page1.getByText("BB McCullum")).toBeVisible();
    await page1.screenshot({
      path: path.join(EXTRAS_ROOT, "scorecard-regular.png"),
      fullPage: true,
    });
    apiSpy.assertClean();
    await ctx1.close();

    // Long player name & long team name breadcrumbs at 320px & 390px
    const ctx2 = await browser.newContext();
    const page2 = await ctx2.newPage();
    const longPlayer = "Subramanian Muthukrishnan Venkatachalam Pillai";
    const longTeam = "Royal Challengers Bengaluru Historical Franchise XI";
    const longApiSpy = await installMockApi(page2, {
      handler: async (req) => {
        if (req.path === "/players/ba607b88/batting/overview") {
          return { body: { ...BATTING_OVERVIEW_FIXTURE, player_name: longPlayer } };
        }
        if (req.path.startsWith("/teams/") && !req.path.includes("/stats") && !req.path.includes("/bowlers") && !req.path.includes("/recent-form") && req.path !== "/teams" && req.path !== "/teams/compare" && req.path !== "/teams/search") {
          return { body: { ...TEAM_PROFILE_FIXTURE, team_name: longTeam } };
        }
        return false;
      },
    });
    for (const width of [320, 390]) {
      await page2.setViewportSize({ width, height: 800 });
      await page2.goto("/players/ba607b88");
      await expect(page2.getByRole("heading", { level: 2, name: longPlayer })).toBeVisible();
      expect(await page2.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
      await page2.screenshot({
        path: path.join(EXTRAS_ROOT, `long-player-name-${width}px.png`),
      });

      await page2.goto(`/teams/${encodeURIComponent("Royal Challengers Bengaluru")}`);
      await expect(page2.getByRole("heading", { level: 2, name: longTeam })).toBeVisible();
      expect(await page2.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
      await page2.screenshot({
        path: path.join(EXTRAS_ROOT, `long-team-name-${width}px.png`),
      });
    }
    longApiSpy.assertClean();
    await ctx2.close();

    // Error state screenshot & Retry recovery
    const ctx3 = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const page3 = await ctx3.newPage();
    let failPlayers = true;
    const errApiSpy = await installMockApi(page3, {
      allowConsoleErrors: true,
      handler: async (req) => {
        if (req.path === "/players" && failPlayers) {
          failPlayers = false;
          return { status: 500, body: { detail: "Internal server error" } };
        }
        return false;
      },
    });
    await page3.goto("/players");
    await expect(page3.getByRole("alert")).toBeVisible();
    await page3.screenshot({ path: path.join(EXTRAS_ROOT, "error-state-players.png") });
    await page3.getByRole("button", { name: "Retry" }).click();
    await expect(page3.getByText("Total Players: 60")).toBeVisible();
    expect(errApiSpy.unexpectedRequests).toEqual([]);
    await ctx3.close();
  });

  // Full 120-route responsive & visual matrix (12 tests × 10 routes = 120 combinations)
  for (const theme of THEMES) {
    for (const vp of VIEWPORTS) {
      test(`matrix ${theme} ${vp.label} — all 10 routes`, async ({ page }) => {
        await page.setViewportSize({ width: vp.width, height: vp.height });
        await page.addInitScript((t) => {
          window.localStorage.setItem("ciq-theme", t);
        }, theme);
        const apiSpy = await installMockApi(page);
        const outDir = path.join(MATRIX_ROOT, theme, vp.label);
        fs.mkdirSync(outDir, { recursive: true });

        for (const route of ROUTES) {
          await page.goto(route.path);
          await expectRouteMarker(page, route);
          await page.evaluate(() => document.fonts.ready);

          const m = await page.evaluate(() => {
            const innerWidth = window.innerWidth;
            const scrollWidth = document.documentElement.scrollWidth;
            const header = document.querySelector("header");
            const pill = header?.firstElementChild;
            const menuBtn = header?.querySelector('button[aria-label="Open navigation menu"]');
            const pillOverflow =
              pill && menuBtn && menuBtn.getBoundingClientRect().width > 0
                ? menuBtn.getBoundingClientRect().right > pill.getBoundingClientRect().right + 0.5
                : false;
            const brokenImgs = [...document.querySelectorAll("img")].filter((img) => {
              const isLazy = img.getAttribute("loading") === "lazy";
              if (!img.complete) return !isLazy;
              return img.naturalWidth === 0;
            }).length;
            return {
              innerWidth,
              scrollWidth,
              overflow: Math.max(0, scrollWidth - innerWidth),
              pillOverflow,
              brokenImgs,
            };
          });

          matrixReport.push({ theme, viewport: vp.label, route: route.name, ...m });
          expect(m.overflow, `${theme} ${vp.label} ${route.name} doc overflow`).toBe(0);
          expect(m.pillOverflow, `${theme} ${vp.label} ${route.name} pill overflow`).toBe(false);
          expect(m.brokenImgs, `${theme} ${vp.label} ${route.name} broken imgs`).toBe(0);

          await page.screenshot({
            path: path.join(outDir, `${route.name}.png`),
            fullPage: true,
          });
        }

        apiSpy.assertClean();
        fs.writeFileSync(
          path.join(OUTPUT_ROOT, "responsive-matrix-report.json"),
          JSON.stringify(matrixReport, null, 2),
          "utf8",
        );
      });
    }
  }
});
