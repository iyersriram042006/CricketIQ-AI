import { useEffect, useRef } from "react";
import { X } from "lucide-react";
import { NavLink, useLocation } from "react-router-dom";
import ThemeSelector from "./ThemeSelector";
import { COMPARE_NAV_ITEMS, PRIMARY_NAV_ITEMS } from "./navConfig";

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

function NavDrawer({ open, onClose, returnFocusRef }) {
  const { pathname } = useLocation();
  const drawerRef = useRef(null);
  const closeBtnRef = useRef(null);
  const lastPathnameRef = useRef(pathname);

  useEffect(() => {
    if (open && lastPathnameRef.current !== pathname) {
      onClose();
    }
    lastPathnameRef.current = pathname;
  }, [open, pathname, onClose]);

  useEffect(() => {
    if (!open) return undefined;

    const prevOverflow = document.body.style.overflow;
    const prevActive = document.activeElement;
    const returnTarget = returnFocusRef?.current ?? prevActive;
    document.body.style.overflow = "hidden";

    const focusTimer = requestAnimationFrame(() => {
      closeBtnRef.current?.focus();
    });

    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
        return;
      }

      if (event.key === "Tab" && drawerRef.current) {
        const focusable = Array.from(
          drawerRef.current.querySelectorAll(FOCUSABLE_SELECTOR),
        ).filter((el) => {
          if (
            el.tabIndex < 0 ||
            el.hasAttribute("hidden") ||
            el.getAttribute("aria-hidden") === "true"
          ) {
            return false;
          }
          const style = window.getComputedStyle(el);
          return style.display !== "none" && style.visibility !== "hidden";
        });

        if (focusable.length === 0) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];

        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      cancelAnimationFrame(focusTimer);
      document.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = prevOverflow;
      if (returnTarget && typeof returnTarget.focus === "function" && returnTarget.isConnected) {
        const style = window.getComputedStyle(returnTarget);
        const parentHidden =
          returnTarget.parentElement &&
          window.getComputedStyle(returnTarget.parentElement).display === "none";
        if (style.display !== "none" && style.visibility !== "hidden" && !parentHidden) {
          returnTarget.focus();
        }
      }
    };
  }, [open, onClose, returnFocusRef]);

  if (!open) return null;

  const navLinkClass = ({ isActive }) =>
    `flex min-h-11 items-center gap-3 rounded-lg px-3.5 py-2.5 text-sm font-semibold transition-colors duration-[var(--ciq-duration-state)] ${
      isActive
        ? "bg-primary text-on-primary"
        : "text-on-surface-variant hover:bg-surface-low hover:text-on-surface"
    }`;

  return (
    <div className="fixed inset-0 z-50 flex justify-end xl:hidden">
      <div
        data-testid="nav-drawer-backdrop"
        aria-hidden="true"
        onClick={onClose}
        className="fixed inset-0 bg-black/50"
      />

      <div
        ref={drawerRef}
        id="mobile-nav-drawer"
        role="dialog"
        aria-modal="true"
        aria-label="Navigation menu"
        className="relative z-10 flex h-dvh w-[min(320px,88vw)] flex-col border-l border-border-subtle bg-surface text-on-surface shadow-xl"
      >
        <div className="flex items-center justify-between border-b border-border-subtle px-4 py-3">
          <div className="flex items-center gap-2.5">
            <span
              aria-hidden="true"
              className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-primary font-mono text-xs font-bold text-on-primary"
            >
              IQ
            </span>
            <span className="font-display text-base font-bold tracking-tight">
              CricketIQ AI
            </span>
          </div>

          <button
            ref={closeBtnRef}
            type="button"
            onClick={onClose}
            aria-label="Close navigation menu"
            className="inline-flex h-11 w-11 items-center justify-center rounded-full border border-border-subtle text-on-surface hover:bg-surface-low"
          >
            <X size={20} aria-hidden="true" />
          </button>
        </div>

        <nav
          aria-label="Mobile navigation"
          className="flex-1 space-y-6 overflow-y-auto px-3 py-4"
        >
          <div className="space-y-1">
            {PRIMARY_NAV_ITEMS.map(({ label, to, end, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                onClick={onClose}
                className={navLinkClass}
              >
                <Icon size={18} aria-hidden="true" className="shrink-0" />
                <span>{label}</span>
              </NavLink>
            ))}
          </div>

          <div className="border-t border-border-subtle pt-4">
            <p className="mb-2 px-3.5 text-xs font-semibold uppercase tracking-wider text-muted">
              Compare
            </p>
            <div className="space-y-1">
              {COMPARE_NAV_ITEMS.map(({ label, to, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  end
                  onClick={onClose}
                  className={navLinkClass}
                >
                  <Icon size={18} aria-hidden="true" className="shrink-0" />
                  <span>{label}</span>
                </NavLink>
              ))}
            </div>
          </div>
        </nav>

        <div className="border-t border-border-subtle p-4 pb-[max(1rem,env(safe-area-inset-bottom))]">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted">
            Theme
          </p>
          <ThemeSelector showLabels />
        </div>
      </div>
    </div>
  );
}

export default NavDrawer;
