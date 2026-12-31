export function computeBarPercent(value, max) {
  if (
    typeof value !== "number" ||
    !Number.isFinite(value) ||
    value <= 0 ||
    typeof max !== "number" ||
    !Number.isFinite(max) ||
    max <= 0
  ) {
    return 0;
  }

  return Math.min(100, (value / max) * 100);
}
