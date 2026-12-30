export const CHART_SERIES_COLORS = [
  "var(--ciq-chart-1)",
  "var(--ciq-chart-2)",
  "var(--ciq-chart-3)",
  "var(--ciq-chart-4)",
  "var(--ciq-chart-5)",
];

export const CHART_TOKENS = {
  grid: "var(--ciq-chart-grid)",
  axis: "var(--ciq-chart-axis)",
  tooltipBg: "var(--ciq-chart-tooltip-bg)",
  tooltipBorder: "var(--ciq-chart-tooltip-border)",
  text: "var(--ciq-on-surface)",
  mutedText: "var(--ciq-on-surface-variant)",
};

export function getChartAxisProps(overrides = {}) {
  const { tick, axisLine, ...rest } = overrides;
  return {
    tick: {
      fill: CHART_TOKENS.axis,
      fontSize: 12,
      fontFamily: "var(--font-sans)",
      ...(tick || {}),
    },
    axisLine: {
      stroke: CHART_TOKENS.grid,
      ...(axisLine || {}),
    },
    tickLine: false,
    ...rest,
  };
}

export function getChartGridProps(overrides = {}) {
  return {
    stroke: CHART_TOKENS.grid,
    strokeDasharray: "3 3",
    vertical: false,
    ...overrides,
  };
}

export function getChartTooltipProps(overrides = {}) {
  const { contentStyle, labelStyle, itemStyle, cursor, ...rest } = overrides;
  return {
    contentStyle: {
      backgroundColor: CHART_TOKENS.tooltipBg,
      border: `1px solid ${CHART_TOKENS.tooltipBorder}`,
      borderRadius: "var(--ciq-radius-md)",
      color: CHART_TOKENS.text,
      fontSize: "13px",
      ...(contentStyle || {}),
    },
    labelStyle: {
      color: CHART_TOKENS.text,
      fontWeight: 600,
      marginBottom: "4px",
      ...(labelStyle || {}),
    },
    itemStyle: {
      color: CHART_TOKENS.mutedText,
      ...(itemStyle || {}),
    },
    cursor: {
      fill: CHART_TOKENS.grid,
      ...(cursor || {}),
    },
    ...rest,
  };
}

export function resolveChartTheme(element) {
  const target =
    element ?? (typeof document !== "undefined" ? document.documentElement : null);
  if (!target || typeof getComputedStyle !== "function") {
    return null;
  }

  const styles = getComputedStyle(target);
  const read = (name) => styles.getPropertyValue(name).trim();

  return {
    series: [1, 2, 3, 4, 5].map((n) => read(`--ciq-chart-${n}`)),
    grid: read("--ciq-chart-grid"),
    axis: read("--ciq-chart-axis"),
    tooltipBg: read("--ciq-chart-tooltip-bg"),
    tooltipBorder: read("--ciq-chart-tooltip-border"),
    text: read("--ciq-on-surface"),
    mutedText: read("--ciq-on-surface-variant"),
  };
}
