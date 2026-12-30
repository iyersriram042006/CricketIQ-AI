import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";
import { ThemeProvider } from "../../context/ThemeProvider";
import { THEME_STORAGE_KEY } from "../../utils/theme";
import Layout from "../Layout";

function renderShell(route = "/") {
  return render(
    <ThemeProvider>
      <MemoryRouter initialEntries={[route]}>
        <Layout>
          <Routes>
            <Route path="/" element={<h1>Dashboard Page</h1>} />
            <Route path="/players" element={<h1>Players Page</h1>} />
            <Route path="/players/:playerId" element={<h1>Player Profile Page</h1>} />
            <Route path="/teams" element={<h1>Teams Page</h1>} />
            <Route path="/teams/:teamName" element={<h1>Team Profile Page</h1>} />
            <Route path="/matches" element={<h1>Matches Page</h1>} />
            <Route path="/matches/:matchId" element={<h1>Match Scorecard Page</h1>} />
            <Route path="/analytics" element={<h1>Analytics Page</h1>} />
            <Route path="/compare" element={<h1>Player Comparison Page</h1>} />
            <Route path="/team-comparison" element={<h1>Team Comparison Page</h1>} />
          </Routes>
        </Layout>
      </MemoryRouter>
    </ThemeProvider>,
  );
}

