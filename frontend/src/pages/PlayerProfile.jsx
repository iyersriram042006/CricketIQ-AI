import { useEffect, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import api from "../services/api";
import ErrorBanner from "../components/ErrorBanner";
import CareerProgressionChart from "../components/player-profile/CareerProgressionChart";
import PlayerCareerStats from "../components/player-profile/PlayerCareerStats";
import PlayerProfileHeader from "../components/player-profile/PlayerProfileHeader";
import PlayerRecentInningsCard from "../components/player-profile/PlayerRecentInningsCard";
import {
  PlayerOpponentsCard,
  PlayerSeasonStatsCard,
  PlayerVenuesCard,
} from "../components/player-profile/PlayerSplitTables";
import { EmptyState, LoadingSkeleton } from "../components/ui";
import {
  getApiErrorMessage,
  isCanceledError,
  isObjectArray,
  isPlainObject,
} from "../utils/errors";
import { buildCareerProgression } from "../utils/playerProgression";

const INITIAL_ARRAY_SECTION = { data: [], loading: true, error: null };

function usePlayerSection(url, resourceLabel, transform = (data) => data) {
  const [section, setSection] = useState(INITIAL_ARRAY_SECTION);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setSection(INITIAL_ARRAY_SECTION);

    api
      .get(url, { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isObjectArray(res.data)) {
          setSection({
            data: [],
            loading: false,
            error: "Unable to load data. Please try again.",
          });
          return;
        }
        setSection({
          data: transform(res.data),
          loading: false,
          error: null,
        });
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setSection({
          data: [],
          loading: false,
          error: getApiErrorMessage(err, resourceLabel),
        });
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [url, resourceLabel, transform, reloadKey]);

  const retry = () => setReloadKey((prev) => prev + 1);
  return [section, retry];
}

const identity = (data) => data;

function PlayerProfile() {
  const { playerId } = useParams();
  const encodedId = encodeURIComponent(String(playerId ?? ""));

  const [career, setCareer] = useState(null);
  const [careerLoading, setCareerLoading] = useState(true);
  const [careerError, setCareerError] = useState(null);
  const [careerReload, setCareerReload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setCareer(null);
    setCareerLoading(true);
    setCareerError(null);

    api
      .get(`/players/${encodedId}/career`, { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isPlainObject(res.data)) {
          setCareerError("Unable to load data. Please try again.");
          return;
        }
        setCareer(res.data);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setCareerError(getApiErrorMessage(err, "Player"));
      })
      .finally(() => {
        if (active) setCareerLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [encodedId, careerReload]);

  const [recentInnings, retryRecent] = usePlayerSection(
    `/players/${encodedId}/recent-innings`,
    "Recent innings",
    identity,
  );
  const [progression, retryProgression] = usePlayerSection(
    `/players/${encodedId}/career-progression`,
    "Career progression",
    buildCareerProgression,
  );
  const [opponents, retryOpponents] = usePlayerSection(
    `/players/${encodedId}/opponents`,
    "Opponent statistics",
    identity,
  );
  const [seasonStats, retrySeasonStats] = usePlayerSection(
    `/players/${encodedId}/season-stats`,
    "Season statistics",
    identity,
  );
  const [venues, retryVenues] = usePlayerSection(
    `/players/${encodedId}/venues`,
    "Venue statistics",
    identity,
  );

  if (careerLoading) {
    return (
      <div className="flex min-w-0 flex-col gap-6">
        <LoadingSkeleton variant="card" label="Loading player profile..." />
        <LoadingSkeleton variant="table" rows={6} label="Loading player statistics..." />
      </div>
    );
  }

  if (careerError) {
    return (
      <div className="flex min-w-0 flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Link
            to="/players"
            className="inline-flex min-h-11 items-center gap-1.5 rounded-full border border-border-subtle bg-surface px-3.5 py-1.5 text-xs font-semibold text-on-surface transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-low sm:min-h-9"
          >
            <ArrowLeft size={14} aria-hidden="true" />
            <span>Back to Players</span>
          </Link>
        </div>
        <h1 className="font-display text-3xl font-extrabold tracking-tight text-on-surface sm:text-4xl">
          Player Profile
        </h1>
        <ErrorBanner
          message={careerError}
          onRetry={() => setCareerReload((prev) => prev + 1)}
        />
      </div>
    );
  }

  if (!career) {
    return (
      <div className="flex min-w-0 flex-col gap-6">
        <h1 className="font-display text-3xl font-extrabold tracking-tight text-on-surface sm:text-4xl">
          Player Profile
        </h1>
        <EmptyState
          title="Player not found."
          action={
            <Link
              to="/players"
              className="inline-flex min-h-11 items-center rounded-control bg-primary px-4 py-2 text-sm font-semibold text-on-primary hover:bg-primary-container"
            >
              Back to Players
            </Link>
          }
        />
      </div>
    );
  }

  return (
    <div className="flex min-w-0 flex-col gap-6 sm:gap-8">
      <PlayerProfileHeader career={career} playerId={playerId} />
      <PlayerCareerStats career={career} />
      <PlayerSeasonStatsCard section={seasonStats} onRetry={retrySeasonStats} />
      <CareerProgressionChart section={progression} onRetry={retryProgression} />
      <PlayerRecentInningsCard section={recentInnings} onRetry={retryRecent} />
      <div className="grid gap-6 xl:grid-cols-2">
        <PlayerOpponentsCard section={opponents} onRetry={retryOpponents} />
        <PlayerVenuesCard section={venues} onRetry={retryVenues} />
      </div>
    </div>
  );
}

export default PlayerProfile;
