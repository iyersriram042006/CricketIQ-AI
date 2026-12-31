import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import NavDrawer from "./shell/NavDrawer";
import TopNav from "./shell/TopNav";

function Layout({ children }) {
  const { pathname } = useLocation();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const menuButtonRef = useRef(null);
  const isMigratedPage =
    pathname === "/" ||
    pathname === "/players" ||
    pathname === "/players/" ||
    /^\/players\/[^/]+\/?$/.test(pathname) ||
    pathname === "/teams" ||
    pathname === "/teams/" ||
    /^\/teams\/[^/]+\/?$/.test(pathname) ||
    pathname === "/matches" ||
    pathname === "/matches/" ||
    /^\/matches\/[^/]+\/?$/.test(pathname);

  const handleOpenDrawer = useCallback(() => setDrawerOpen(true), []);
  const handleCloseDrawer = useCallback(() => setDrawerOpen(false), []);

  useEffect(() => {
    if (!drawerOpen || typeof window.matchMedia !== "function") {
      return undefined;
    }

    const mediaQuery = window.matchMedia("(min-width: 1280px)");
    if (mediaQuery.matches) {
      setDrawerOpen(false);
      return undefined;
    }

    const handleChange = (event) => {
      if (event.matches) {
        setDrawerOpen(false);
      }
    };

    mediaQuery.addEventListener("change", handleChange);
    return () => {
      mediaQuery.removeEventListener("change", handleChange);
    };
  }, [drawerOpen]);

  return (
    <div className="flex min-h-dvh flex-col bg-canvas text-on-surface transition-colors duration-[var(--ciq-duration-state)]">
      <div
        inert={drawerOpen || undefined}
        aria-hidden={drawerOpen || undefined}
        className="flex min-h-dvh flex-col"
      >
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-full focus:bg-primary focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-on-primary"
        >
          Skip to main content
        </a>

        <TopNav
          drawerOpen={drawerOpen}
          onOpenDrawer={handleOpenDrawer}
          menuButtonRef={menuButtonRef}
        />

        <main
          id="main-content"
          className="w-full min-w-0 flex-1 px-3 py-3 sm:px-6 sm:py-5 lg:px-8"
        >
          {isMigratedPage ? (
            <div className="mx-auto w-full min-w-0 max-w-[1360px]">
              {children}
            </div>
          ) : (
            /* Temporary dark surface wrapper keeps unmigrated pages readable in Light mode until Step 2H+ */
            <div className="mx-auto w-full min-w-0 max-w-[1360px] rounded-2xl border border-border-subtle bg-slate-950 p-4 text-white sm:p-6 lg:p-8">
              {children}
            </div>
          )}
        </main>

        <footer className="w-full px-3 py-5 sm:px-6 lg:px-8">
          <div className="mx-auto flex w-full max-w-[1360px] flex-col items-start justify-between gap-2 border-t border-border-subtle pt-4 text-xs text-muted sm:flex-row sm:items-center">
            <span className="font-display font-bold text-on-surface">
              CricketIQ AI
            </span>
            <span>IPL Historical Analytics</span>
          </div>
        </footer>
      </div>

      <NavDrawer
        open={drawerOpen}
        onClose={handleCloseDrawer}
        returnFocusRef={menuButtonRef}
      />
    </div>
  );
}

export default Layout;
