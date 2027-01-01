import { useEffect, useRef, useState } from "react";

function ResponsiveTable({
  label = null,
  bordered = true,
  className = "",
  children,
}) {
  const scrollRef = useRef(null);
  const [canScroll, setCanScroll] = useState(false);
  useEffect(() => {
    const scroller = scrollRef.current;
    if (!scroller) return;
    const update = () => setCanScroll(scroller.scrollWidth > scroller.clientWidth + 1);
    update();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(update);
    observer.observe(scroller);
    if (scroller.firstElementChild) observer.observe(scroller.firstElementChild);
    return () => observer.disconnect();
  }, [children]);
  const regionProps = label
    ? { role: "region", "aria-label": label, tabIndex: 0 }
    : {};

  return (
    <div className="min-w-0 max-w-full">
      <div
        {...regionProps}
        ref={scrollRef}
        className={`w-full min-w-0 max-w-full overflow-x-auto ${
          bordered ? "rounded-lg border border-border-subtle" : ""
        } ${className}`}
      >
        {children}
      </div>
      {canScroll && <p className="mt-1 text-right text-xs text-on-surface-variant">Scroll table horizontally <span aria-hidden="true">→</span></p>}
    </div>
  );
}

export default ResponsiveTable;
