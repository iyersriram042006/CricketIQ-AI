import { useEffect, useMemo, useState } from "react";

import api from "../services/api";
import ErrorBanner from "../components/ErrorBanner";
import SearchBar from "../components/SearchBar";
import TeamTable from "../components/TeamTable";
import { getApiErrorMessage, isCanceledError, isObjectArray } from "../utils/errors";

function Teams() {
  const [teams, setTeams] = useState([]);
  const [search, setSearch] = useState("");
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
      .get("/teams", { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (
          !isObjectArray(res.data) ||
          !res.data.every(
            (team) =>
              team.team_id !== null &&
              team.team_id !== undefined &&
              typeof team.team_name === "string"
          )
        ) {
          setError("Unable to load data. Please try again.");
          return;
        }
        setTeams(res.data);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setError(getApiErrorMessage(err, "Teams"));
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [reloadKey]);

  const filteredTeams = useMemo(() => {
    const query = search.toLowerCase();
    return teams.filter((team) =>
      String(team?.team_name ?? "")
        .toLowerCase()
        .includes(query)
    );
  }, [teams, search]);

  return (
    <div className="text-white">

      <h1 className="mb-2 text-5xl font-bold">
        Teams
      </h1>

      <p className="mb-6 text-slate-400">
        Total Teams: {!loading && !error ? filteredTeams.length : "–"}
      </p>

      <div className="mb-6">

        <SearchBar
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search team..."
        />

      </div>

      {loading && (
        <div className="rounded-xl border border-slate-700 bg-slate-800 p-6 text-slate-300">
          Loading teams...
        </div>
      )}

      {!loading && error && (
        <ErrorBanner
          message={error}
          onRetry={() => setReloadKey((prev) => prev + 1)}
        />
      )}

      {!loading && !error && filteredTeams.length === 0 && (
        <div className="rounded-xl border border-slate-700 bg-slate-800 p-6 text-slate-300">
          No teams found.
        </div>
      )}

      {!loading && !error && filteredTeams.length > 0 && (
        <TeamTable teams={filteredTeams} />
      )}

    </div>
  );
}

export default Teams;