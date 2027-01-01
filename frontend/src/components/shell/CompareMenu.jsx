import { useEffect, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import {
  COMPARE_ICON as CompareIcon,
  COMPARE_NAV_ITEMS,
  isCompareRouteActive,
} from "./navConfig";

function CompareMenu() {
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
  const containerRef = useRef(null);
  const triggerRef = useRef(null);
  const itemRefs = useRef([]);

  const isActive = isCompareRouteActive(pathname);

  useEffect(() => {
    setOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!open) return undefined;

    const handlePointerDown = (event) => {
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        setOpen(false);
      }
    };

    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setOpen(false);
        triggerRef.current?.focus();
      }
    };

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("touchstart", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("touchstart", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  const focusItem = (index) => {
    const items = itemRefs.current.filter(Boolean);
    if (items.length === 0) return;
    const wrapped = (index + items.length) % items.length;
    items[wrapped].focus();
  };

  const handleTriggerKeyDown = (event) => {
    if (event.key === "ArrowDown" || event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      setOpen(true);
      requestAnimationFrame(() => focusItem(0));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setOpen(true);
      requestAnimationFrame(() => focusItem(COMPARE_NAV_ITEMS.length - 1));
    }
  };

  const handleItemKeyDown = (event, index) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      focusItem(index + 1);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      focusItem(index - 1);
    } else if (event.key === "Home") {
      event.preventDefault();
      focusItem(0);
    } else if (event.key === "End") {
      event.preventDefault();
      focusItem(COMPARE_NAV_ITEMS.length - 1);
    }
  };

  return (
    <div ref={containerRef} className="relative">
      <button
        ref={triggerRef}
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? "desktop-compare-menu" : undefined}
        onClick={() => setOpen((prev) => !prev)}
        onKeyDown={handleTriggerKeyDown}
        className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-3.5 py-2 text-[13px] font-semibold transition-colors duration-[var(--ciq-duration-state)] ${
          isActive
            ? "bg-primary text-on-primary"
            : "text-on-surface-variant hover:bg-surface-low hover:text-on-surface"
        }`}
      >
        <CompareIcon size={16} aria-hidden="true" />
        <span>Compare</span>
        <ChevronDown
          size={15}
          aria-hidden="true"
          className={`transition-transform duration-[var(--ciq-duration-state)] ${
            open ? "rotate-180" : ""
          }`}
        />
      </button>

      {open && (
        <div
          id="desktop-compare-menu"
          role="menu"
          aria-label="Comparison pages"
          className="absolute right-0 top-full z-50 mt-2 w-64 rounded-lg border border-border-subtle bg-surface p-1.5 shadow-lg"
        >
          {COMPARE_NAV_ITEMS.map((item, index) => {
            const Icon = item.icon;
            const itemActive =
              pathname === item.to || pathname.startsWith(`${item.to}/`);
            return (
              <Link
                key={item.to}
                ref={(el) => {
                  itemRefs.current[index] = el;
                }}
                to={item.to}
                role="menuitem"
                aria-current={itemActive ? "page" : undefined}
                onClick={() => setOpen(false)}
                onKeyDown={(e) => handleItemKeyDown(e, index)}
                className={`flex items-start gap-3 rounded-md px-3 py-2.5 transition-colors duration-[var(--ciq-duration-state)] ${
                  itemActive
                    ? "bg-surface-container text-primary"
                    : "text-on-surface hover:bg-surface-low"
                }`}
              >
                <Icon
                  size={16}
                  aria-hidden="true"
                  className="mt-0.5 shrink-0"
                />
                <span className="min-w-0">
                  <span className="block text-[13px] font-semibold">
                    {item.label}
                  </span>
                  <span className="block text-xs text-muted">
                    {item.description}
                  </span>
                </span>
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default CompareMenu;
