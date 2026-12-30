import { useEffect, useState } from "react";
import api from "../services/api";
import ErrorBanner from "./ErrorBanner";
import {
  formatStat,
  getApiErrorMessage,
  getPlayerRowKey,
  isCanceledError,
  isObjectArray,
} from "../utils/errors";

function PurpleCapTable() {
  const [players, setPlayers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setPlayers([]);
    setLoading(true);
    setError(null);

    api
      .get("/analytics/purple-cap", { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isObjectArray(res.data)) {
          setError("Unable to load data. Please try again.");
          return;
        }
        setPlayers(res.data);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setError(getApiErrorMessage(err, "Purple Cap leaderboard"));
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
          🟣 Purple Cap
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
        🟣 Purple Cap
      </h2>

      {players.length === 0 ? (
        <p className="text-slate-300">
          No Purple Cap data available.
        </p>
      ) : (
        <table className="w-full">

          <thead>
            <tr className="border-b border-gray-700">
              <th className="py-3 text-left">#</th>
              <th className="text-left">Bowler</th>
              <th className="text-right">Wickets</th>
            </tr>
          </thead>

          <tbody>

            {players.map((player, index) => (

              <tr
                key={getPlayerRowKey(player.player_id, player.bowler, index)}
                className="border-b border-gray-800"
              >
                <td className="py-3">{index + 1}</td>
                <td>{formatStat(player.bowler)}</td>
                <td className="text-right">{formatStat(player.wickets)}</td>
              </tr>

            ))}

          </tbody>

        </table>
      )}

    </div>
  );
}

export default PurpleCapTable;