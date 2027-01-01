import { LoadingSkeleton } from "./ui";
import PlayerProfileLoading from "./player-profile/PlayerProfileLoading";
import { PLAYER_TABS } from "./player-profile/analyticsTabOptions";

function RouteFallback({ pathname = "", search = "" }) {
  if (/^\/players\/[^/]+$/.test(pathname)) {
    const requested = new URLSearchParams(search).get("tab");
    const tab = PLAYER_TABS.some(([value]) => value === requested) ? requested : "overview";
    return <PlayerProfileLoading tab={tab} />;
  }
  return (
    <div className="flex min-w-0 flex-col gap-6" data-testid="route-fallback">
      <LoadingSkeleton variant="card" label="Loading page..." />
      <LoadingSkeleton variant="table" rows={5} label="Loading page content..." />
    </div>
  );
}

export default RouteFallback;
