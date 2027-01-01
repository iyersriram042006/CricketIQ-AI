import { useLayoutEffect, useRef } from "react";
import { PLAYER_TABS } from "./analyticsTabOptions";

export default function PlayerAnalyticsTabs({ tab, onSelect }) {
  const refs = useRef([]);
  const stripRef = useRef(null);
  useLayoutEffect(() => {
    const strip = stripRef.current;
    const selected = refs.current[PLAYER_TABS.findIndex(([value]) => value === tab)];
    if (!strip || !selected) return;
    const stripRect = strip.getBoundingClientRect();
    const tabRect = selected.getBoundingClientRect();
    if (tabRect.left < stripRect.left) strip.scrollLeft += tabRect.left - stripRect.left;
    else if (tabRect.right > stripRect.right) strip.scrollLeft += tabRect.right - stripRect.right;
  }, [tab]);
  const handleKeyDown = (event, index) => {
    let next = index;
    if (event.key === "ArrowRight") next = (index + 1) % PLAYER_TABS.length;
    else if (event.key === "ArrowLeft") next = (index + PLAYER_TABS.length - 1) % PLAYER_TABS.length;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = PLAYER_TABS.length - 1;
    else return;
    event.preventDefault();
    onSelect(PLAYER_TABS[next][0]);
    refs.current[next]?.focus({ preventScroll: true });
  };
  return (
    <div ref={stripRef} className="min-w-0 max-w-full overflow-x-auto border-b border-border-subtle" aria-label="Player analytics navigation">
      <div role="tablist" aria-label="Player analytics" className="flex w-max min-w-full gap-1">
        {PLAYER_TABS.map(([value, label], index) => (
          <button key={value} ref={(element) => { refs.current[index] = element; }}
            type="button" role="tab" id={`player-tab-${value}`} aria-controls="player-tab-panel"
            aria-selected={tab === value} tabIndex={tab === value ? 0 : -1}
            onClick={() => onSelect(value)} onKeyDown={(event) => handleKeyDown(event, index)}
            className={`min-h-11 shrink-0 border-b-2 px-4 py-2 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-[-3px] focus-visible:outline-focus-ring ${tab === value ? "border-primary text-primary" : "border-transparent text-on-surface-variant hover:text-primary"}`}
          >{label}</button>
        ))}
      </div>
    </div>
  );
}
