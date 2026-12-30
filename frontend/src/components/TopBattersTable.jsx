import { useEffect, useState } from "react";
import api from "../services/api";
import ErrorBanner from "./ErrorBanner";
import {
  formatNumber,
  formatStat,
  getApiErrorMessage,
  getPlayerRowKey,
  isCanceledError,
  isObjectArray,
} from "../utils/errors";

function TopBattersTable() {
  const [batters, setBatters] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setBatters([]);
    setLoading(true);
    setError(null);

    api
      .get("/analytics/top-batters", { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isObjectArray(res.data)) {
          setError("Unable to load data. Please try again.");
          return;
        }
        setBatters(res.data);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setError(getApiErrorMessage(err, "Top batters"));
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
          Top 10 Batters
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
        Top 10 Batters
      </h2>

      {batters.length === 0 ? (
        <p className="text-slate-300">
          No batting statistics available.
        </p>
      ) : (
        <table className="w-full">

          <thead>

            <tr className="border-b border-gray-700">
              <th className="py-3 text-left">#</th>
              <th className="text-left">Player</th>
              <th className="text-right">Runs</th>
              <th className="text-right">Balls</th>
              <th className="text-right">4s</th>
              <th className="text-right">6s</th>
              <th className="text-right">SR</th>
            </tr>

          </thead>

          <tbody>

            {batters.map((player, index) => (

              <tr
                key={getPlayerRowKey(player.player_id, player.batter, index)}
                className="border-b border-gray-800 hover:bg-gray-800"
              >
                <td className="py-3">{index + 1}</td>

                <td>{formatStat(player.batter)}</td>

                <td className="text-right">
                  {formatNumber(player.runs)}
                </td>

                <td className="text-right">
                  {formatNumber(player.balls_faced)}
                </td>

                <td className="text-right">
                  {formatStat(player.fours)}
                </td>

                <td className="text-right">
                  {formatStat(player.sixes)}
                </td>

                <td className="text-right">
                  {formatStat(player.strike_rate)}
                </td>

              </tr>

            ))}

          </tbody>

        </table>
      )}

    </div>
  );
}

export default TopBattersTable;