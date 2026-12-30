import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";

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

function MatchScorecard() {
  const { matchId } = useParams();

  const [scorecard, setScorecard] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setScorecard(null);
    setLoading(true);
    setError(null);

    api
      .get(`/matches/${matchId}/scorecard`, { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (
          !isPlainObject(res.data) ||
          !isPlainObject(res.data.match) ||
          !isObjectArray(res.data.innings) ||
          !isObjectArray(res.data.batting) ||
          !isObjectArray(res.data.wickets)
        ) {
          setError("Unable to load data. Please try again.");
          return;
        }
        setScorecard(res.data);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setError(getApiErrorMessage(err, "Match"));
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [matchId, reloadKey]);

  if (loading) {
    return (
      <div className="text-2xl text-white">
        Loading...
      </div>
    );
  }

  if (error) {
    return (
      <div className="text-white">
        <h1 className="mb-8 text-5xl font-bold">
          Match Scorecard
        </h1>
        <ErrorBanner
          message={error}
          onRetry={() => setReloadKey((prev) => prev + 1)}
        />
      </div>
    );
  }

  if (!scorecard) {
    return (
      <div className="text-2xl text-white">
        Match not found.
      </div>
    );
  }

  return (
    <div className="text-white">

      <h1 className="mb-8 text-5xl font-bold">
        Match Scorecard
      </h1>

      <div className="mb-10 rounded-xl bg-slate-800 p-6">

        <h2 className="text-3xl font-bold">
          {formatStat(scorecard.match.team_1)} vs {formatStat(scorecard.match.team_2)}
        </h2>

        <p className="mt-2">
          <strong>Winner:</strong> {formatStat(scorecard.match.match_winner)}
        </p>

        <p>
          <strong>Venue:</strong> {formatStat(scorecard.match.venue)}
        </p>

        <p>
          <strong>Season:</strong> {formatStat(scorecard.match.season)}
        </p>

      </div>

      {scorecard.innings.length === 0 && (
        <div className="rounded-xl bg-slate-800 p-6 text-slate-300">
          No innings data available for this match.
        </div>
      )}

      {scorecard.innings.map((inning) => {
        const inningBatting = scorecard.batting.filter(
          (player) => player.innings_number === inning.innings_number
        );
        const inningWickets = scorecard.wickets.filter(
          (wicket) => wicket.innings_number === inning.innings_number
        );

        return (
          <div
            key={inning.innings_number}
            className="mb-10 rounded-xl bg-slate-800 p-6"
          >

            <h2 className="text-3xl font-bold">
              {formatStat(inning.batting_team)}{inning.super_over && " (Super Over)"}
            </h2>

            <p className="mb-6 mt-2 text-xl text-slate-300">
              {formatStat(inning.runs)}/{formatStat(inning.wickets)} ({formatStat(inning.overs)} overs)
            </p>

            <h3 className="mb-4 text-2xl font-semibold">
              Batting
            </h3>

            {inningBatting.length === 0 ? (
              <p className="mb-8 text-slate-300">
                No batting records available.
              </p>
            ) : (
              <table className="mb-8 w-full">

                <thead>

                  <tr className="border-b border-slate-700">
                    <th className="py-3 text-left">Batter</th>
                    <th>Runs</th>
                    <th>Balls</th>
                  </tr>

                </thead>

                <tbody>

                  {inningBatting.map((player, index) => (

                    <tr
                      key={`${inning.innings_number}-${getPlayerRowKey(player.player_id, player.batter, index)}`}
                      className="border-b border-slate-700"
                    >
                      <td className="py-3">
                        {formatStat(player.batter)}
                      </td>

                      <td>{formatStat(player.runs)}</td>

                      <td>{formatStat(player.balls)}</td>
                    </tr>

                  ))}

                </tbody>

              </table>
            )}

            <h3 className="mb-4 text-2xl font-semibold">
              Wickets
            </h3>

            {inningWickets.length === 0 ? (
              <p className="text-slate-300">
                No wickets fell.
              </p>
            ) : (
              <table className="w-full">

                <thead>

                  <tr className="border-b border-slate-700">
                    <th className="py-3 text-left">
                      Batter Out
                    </th>

                    <th>Bowler</th>

                    <th>Dismissal</th>
                  </tr>

                </thead>

                <tbody>

                  {inningWickets.map((wicket, index) => (

                    <tr
                      key={`${inning.innings_number}-${index}`}
                      className="border-b border-slate-700"
                    >
                      <td className="py-3">
                        {formatStat(wicket.batter_out)}
                      </td>

                      <td>{formatStat(wicket.bowler)}</td>

                      <td>{formatStat(wicket.kind_of_wicket)}</td>
                    </tr>

                  ))}

                </tbody>

              </table>
            )}

          </div>
        );
      })}

    </div>
  );
}

export default MatchScorecard;