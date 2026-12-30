import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import api from "../services/api";
import {
  CHART_SERIES_COLORS,
  getChartAxisProps,
  getChartGridProps,
  getChartTooltipProps,
} from "../utils/chartTheme";
import {
  formatNumber,
  formatStat,
  getApiErrorMessage,
  getPlayerRowKey,
  isCanceledError,
  isObjectArray,
} from "../utils/errors";
import ErrorBanner from "./ErrorBanner";
import {
  Card,
  EmptyState,
  LoadingSkeleton,
  SectionHeader,
  Select,
} from "./ui";

const LIMIT_OPTIONS = [
  { value: 5, label: "Top 5" },
  { value: 10, label: "Top 10" },
  { value: 20, label: "Top 20" },
];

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

  const xAxisProps = getChartAxisProps({
    interval: chartData.length > 8 ? "preserveStartEnd" : 0,
    angle: chartData.length > 6 ? -25 : 0,
    textAnchor: chartData.length > 6 ? "end" : "middle",
    height: chartData.length > 6 ? 64 : 36,
  });

  const yAxisProps = getChartAxisProps({
    width: 56,
    tickFormatter: (val) => formatNumber(val),
  });

  const gridProps = getChartGridProps();
  const tooltipProps = getChartTooltipProps({
    formatter: (value) => [formatNumber(value), "Runs"],
    labelFormatter: (_, payload) => formatStat(payload?.[0]?.payload?.batter),
  });

  return (
    <Card as="section" padding="md" className="flex flex-col gap-5">
      <SectionHeader
        title="Top Run Scorers"
        description="All-time cumulative runs comparison"
        actions={
          <Select
            id="top-batters-limit"
            name="top-batters-limit"
            label="Show"
            inline
            value={limit}
            options={LIMIT_OPTIONS}
            onChange={(e) => setLimit(Number(e.target.value))}
          />
        }
      />

      {loading && (
        <LoadingSkeleton variant="block" label="Loading chart..." className="h-[340px]" />
      )}

      {!loading && error && (
        <ErrorBanner
          message={error}
          onRetry={() => setReloadKey((prev) => prev + 1)}
        />
      )}

      {!loading && !error && chartData.length === 0 && (
        <EmptyState title="No batting chart data available." />
      )}

      {!loading && !error && chartData.length > 0 && (
        <div
          className="w-full min-w-0"
          role="img"
          aria-label={`Bar chart showing top ${chartData.length} all-time run scorers`}
        >
          <ResponsiveContainer width="100%" height={340} minWidth={0}>
            <BarChart
              data={chartData}
              margin={{ top: 12, right: 12, left: 4, bottom: 8 }}
            >
              <CartesianGrid {...gridProps} />
              <XAxis
                dataKey="chartKey"
                {...xAxisProps}
                tickFormatter={(key) => {
                  const match = chartData.find((item) => item.chartKey === key);
                  return formatStat(match?.batter);
                }}
              />
              <YAxis {...yAxisProps} />
              <Tooltip {...tooltipProps} />
              <Bar
                dataKey="runs"
                name="Runs"
                fill={CHART_SERIES_COLORS[0]}
                radius={[6, 6, 0, 0]}
                maxBarSize={52}
                isAnimationActive={false}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  );
}

export default TopBattersChart;
