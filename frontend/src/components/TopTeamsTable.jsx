import { useEffect, useState } from "react";
import api from "../services/api";
import TEAM_LOGOS from "../utils/teamLogos";
import ErrorBanner from "./ErrorBanner";
import {
  formatStat,
  getApiErrorMessage,
  isCanceledError,
  isObjectArray,
} from "../utils/errors";

function TopTeamsTable() {
  const [teams, setTeams] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setTeams([]);
    setLoading(true);
    setError(null);

    api
      .get("/analytics/top-teams", { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isObjectArray(res.data)) {
          setError("Unable to load data. Please try again.");
          return;
        }
        setTeams(res.data);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setError(getApiErrorMessage(err, "Top teams"));
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [reloadKey]);

  if (loading) {
    return (
      <div className="rounded-xl bg-gray-900 p-6 text-white">
        Loading...
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-xl bg-gray-900 p-6 text-white">
        <h2 className="mb-4 text-3xl font-bold">
          Top Teams
        </h2>
        <ErrorBanner
          message={error}
          onRetry={() => setReloadKey((prev) => prev + 1)}
        />
      </div>
    );
  }

  return (
    <div className="rounded-xl bg-gray-900 p-6">

      <h2 className="mb-6 text-3xl font-bold">
        Top Teams
      </h2>

      {teams.length === 0 ? (
        <p className="text-slate-300">
          No team statistics available.
        </p>
      ) : (
        <table className="w-full">

          <thead>

            <tr className="border-b border-gray-700">
              <th className="py-3 text-left">#</th>
              <th className="text-left">Team</th>
              <th className="text-right">Wins</th>
            </tr>

          </thead>

          <tbody>

            {teams.map((team, index) => (

              <tr
                key={`${team.team ?? "unknown"}-${index}`}
                className="border-b border-gray-800 hover:bg-gray-800"
              >

                <td className="py-3">
                  {index + 1}
                </td>

                <td>

                  <div className="flex items-center gap-3">

                    {TEAM_LOGOS[team.team] ? (
                      <img
                        src={TEAM_LOGOS[team.team]}
                        alt={team.team}
                        className="h-8 w-8 object-contain"
                      />
                    ) : (
                      <div
                        aria-hidden="true"
                        className="flex h-8 w-8 items-center justify-center rounded bg-slate-700 text-xs font-semibold text-slate-300"
                      >
                        {team.team?.charAt(0)?.toUpperCase() || "–"}
                      </div>
                    )}

                    <span>
                      {formatStat(team.team)}
                    </span>

                  </div>

                </td>

                <td className="text-right">
                  {formatStat(team.wins)}
                </td>

              </tr>

            ))}

          </tbody>

        </table>
      )}

    </div>
  );
}

export default TopTeamsTable;