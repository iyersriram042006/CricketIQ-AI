import { Menu } from "lucide-react";
import { Link, NavLink } from "react-router-dom";
import CompareMenu from "./CompareMenu";
import ThemeSelector from "./ThemeSelector";
import { PRIMARY_NAV_ITEMS } from "./navConfig";

function TopNav({ drawerOpen, onOpenDrawer, menuButtonRef }) {
  const navLinkClass = ({ isActive }) =>
    `inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-3.5 py-2 text-[13px] font-semibold transition-colors duration-[var(--ciq-duration-state)] ${
      isActive
        ? "bg-primary text-on-primary"
        : "text-on-surface-variant hover:bg-surface-low hover:text-on-surface"
    }`;

  return (
    <header className="w-full px-3 pt-3 pb-2 sm:px-6 sm:pt-5 sm:pb-3 lg:px-8">
      <div className="mx-auto flex w-full max-w-[1360px] items-center justify-between gap-2 rounded-full border border-border-subtle bg-surface px-3 py-2 sm:gap-4 sm:px-5">
        <Link
          to="/"
          className="inline-flex min-w-0 items-center gap-2 rounded-full text-on-surface"
        >
          <span
            aria-hidden="true"
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary font-mono text-xs font-bold text-on-primary"
          >
            IQ
          </span>
          <span className="truncate font-display text-sm font-bold tracking-tight sm:text-base">
            CricketIQ AI{" "}
            <span className="sr-only">Home</span>
          </span>
        </Link>

        <nav
          aria-label="Primary navigation"
          className="hidden min-w-0 items-center gap-1 xl:flex"
        >
          {PRIMARY_NAV_ITEMS.map(({ label, to, end, icon: Icon }) => (
            <NavLink key={to} to={to} end={end} className={navLinkClass}>
              <Icon size={16} aria-hidden="true" />
              <span>{label}</span>
            </NavLink>
          ))}
          <CompareMenu />
        </nav>

        <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
          <div className="hidden sm:block">
            <ThemeSelector />
          </div>
          <div className="hidden min-[380px]:block sm:hidden">
            <ThemeSelector compact />
          </div>

          <button
            ref={menuButtonRef}
            type="button"
            onClick={onOpenDrawer}
            aria-expanded={drawerOpen}
            aria-controls="mobile-nav-drawer"
            aria-label="Open navigation menu"
            className="inline-flex h-11 w-11 items-center justify-center rounded-full border border-border-subtle bg-surface-low text-on-surface transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-container xl:hidden"
          >
            <Menu size={20} aria-hidden="true" />
          </button>
        </div>
      </div>
    </header>
  );
}

export default TopNav;
