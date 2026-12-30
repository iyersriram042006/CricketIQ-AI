import { useEffect, useRef, useState } from "react";

import api from "../services/api";
import PlayerSearch from "../components/PlayerSearch";
import ErrorBanner from "../components/ErrorBanner";
import {
  formatStat,
  getApiErrorMessage,
  isCanceledError,
  isObjectArray,
} from "../utils/errors";

function PlayerComparison() {
  const [player1, setPlayer1] = useState("");
  const [player2, setPlayer2] = useState("");

  const [players, setPlayers] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [hasSearched, setHasSearched] = useState(false);

  const controllerRef = useRef(null);
  const lastRequestRef = useRef(null);

  useEffect(() => {
    setPlayer1("");
    setPlayer2("");

    return () => {
      controllerRef.current?.abort();
    };
  }, []);

  const runComparison = (params) => {
    lastRequestRef.current = params;

    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;

    setLoading(true);
    setError(null);
    setPlayers([]);
    setHasSearched(true);

    api
      .get("/player-comparison", {
        params,
        signal: controller.signal,
      })
      .then((res) => {
        if (controllerRef.current !== controller) return;
        if (!isObjectArray(res.data)) {
          setPlayers([]);
          setError("Unable to load data. Please try again.");
          return;
        }
        setPlayers(res.data);
      })
      .catch((err) => {
        if (controllerRef.current !== controller || isCanceledError(err)) return;
        setPlayers([]);
        setError(getApiErrorMessage(err, "Player"));
      })
      .finally(() => {
        if (controllerRef.current === controller) {
          setLoading(false);
        }
      });
  };

  const comparePlayers = () => {
    if (!player1 || !player2) return;
    runComparison({ player1, player2 });
  };

  const retryComparison = () => {
    if (!lastRequestRef.current) return;
    runComparison(lastRequestRef.current);
  };

  return (
    <div className="text-white">

      <h1 className="mb-8 text-5xl font-bold">
        Player Comparison
      </h1>

      <div className="mb-8 grid gap-4 md:grid-cols-3">

        <PlayerSearch
          onSelect={setPlayer1}
        />

        <PlayerSearch
          onSelect={setPlayer2}
        />

        <button
          type="button"
          onClick={comparePlayers}
          disabled={!player1 || !player2 || loading}
          className="rounded-lg bg-blue-600 px-6 py-3 hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-600"
        >
          {loading ? "Comparing..." : "Compare"}
        </button>

      </div>

      {loading && (
        <div className="rounded-xl border border-slate-700 bg-slate-800 p-6 text-slate-300">
          Loading comparison...
        </div>
      )}

      {!loading && error && (
        <ErrorBanner
          message={error}
          onRetry={retryComparison}
        />
      )}

      {!loading && !error && hasSearched && players.length === 0 && (
        <div className="rounded-xl border border-slate-700 bg-slate-800 p-6 text-slate-300">
          No comparison data found.
        </div>
      )}

      {!loading && !error && players.length > 0 && (

        <table className="w-full">

          <thead>

            <tr className="border-b border-slate-700">
              <th className="py-3 text-left">Player</th>
              <th className="text-right">Runs</th>
              <th className="text-right">Balls</th>
              <th className="text-right">4s</th>
              <th className="text-right">6s</th>
              <th className="text-right">SR</th>
            </tr>

          </thead>

          <tbody>

            {players.map((player) => (

              <tr
                key={player.player_id}
                className="border-b border-slate-700"
              >

                <td className="py-3">
                  {formatStat(player.player_name)}
                </td>

                <td className="text-right">
                  {formatStat(player.runs)}
                </td>

                <td className="text-right">
                  {formatStat(player.balls_faced)}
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

export default PlayerComparison;