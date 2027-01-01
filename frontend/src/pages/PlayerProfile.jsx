import { useMemo } from "react";
import { Link, useParams } from "react-router-dom";
import ErrorBanner from "../components/ErrorBanner";
import PlayerAnalyticsTabs from "../components/player-profile/PlayerAnalyticsTabs";
import { usePlayerTab } from "../components/player-profile/usePlayerTab";
import { validBatting, validBowling, validFielding } from "../components/player-profile/overviewValidation";
import PlayerOverview from "../components/player-profile/PlayerOverview";
import PlayerBattingAnalytics from "../components/player-profile/PlayerBattingAnalytics";
import PlayerBowlingAnalytics from "../components/player-profile/PlayerBowlingAnalytics";
import PlayerFieldingAnalytics from "../components/player-profile/PlayerFieldingAnalytics";
import PlayerMatchupsAnalytics from "../components/player-profile/PlayerMatchupsAnalytics";
import PlayerPhasesAnalytics from "../components/player-profile/PlayerPhasesAnalytics";
import PlayerFormConsistencyAnalytics from "../components/player-profile/PlayerFormConsistencyAnalytics";
import PlayerProfileHeader from "../components/player-profile/PlayerProfileHeader";
import PlayerProfileLoading from "../components/player-profile/PlayerProfileLoading";
import { EmptyState } from "../components/ui";
import { usePlayerAnalyticsSection } from "../hooks/usePlayerAnalyticsSection";

function PlayerProfileContent({ playerId }) {
  const encodedId = encodeURIComponent(playerId);
  const base = `/players/${encodedId}`;
  const cache = useMemo(() => new Map(), []);
  const battingValidator = useMemo(() => validBatting(playerId), [playerId]);
  const bowlingValidator = useMemo(() => validBowling(playerId), [playerId]);
  const fieldingValidator = useMemo(() => validFielding(playerId), [playerId]);
  const [batting, retryBatting] = usePlayerAnalyticsSection(`${base}/batting/overview`, "Player", { validate: battingValidator, cache });
  const [bowling, retryBowling] = usePlayerAnalyticsSection(`${base}/bowling/overview`, "Bowling overview", { validate: bowlingValidator, cache });
  const [fielding, retryFielding] = usePlayerAnalyticsSection(`${base}/fielding/overview`, "Fielding overview", { validate: fieldingValidator, cache });
  const [tab, selectTab] = usePlayerTab();

  if (batting.loading) return <PlayerProfileLoading tab={tab} />;
  if (batting.error) return <div className="flex min-w-0 flex-col gap-5"><Link to="/players" className="text-sm font-semibold text-primary">Back to Players</Link><h1 className="font-display text-3xl font-bold text-on-surface">Player Profile</h1>{batting.error === "Player not found." ? <EmptyState title="Player not found or not eligible for analytics." /> : <ErrorBanner message={batting.error} onRetry={retryBatting} />}{batting.error === "Player not found." && <button type="button" onClick={retryBatting} className="self-start rounded-control border border-border-subtle px-4 py-2 text-primary">Retry</button>}</div>;

  return <div className="flex min-w-0 flex-col gap-6 sm:gap-8">
    <PlayerProfileHeader playerId={playerId} batting={batting} bowling={bowling} fielding={fielding} />
    <PlayerAnalyticsTabs tab={tab} onSelect={selectTab} />
    <div role="tabpanel" id="player-tab-panel" aria-labelledby={`player-tab-${tab}`} className="min-w-0 focus-visible:outline-2 focus-visible:outline-focus-ring" tabIndex={0}>
      {tab === "overview" ? <PlayerOverview base={base} batting={batting} bowling={bowling} fielding={fielding} retryBowling={retryBowling} retryFielding={retryFielding} /> : tab === "batting" ? <PlayerBattingAnalytics base={base} overview={batting.data} /> : tab === "bowling" ? bowling.loading ? <PlayerProfileLoading tab="bowling" bodyOnly /> : bowling.error ? <ErrorBanner message={bowling.error} onRetry={retryBowling} /> : <PlayerBowlingAnalytics base={base} overview={bowling.data} /> : tab === "fielding" ? fielding.loading ? <PlayerProfileLoading tab="fielding" bodyOnly /> : fielding.error ? <ErrorBanner message={fielding.error} onRetry={retryFielding} /> : <PlayerFieldingAnalytics base={base} overview={fielding.data} /> : tab === "matchups" ? batting.data?.innings === 0 && bowling.loading ? <PlayerProfileLoading tab={tab} bodyOnly label="Loading bowling activity..." /> : <PlayerMatchupsAnalytics base={base} batting={batting} bowling={bowling} /> : tab === "phases" ? batting.data?.innings === 0 && bowling.loading ? <PlayerProfileLoading tab={tab} bodyOnly label="Loading bowling activity..." /> : <PlayerPhasesAnalytics base={base} batting={batting} bowling={bowling} /> : batting.data?.innings === 0 && bowling.loading ? <PlayerProfileLoading tab={tab} bodyOnly label="Loading bowling activity..." /> : <PlayerFormConsistencyAnalytics base={base} batting={batting} bowling={bowling} />}
    </div>
  </div>;
}

export default function PlayerProfile() {
  const { playerId = "" } = useParams();
  return <PlayerProfileContent key={playerId} playerId={playerId} />;
}