describe("Responsive application shell, navigation, and theme controls", () => {
  beforeEach(() => {
    window.localStorage.clear();
    document.body.style.overflow = "";
    document.documentElement.className = "";
  });

  it("renders brand link, primary nav items, skip link, and accurate active states on nested routes", () => {
    const { unmount } = renderShell("/players/ba607b88");
    const primaryNav = screen.getByRole("navigation", { name: "Primary navigation" });

    expect(screen.getByRole("link", { name: "CricketIQ AI Home" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "Skip to main content" })).toHaveAttribute(
      "href",
      "#main-content",
    );
    expect(within(primaryNav).getByRole("link", { name: "Players" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(primaryNav).getByRole("link", { name: "Dashboard" })).not.toHaveAttribute(
      "aria-current",
    );
    unmount();

    const { unmount: u2 } = renderShell("/teams/Royal%20Challengers%20Bengaluru");
    expect(
      within(screen.getByRole("navigation", { name: "Primary navigation" })).getByRole("link", {
        name: "Teams",
      }),
    ).toHaveAttribute("aria-current", "page");
    u2();

    renderShell("/matches/1082625");
    expect(
      within(screen.getByRole("navigation", { name: "Primary navigation" })).getByRole("link", {
        name: "Matches",
      }),
    ).toHaveAttribute("aria-current", "page");
  });

  it("supports Compare dropdown mouse, keyboard navigation, Escape focus return, click-outside, and active styling", async () => {
    const user = userEvent.setup();
    renderShell("/");

    const trigger = screen.getByRole("button", { name: "Compare" });
    expect(trigger).toHaveAttribute("aria-expanded", "false");

    // Keyboard open with ArrowDown
    trigger.focus();
    await user.keyboard("{ArrowDown}");
    expect(trigger).toHaveAttribute("aria-expanded", "true");
    const menu = screen.getByRole("menu", { name: "Comparison pages" });
    const items = within(menu).getAllByRole("menuitem");
    expect(items).toHaveLength(2);

    // Escape closes and restores focus to trigger
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();

    // Re-open and dismiss via outside click
    await user.click(trigger);
    expect(screen.getByRole("menu")).toBeInTheDocument();
    fireEvent.mouseDown(document.body);
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();

    // Navigate to Team Comparison and check menu closes & trigger becomes active
    await user.click(trigger);
    await user.click(screen.getByRole("menuitem", { name: /Team Comparison/ }));
    expect(screen.getByRole("heading", { name: "Team Comparison Page" })).toBeInTheDocument();
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(trigger.className).toContain("bg-primary");
  });

  it("manages accessible navigation drawer: open, inert background, scroll lock, focus trap, Escape, backdrop, navigation close, and unmount cleanup", async () => {
    const user = userEvent.setup();
    const { unmount } = renderShell("/");

    const menuButton = screen.getByRole("button", { name: "Open navigation menu" });
    await user.click(menuButton);

    const dialog = screen.getByRole("dialog", { name: "Navigation menu" });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(document.body.style.overflow).toBe("hidden");
    const shellBg = document.querySelector("#main-content").parentElement;
    expect(shellBg).toHaveAttribute("inert");
    expect(shellBg).toHaveAttribute("aria-hidden", "true");

    // Focus trap cycles from last focusable back to first and vice versa
    const closeBtn = screen.getByRole("button", { name: "Close navigation menu" });
    const themeRadios = within(dialog).getAllByRole("radio");
    const lastFocusable = themeRadios[themeRadios.length - 1];

    lastFocusable.focus();
    fireEvent.keyDown(document, { key: "Tab" });
    expect(closeBtn).toHaveFocus();

    closeBtn.focus();
    fireEvent.keyDown(document, { key: "Tab", shiftKey: true });
    expect(lastFocusable).toHaveFocus();

    // Escape closes and restores focus + body scroll
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(document.body.style.overflow).toBe("");
    expect(shellBg).not.toHaveAttribute("inert");
    expect(shellBg).not.toHaveAttribute("aria-hidden");
    expect(menuButton).toHaveFocus();

    // Backdrop click closes
    await user.click(menuButton);
    await user.click(screen.getByTestId("nav-drawer-backdrop"));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    // Clicking nav item navigates and closes drawer
    await user.click(menuButton);
    const mobileNav = screen.getByRole("navigation", { name: "Mobile navigation" });
    await user.click(within(mobileNav).getByRole("link", { name: "Analytics" }));
    expect(screen.getByRole("heading", { name: "Analytics Page" })).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    // Unmounting while open restores body scroll cleanly
    await user.click(menuButton);
    expect(document.body.style.overflow).toBe("hidden");
    unmount();
    expect(document.body.style.overflow).toBe("");
  });

  it("connects Light/Dark/System theme controls to useTheme and persists selection", async () => {
    const user = userEvent.setup();
    renderShell("/");

    const desktopGroup = screen.getAllByRole("radiogroup", { name: "Theme preference" })[0];
    const systemRadio = within(desktopGroup).getByRole("radio", { name: "System theme" });
    const darkRadio = within(desktopGroup).getByRole("radio", { name: "Dark theme" });
    const lightRadio = within(desktopGroup).getByRole("radio", { name: "Light theme" });

    expect(systemRadio).toHaveAttribute("aria-checked", "true");

    await user.click(darkRadio);
    expect(darkRadio).toHaveAttribute("aria-checked", "true");
    expect(document.documentElement).toHaveClass("dark");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");

    await user.click(lightRadio);
    expect(lightRadio).toHaveAttribute("aria-checked", "true");
    expect(document.documentElement).toHaveClass("light");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("light");

    await user.click(systemRadio);
    expect(systemRadio).toHaveAttribute("aria-checked", "true");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("system");

    // WAI-ARIA roving tabindex and Arrow/Home/End keyboard navigation
    expect(systemRadio).toHaveAttribute("tabindex", "0");
    expect(lightRadio).toHaveAttribute("tabindex", "-1");
    expect(darkRadio).toHaveAttribute("tabindex", "-1");

    systemRadio.focus();
    await user.keyboard("{ArrowRight}");
    expect(lightRadio).toHaveAttribute("aria-checked", "true");
    expect(lightRadio).toHaveFocus();

    await user.keyboard("{ArrowRight}");
    expect(darkRadio).toHaveAttribute("aria-checked", "true");
    expect(darkRadio).toHaveFocus();

    await user.keyboard("{Home}");
    expect(lightRadio).toHaveAttribute("aria-checked", "true");
    expect(lightRadio).toHaveFocus();

    await user.keyboard("{End}");
    expect(systemRadio).toHaveAttribute("aria-checked", "true");
    expect(systemRadio).toHaveFocus();

    // Footer contains no hardcoded dataset statistics
    const footer = screen.getByRole("contentinfo");
    expect(footer).toHaveTextContent("IPL Historical Analytics");
    expect(footer).not.toHaveTextContent("1,243");
    expect(footer).not.toHaveTextContent("295,732");
  });

  it("closes drawer and restores body scroll when viewport crosses 1280px", async () => {
    const originalMatchMedia = window.matchMedia;
    let changeHandler = null;
    window.matchMedia = (query) => ({
      matches: false,
      media: query,
      addEventListener: (_event, cb) => {
        if (query === "(min-width: 1280px)") changeHandler = cb;
      },
      removeEventListener: (_event, cb) => {
        if (changeHandler === cb) changeHandler = null;
      },
    });

    try {
      const user = userEvent.setup();
      renderShell("/");

      await user.click(screen.getByRole("button", { name: "Open navigation menu" }));
      expect(screen.getByRole("dialog", { name: "Navigation menu" })).toBeInTheDocument();
      expect(document.body.style.overflow).toBe("hidden");

      act(() => {
        changeHandler?.({ matches: true });
      });

      expect(await screen.findByRole("button", { name: "Open navigation menu" })).toBeInTheDocument();
      expect(screen.queryByRole("dialog", { name: "Navigation menu" })).not.toBeInTheDocument();
      expect(document.body.style.overflow).toBe("");
    } finally {
      window.matchMedia = originalMatchMedia;
    }
  });
});
