import { useEffect, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import api from "../services/api";
import ErrorBanner from "../components/ErrorBanner";
import TeamOverviewStats from "../components/team-profile/TeamOverviewStats";
import TeamProfileHeader from "../components/team-profile/TeamProfileHeader";
import TeamRecentFormCard from "../components/team-profile/TeamRecentFormCard";
import {
  TeamTopBattersCard,
  TeamTopBowlersCard,
} from "../components/team-profile/TeamLeadersCards";
import { EmptyState, LoadingSkeleton } from "../components/ui";
import {
  getApiErrorMessage,
  isCanceledError,
  isObjectArray,
  isPlainObject,
} from "../utils/errors";

const INITIAL_SECTION = { data: [], loading: true, error: null };

function useTeamSection(url, resourceLabel) {
  const [section, setSection] = useState(INITIAL_SECTION);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setSection(INITIAL_SECTION);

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
        setSection({ data: res.data, loading: false, error: null });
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
  }, [url, resourceLabel, reloadKey]);

  const retry = () => setReloadKey((prev) => prev + 1);
  return [section, retry];
}

function TeamProfile() {
  const { teamName } = useParams();
  const encodedTeamName = encodeURIComponent(String(teamName ?? ""));

  const [team, setTeam] = useState(null);
  const [teamLoading, setTeamLoading] = useState(true);
  const [teamError, setTeamError] = useState(null);
  const [teamReload, setTeamReload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setTeam(null);
    setTeamLoading(true);
    setTeamError(null);

    api
      .get(`/teams/${encodedTeamName}`, { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isPlainObject(res.data)) {
          setTeamError("Unable to load data. Please try again.");
          return;
        }
        setTeam(res.data);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setTeamError(getApiErrorMessage(err, "Team"));
      })
      .finally(() => {
        if (active) setTeamLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [encodedTeamName, teamReload]);

  const [topBatters, retryBatters] = useTeamSection(
    `/teams/${encodedTeamName}/stats`,
    "Top run scorers",
  );
  const [topBowlers, retryBowlers] = useTeamSection(
    `/teams/${encodedTeamName}/bowlers`,
    "Top wicket takers",
  );
  const [recentForm, retryForm] = useTeamSection(
    `/teams/${encodedTeamName}/recent-form`,
    "Recent form",
  );

  if (teamLoading) {
    return (
      <div className="flex min-w-0 flex-col gap-6">
        <LoadingSkeleton variant="card" label="Loading team profile..." />
        <LoadingSkeleton variant="table" rows={5} label="Loading team statistics..." />
      </div>
    );
  }

  if (teamError) {
    return (
      <div className="flex min-w-0 flex-col gap-6">
        <div>
          <Link
            to="/teams"
            className="inline-flex min-h-11 items-center gap-1.5 rounded-full border border-border-subtle bg-surface px-3.5 py-1.5 text-xs font-semibold text-on-surface transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-low sm:min-h-9"
          >
            <ArrowLeft size={14} aria-hidden="true" />
            <span>Back to Teams</span>
          </Link>
        </div>
        <h1 className="font-display text-3xl font-extrabold tracking-tight text-on-surface sm:text-4xl">
          Team Profile
        </h1>
        <ErrorBanner
          message={teamError}
          onRetry={() => setTeamReload((prev) => prev + 1)}
        />
      </div>
    );
  }

  if (!team) {
    return (
      <div className="flex min-w-0 flex-col gap-6">
        <h1 className="font-display text-3xl font-extrabold tracking-tight text-on-surface sm:text-4xl">
          Team Profile
        </h1>
        <EmptyState
          title="Team not found."
          action={
            <Link
              to="/teams"
              className="inline-flex min-h-11 items-center rounded-control bg-primary px-4 py-2 text-sm font-semibold text-on-primary hover:bg-primary-container"
            >
              Back to Teams
            </Link>
          }
        />
      </div>
    );
  }

  return (
    <div className="flex min-w-0 flex-col gap-6 sm:gap-8">
      <TeamProfileHeader team={team} teamName={teamName} />
      <TeamOverviewStats team={team} />
      <TeamRecentFormCard section={recentForm} onRetry={retryForm} />
      <div className="grid gap-6 xl:grid-cols-2">
        <TeamTopBattersCard section={topBatters} onRetry={retryBatters} />
        <TeamTopBowlersCard section={topBowlers} onRetry={retryBowlers} />
      </div>
    </div>
  );
}

export default TeamProfile;
