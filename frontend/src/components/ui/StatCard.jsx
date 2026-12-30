import { formatNumber, formatStat } from "../../utils/errors";
import Card from "./Card";

function StatCard({
  label,
  value,
  format = "number",
  suffix = "",
  meta = null,
  variant = "default",
  className = "",
}) {
  const displayValue =
    format === "number" && typeof value === "number" && Number.isFinite(value)
      ? `${formatNumber(value)}${suffix}`
      : formatStat(value, suffix);

  return (
    <Card variant={variant} padding="md" className={className}>
      <p className="text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
        {label}
      </p>
      <p className="mt-2 font-mono text-2xl font-bold tabular-nums tracking-tight text-on-surface sm:text-[26px]">
        {displayValue}
      </p>
      {meta !== null && (
        <div className="mt-1 text-xs text-muted">{meta}</div>
      )}
    </Card>
  );
}

export default StatCard;
