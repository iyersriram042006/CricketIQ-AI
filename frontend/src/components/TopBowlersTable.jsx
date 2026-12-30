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

function TopBowlersTable() {
  const [bowlers, setBowlers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setBowlers([]);
    setLoading(true);
    setError(null);

    api
      .get("/analytics/top-bowlers", { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isObjectArray(res.data)) {
          setError("Unable to load data. Please try again.");
          return;
        }
        setBowlers(res.data);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setError(getApiErrorMessage(err, "Top bowlers"));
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
      <div className="mt-10 rounded-xl bg-gray-900 p-6 text-white">
        Loading...
      </div>
    );
  }

  if (error) {
    return (
      <div className="mt-10 rounded-xl bg-gray-900 p-6 text-white">
        <h2 className="mb-4 text-3xl font-bold">
          Top 10 Bowlers
        </h2>
        <ErrorBanner
          message={error}
          onRetry={() => setReloadKey((prev) => prev + 1)}
        />
      </div>
    );
  }

  return (
    <div className="mt-10 rounded-xl bg-gray-900 p-6">

      <h2 className="mb-6 text-3xl font-bold">
        Top 10 Bowlers
      </h2>

      {bowlers.length === 0 ? (
        <p className="text-slate-300">
          No bowling statistics available.
        </p>
      ) : (
        <table className="w-full">

          <thead>
            <tr className="border-b border-gray-700">
              <th className="py-3 text-left">#</th>
              <th className="text-left">Bowler</th>
              <th className="text-right">Matches</th>
              <th className="text-right">Wickets</th>
            </tr>
          </thead>

          <tbody>

            {bowlers.map((bowler, index) => (

              <tr
                key={getPlayerRowKey(bowler.player_id, bowler.bowler, index)}
                className="border-b border-gray-800 hover:bg-gray-800"
              >

                <td className="py-3">{index + 1}</td>

                <td>{formatStat(bowler.bowler)}</td>

                <td className="text-right">
                  {formatStat(bowler.matches)}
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
  );
}

export default TopBowlersTable;