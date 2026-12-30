import { useEffect, useState } from "react";

import api from "../services/api";
import ErrorBanner from "../components/ErrorBanner";
import StatsCard from "../components/StatsCard";
import TopBattersTable from "../components/TopBattersTable";
import TopBowlersTable from "../components/TopBowlersTable";
import TopTeamsTable from "../components/TopTeamsTable";
import { getApiErrorMessage, isCanceledError, isPlainObject } from "../utils/errors";

function Dashboard() {
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setStats(null);
    setLoading(true);
    setError(null);

    api
      .get("/analytics/dashboard", { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isPlainObject(res.data)) {
          setError("Unable to load data. Please try again.");
          return;
        }
        setStats(res.data);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setError(getApiErrorMessage(err, "Dashboard statistics"));
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [reloadKey]);

  return (
    <div className="text-white">

      <h1 className="mb-10 text-5xl font-bold">
        Dashboard
      </h1>

      {loading && (
        <div className="rounded-xl bg-slate-800 p-6 text-slate-300">
          Loading dashboard statistics...
        </div>
      )}

      {!loading && error && (
        <ErrorBanner
          message={error}
          onRetry={() => setReloadKey((prev) => prev + 1)}
        />
      )}

      {!loading && !error && stats && (
        <div className="grid gap-6 md:grid-cols-2 xl:grid-cols-3">

          <StatsCard title="Matches" value={stats.matches} />
          <StatsCard title="Players" value={stats.players} />
          <StatsCard title="Teams" value={stats.teams} />
          <StatsCard title="Venues" value={stats.venues} />
          <StatsCard title="Deliveries" value={stats.deliveries} />
          <StatsCard title="Wickets" value={stats.wickets} />

        </div>
      )}

      <div className="mt-12 grid gap-8 xl:grid-cols-2">

        <TopBattersTable />

        <TopBowlersTable />

      </div>

      <div className="mt-8">
        <TopTeamsTable />
      </div>

    </div>
  );
}

export default Dashboard;