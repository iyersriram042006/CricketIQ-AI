import { useEffect, useState } from "react";
import api from "../services/api";
import {
  formatStat,
  getApiErrorMessage,
  isCanceledError,
  isObjectArray,
} from "../utils/errors";

function TeamSearch({ onSelect }) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (query.trim().length < 2) {
      setResults([]);
      setLoading(false);
      setError(null);
      return undefined;
    }

    const controller = new AbortController();
    let active = true;

    setResults([]);
    setError(null);

    const timeout = setTimeout(() => {
      setLoading(true);

      api
        .get("/teams/search", {
          params: {
            q: query,
          },
          signal: controller.signal,
        })
        .then((res) => {
          if (!active) return;
          if (
            !isObjectArray(res.data) ||
            !res.data.every((team) => typeof team.team_name === "string")
          ) {
            setResults([]);
            setError("Unable to load data. Please try again.");
            return;
          }
          setResults(res.data);
        })
        .catch((err) => {
          if (!active || isCanceledError(err)) return;
          setResults([]);
          setError(getApiErrorMessage(err, "Teams"));
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }, 300);

    return () => {
      active = false;
      clearTimeout(timeout);
      controller.abort();
    };
  }, [query]);

  return (
    <div className="relative w-full">
      <input
        type="text"
        placeholder="Search team..."
        className="w-full rounded-lg bg-slate-800 p-3 text-white outline-none focus:ring-2 focus:ring-blue-500"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />

      {loading && (
        <div className="absolute mt-1 w-full rounded-lg bg-slate-800 p-3 text-sm text-gray-400">
          Searching...
        </div>
      )}

      {!loading && error && (
        <div className="absolute z-50 mt-1 w-full rounded-lg border border-red-700 bg-red-950/90 p-3 text-sm text-red-200">
          {error}
        </div>
      )}

      {!loading && !error && results.length > 0 && (
        <div className="absolute z-50 mt-1 max-h-64 w-full overflow-y-auto rounded-lg border border-slate-700 bg-slate-800 shadow-xl">
          {results.map((team, index) => (
            <button
              key={`${team.team_name ?? "unknown"}-${index}`}
              type="button"
              className="block w-full px-4 py-3 text-left hover:bg-slate-700"
              onClick={() => {
                setQuery(team.team_name);
                setResults([]);
                setError(null);
                onSelect(team.team_name);
              }}
            >
              {formatStat(team.team_name)}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default TeamSearch;