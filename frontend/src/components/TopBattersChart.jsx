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

import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from "recharts";

function TopBattersChart() {
  const [data, setData] = useState([]);
  const [limit, setLimit] = useState(10);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setData([]);
    setLoading(true);
    setError(null);

    api
      .get("/analytics/top-batters", {
        params: { limit },
        signal: controller.signal,
      })
      .then((res) => {
        if (!active) return;
        if (!isObjectArray(res.data)) {
          setError("Unable to load data. Please try again.");
          return;
        }
        setData(res.data);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setError(getApiErrorMessage(err, "Top batters chart"));
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [limit, reloadKey]);

  const chartData = Array.isArray(data)
    ? data
        .filter((item) => typeof item?.runs === "number" && Number.isFinite(item.runs))
        .map((item, index) => ({
          ...item,
          chartKey: getPlayerRowKey(item.player_id, item.batter, index),
        }))
    : [];

  return (
    <div className="mt-10 rounded-xl bg-gray-900 p-6">

      <div className="mb-6 flex items-center justify-between">

        <h2 className="text-3xl font-bold">
          Top Run Scorers
        </h2>

        <div className="flex items-center gap-3">

          <span>Show</span>

          <select
            value={limit}
            onChange={(e) => setLimit(Number(e.target.value))}
            className="rounded-lg bg-slate-800 px-3 py-2 text-white"
          >
            <option value={5}>Top 5</option>
            <option value={10}>Top 10</option>
            <option value={20}>Top 20</option>
          </select>

        </div>

      </div>

      {loading && (
        <div className="rounded-lg bg-slate-800 p-6 text-slate-300">
          Loading chart...
        </div>
      )}

      {!loading && error && (
        <ErrorBanner
          message={error}
          onRetry={() => setReloadKey((prev) => prev + 1)}
        />
      )}

      {!loading && !error && chartData.length === 0 && (
        <div className="rounded-lg bg-slate-800 p-6 text-slate-300">
          No batting chart data available.
        </div>
      )}

      {!loading && !error && chartData.length > 0 && (
        <ResponsiveContainer width="100%" height={400}>
          <BarChart data={chartData}>
            <XAxis
              dataKey="chartKey"
              tickFormatter={(key) => {
                const match = chartData.find((item) => item.chartKey === key);
                return formatStat(match?.batter);
              }}
            />
            <YAxis />
            <Tooltip
              labelFormatter={(_, payload) => formatStat(payload?.[0]?.payload?.batter)}
            />
            <Bar dataKey="runs" />
          </BarChart>
        </ResponsiveContainer>
      )}

    </div>
  );
}

export default TopBattersChart;