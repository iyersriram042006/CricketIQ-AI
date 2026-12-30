import { useEffect, useRef, useState } from "react";

import api from "../services/api";
import TeamSearch from "../components/TeamSearch";
import TEAM_LOGOS from "../utils/teamLogos";
import ErrorBanner from "../components/ErrorBanner";
import {
  formatStat,
  getApiErrorMessage,
  isCanceledError,
  isPlainObject,
} from "../utils/errors";

function TeamComparison() {
  const [team1, setTeam1] = useState("");
  const [team2, setTeam2] = useState("");
  const [comparedTeams, setComparedTeams] = useState(null);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const controllerRef = useRef(null);
  const lastRequestRef = useRef(null);

  useEffect(() => {
    return () => {
      controllerRef.current?.abort();
    };
  }, []);

  const runComparison = (selected) => {
    lastRequestRef.current = selected;

    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;

    setLoading(true);
    setError(null);
    setResult(null);
    setComparedTeams(null);

    api
      .get("/teams/compare", {
        params: selected,
        signal: controller.signal,
      })
      .then((res) => {
        if (controllerRef.current !== controller) return;
        if (!isPlainObject(res.data)) {
          setResult(null);
          setComparedTeams(null);
          setError("Unable to load data. Please try again.");
          return;
        }
        setResult(res.data);
        setComparedTeams(selected);
      })
      .catch((err) => {
        if (controllerRef.current !== controller || isCanceledError(err)) return;
        setResult(null);
        setComparedTeams(null);
        setError(getApiErrorMessage(err, "Team"));
      })
      .finally(() => {
        if (controllerRef.current === controller) {
          setLoading(false);
        }
      });
  };

  const compareTeams = () => {
    if (!team1 || !team2) return;
    runComparison({ team1, team2 });
  };

  const retryComparison = () => {
    if (!lastRequestRef.current) return;
    runComparison(lastRequestRef.current);
  };

  return (
    <div className="text-white">

      <h1 className="mb-8 text-5xl font-bold">
        Team Comparison
      </h1>

      <div className="mb-8 grid gap-4 md:grid-cols-3">

        <TeamSearch
          onSelect={setTeam1}
        />

        <TeamSearch
          onSelect={setTeam2}
        />

        <button
          type="button"
          onClick={compareTeams}
          disabled={!team1 || !team2 || loading}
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

      {!loading && !error && result && comparedTeams && (

        <div className="rounded-xl bg-slate-800 p-8">

          <div className="mb-10 flex items-center justify-center gap-12">

            <div className="flex flex-col items-center">

              <img
                src={TEAM_LOGOS[comparedTeams.team1]}
                alt={comparedTeams.team1}
                className="mb-3 h-20 w-20 object-contain"
              />

              <p className="text-center text-lg font-semibold">
                {comparedTeams.team1}
              </p>

            </div>

            <div className="text-4xl font-bold text-slate-400">
              VS
            </div>

            <div className="flex flex-col items-center">

              <img
                src={TEAM_LOGOS[comparedTeams.team2]}
                alt={comparedTeams.team2}
                className="mb-3 h-20 w-20 object-contain"
              />

              <p className="text-center text-lg font-semibold">
                {comparedTeams.team2}
              </p>

            </div>

          </div>

          <h2 className="mb-6 text-center text-3xl font-bold">
            Head to Head
          </h2>

          <div className="grid gap-6 md:grid-cols-3">

            <div className="rounded-lg bg-slate-700 p-6">

              <p className="text-slate-300">
                Matches Played
              </p>

              <p className="text-4xl font-bold">
                {formatStat(result.matches)}
              </p>

            </div>

            <div className="rounded-lg bg-slate-700 p-6">

              <p className="text-slate-300">
                {comparedTeams.team1} Wins
              </p>

              <p className="text-4xl font-bold">
                {formatStat(result.team1_wins)}
              </p>

            </div>

            <div className="rounded-lg bg-slate-700 p-6">

              <p className="text-slate-300">
                {comparedTeams.team2} Wins
              </p>

              <p className="text-4xl font-bold">
                {formatStat(result.team2_wins)}
              </p>

            </div>

          </div>

        </div>

      )}

    </div>
  );
}

export default TeamComparison;