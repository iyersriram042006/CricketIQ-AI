import { useSearchParams } from "react-router-dom";
import { PLAYER_TABS } from "./analyticsTabOptions";

export function usePlayerTab() {
  const [params, setParams] = useSearchParams();
  const requested = params.get("tab");
  const tab = PLAYER_TABS.some(([value]) => value === requested) ? requested : "overview";
  const select = (value) => {
    const next = new URLSearchParams(params);
    if (value === "overview") next.delete("tab");
    else next.set("tab", value);
    setParams(next);
  };
  return [tab, select];
}
