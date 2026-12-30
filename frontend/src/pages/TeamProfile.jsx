import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";

import TEAM_LOGOS from "../utils/teamLogos";
import api from "../services/api";
import ErrorBanner from "../components/ErrorBanner";
import {
  formatStat,
  getApiErrorMessage,
  getPlayerRowKey,
  isCanceledError,
  isObjectArray,
  isPlainObject,
} from "../utils/errors";

const INITIAL_SECTION = { data: [], loading: true, error: null };

function TeamProfile() {
  const { teamName } = useParams();
  const encodedTeamName = encodeURIComponent(teamName);

  const [team, setTeam] = useState(null);
  const [teamLoading, setTeamLoading] = useState(true);
  const [teamError, setTeamError] = useState(null);
  const [teamReload, setTeamReload] = useState(0);

  const [topBatters, setTopBatters] = useState(INITIAL_SECTION);
  const [battersReload, setBattersReload] = useState(0);

  const [topBowlers, setTopBowlers] = useState(INITIAL_SECTION);
  const [bowlersReload, setBowlersReload] = useState(0);

  const [recentForm, setRecentForm] = useState(INITIAL_SECTION);
  const [formReload, setFormReload] = useState(0);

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

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setTopBatters(INITIAL_SECTION);

    api
      .get(`/teams/${encodedTeamName}/stats`, { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isObjectArray(res.data)) {
          setTopBatters({ data: [], loading: false, error: "Unable to load data. Please try again." });
          return;
        }
        setTopBatters({ data: res.data, loading: false, error: null });
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setTopBatters({ data: [], loading: false, error: getApiErrorMessage(err, "Top run scorers") });
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [encodedTeamName, battersReload]);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setTopBowlers(INITIAL_SECTION);

    api
      .get(`/teams/${encodedTeamName}/bowlers`, { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isObjectArray(res.data)) {
          setTopBowlers({ data: [], loading: false, error: "Unable to load data. Please try again." });
          return;
        }
        setTopBowlers({ data: res.data, loading: false, error: null });
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setTopBowlers({ data: [], loading: false, error: getApiErrorMessage(err, "Top wicket takers") });
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [encodedTeamName, bowlersReload]);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setRecentForm(INITIAL_SECTION);

    api
      .get(`/teams/${encodedTeamName}/recent-form`, { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isObjectArray(res.data)) {
          setRecentForm({ data: [], loading: false, error: "Unable to load data. Please try again." });
          return;
        }
        setRecentForm({ data: res.data, loading: false, error: null });
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setRecentForm({ data: [], loading: false, error: getApiErrorMessage(err, "Recent form") });
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [encodedTeamName, formReload]);

  if (teamLoading) {
    return (
      <div className="text-2xl text-white">
        Loading...
      </div>
    );
  }

  if (teamError) {
    return (
      <div className="text-white">
        <h1 className="mb-8 text-5xl font-bold">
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
      <div className="text-2xl text-white">
        Team not found.
      </div>
    );
  }

  const losses =
    typeof team.matches === "number" &&
    Number.isFinite(team.matches) &&
    typeof team.wins === "number" &&
    Number.isFinite(team.wins) &&
    typeof team.no_results === "number" &&
    Number.isFinite(team.no_results)
      ? team.matches - team.wins - team.no_results
      : null;

  return (
    <div className="text-white">

      <h1 className="mb-8 text-5xl font-bold">
        Team Profile
      </h1>

      <div className="rounded-xl bg-slate-800 p-8">

        <div className="mb-6 flex items-center gap-4">

        <img
          src={TEAM_LOGOS[team.team_name]}
          alt={team.team_name}
          className="h-16 w-16 object-contain"
        />

        <h2 className="text-3xl font-semibold">
          {team.team_name}
        </h2>

      </div>

        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">

          <div className="rounded-lg bg-slate-700 p-4">
            <p className="text-slate-300">
              Matches
            </p>

            <p className="text-3xl font-bold">
              {formatStat(team.matches)}
            </p>
          </div>

          <div className="rounded-lg bg-slate-700 p-4">
            <p className="text-slate-300">
              Wins
            </p>

            <p className="text-3xl font-bold">
              {formatStat(team.wins)}
            </p>
          </div>

          <div className="rounded-lg bg-slate-700 p-4">
            <p className="text-slate-300">
              Losses
            </p>

            <p className="text-3xl font-bold">
              {formatStat(losses)}
            </p>
          </div>

          <div className="rounded-lg bg-slate-700 p-4">
            <p className="text-slate-300">
              Win %
            </p>

            <p className="text-3xl font-bold">
              {formatStat(team.win_percentage, "%")}
            </p>
          </div>

          <div className="rounded-lg bg-slate-700 p-4">
            <p className="text-slate-300">
              Highest Score
            </p>

            <p className="text-3xl font-bold">
              {formatStat(team.highest_score)}
            </p>
          </div>

          <div className="rounded-lg bg-slate-700 p-4">
            <p className="text-slate-300">
              Lowest Score
            </p>

            <p className="text-3xl font-bold">
              {formatStat(team.lowest_score)}
            </p>
          </div>

        </div>

        <div className="mt-10">

          <h3 className="mb-5 text-2xl font-bold">
            Recent Form
          </h3>

          {recentForm.loading && (
            <div className="rounded-lg bg-slate-700 p-4 text-slate-300">
              Loading recent form...
            </div>
          )}

          {!recentForm.loading && recentForm.error && (
            <ErrorBanner
              message={recentForm.error}
              onRetry={() => setFormReload((prev) => prev + 1)}
            />
          )}

          {!recentForm.loading && !recentForm.error && recentForm.data.length === 0 && (
            <div className="rounded-lg bg-slate-700 p-4 text-slate-300">
              No recent matches found.
            </div>
          )}

          {!recentForm.loading && !recentForm.error && recentForm.data.length > 0 && (
            <div className="flex gap-3">

              {recentForm.data.map((match, index) => (

                <div
                  key={index}
                  className={`flex h-12 w-12 items-center justify-center rounded-full text-lg font-bold text-white ${
                    match.result === "W"
                      ? "bg-green-600"
                      : match.result === "NR"
                        ? "bg-slate-500"
                        : "bg-red-600"
                  }`}
                >
                  {formatStat(match.result)}
                </div>

              ))}

            </div>
          )}

        </div>

        <div className="mt-10">

          <h3 className="mb-5 text-2xl font-bold">
            Top Run Scorers
          </h3>

          {topBatters.loading && (
            <div className="rounded-lg bg-slate-700 p-4 text-slate-300">
              Loading top run scorers...
            </div>
          )}

          {!topBatters.loading && topBatters.error && (
            <ErrorBanner
              message={topBatters.error}
              onRetry={() => setBattersReload((prev) => prev + 1)}
            />
          )}

          {!topBatters.loading && !topBatters.error && topBatters.data.length === 0 && (
            <div className="rounded-lg bg-slate-700 p-4 text-slate-300">
              No batting statistics available.
            </div>
          )}

          {!topBatters.loading && !topBatters.error && topBatters.data.length > 0 && (
            <table className="w-full">

              <thead>

                <tr className="border-b border-slate-700">
                  <th className="py-3 text-left">
                    Player
                  </th>

                  <th className="text-right">
                    Runs
                  </th>
                </tr>

              </thead>

              <tbody>

                {topBatters.data.map((player, index) => (

                  <tr
                    key={getPlayerRowKey(player.player_id, player.batter, index)}
                    className="border-b border-slate-700"
                  >

                    <td className="py-3">
                      {formatStat(player.batter)}
                    </td>

                    <td className="text-right">
                      {formatStat(player.runs)}
                    </td>

                  </tr>

                ))}

              </tbody>

            </table>
          )}

        </div>

        <div className="mt-10">

          <h3 className="mb-5 text-2xl font-bold">
            Top Wicket Takers
          </h3>

          {topBowlers.loading && (
            <div className="rounded-lg bg-slate-700 p-4 text-slate-300">
              Loading top wicket takers...
            </div>
          )}

          {!topBowlers.loading && topBowlers.error && (
            <ErrorBanner
              message={topBowlers.error}
              onRetry={() => setBowlersReload((prev) => prev + 1)}
            />
          )}

          {!topBowlers.loading && !topBowlers.error && topBowlers.data.length === 0 && (
            <div className="rounded-lg bg-slate-700 p-4 text-slate-300">
              No bowling statistics available.
            </div>
          )}

          {!topBowlers.loading && !topBowlers.error && topBowlers.data.length > 0 && (
            <table className="w-full">

              <thead>

                <tr className="border-b border-slate-700">
                  <th className="py-3 text-left">
                    Bowler
                  </th>

                  <th className="text-right">
                    Wickets
                  </th>
                </tr>

              </thead>

              <tbody>

                {topBowlers.data.map((bowler, index) => (

                  <tr
                    key={getPlayerRowKey(bowler.player_id, bowler.bowler, index)}
                    className="border-b border-slate-700"
                  >

                    <td className="py-3">
                      {formatStat(bowler.bowler)}
                    </td>

                    <td className="text-right">
                      {formatStat(bowler.wickets)}
                    </td>

                  </tr>

                ))}

              </tbody>

            </table>
          )}

        </div>

      </div>

    </div>
  );
}

export default TeamProfile;