import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import ErrorBanner from "../ErrorBanner";
import {
  Card,
  EmptyState,
  LoadingSkeleton,
  SectionHeader,
} from "../ui";
import {
  CHART_SERIES_COLORS,
  getChartAxisProps,
  getChartGridProps,
  getChartTooltipProps,
} from "../../utils/chartTheme";
import { formatNumber } from "../../utils/errors";

function CareerProgressionChart({ section, onRetry }) {
  const xAxisProps = getChartAxisProps({
    tickCount: 8,
    label: {
      value: "Valid innings (chronological)",
      position: "insideBottom",
      offset: -14,
      fill: "var(--ciq-on-surface-variant)",
      fontSize: 11,
    },
  });
  const yAxisProps = getChartAxisProps({
    width: 60,
    domain: [0, "dataMax + 500"],
    tickFormatter: (val) => formatNumber(val),
  });
  const gridProps = getChartGridProps();
  const tooltipProps = getChartTooltipProps({
    formatter: (value) => [`${formatNumber(value)} Runs`, "Career Runs"],
    labelFormatter: (value, payload) => {
      const season = payload?.[0]?.payload?.season;
      return season ? `Innings ${value} (${season})` : `Innings ${value}`;
    },
  });

  return (
    <Card as="section" padding="md" className="flex flex-col gap-4">
      <SectionHeader
        title="Career Runs Progression"
        description="Cumulative runs across valid innings in chronological order"
      />

      {section.loading && (
        <LoadingSkeleton
          variant="block"
          label="Loading career progression..."
          className="h-[320px]"
        />
      )}

      {!section.loading && section.error && (
        <ErrorBanner message={section.error} onRetry={onRetry} />
      )}

      {!section.loading && !section.error && section.data.length === 0 && (
        <EmptyState title="No career progression data available." />
      )}

      {!section.loading && !section.error && section.data.length > 0 && (
        <div
          className="w-full min-w-0"
          role="img"
          aria-label={`Line chart showing cumulative career runs across ${section.data.length} innings`}
        >
          <ResponsiveContainer width="100%" height={320} minWidth={0}>
            <LineChart
              data={section.data}
              margin={{ top: 12, right: 16, left: 4, bottom: 24 }}
            >
              <CartesianGrid {...gridProps} />
              <XAxis dataKey="match" {...xAxisProps} interval="preserveStartEnd" minTickGap={40} />
              <YAxis {...yAxisProps} />
              <Tooltip {...tooltipProps} />
              <Line
                type="natural"
                dataKey="runs"
                stroke={CHART_SERIES_COLORS[0]}
                strokeWidth={3}
                dot={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  );
}

export default CareerProgressionChart;
