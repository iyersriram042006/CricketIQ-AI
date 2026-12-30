export function buildCareerProgression(rows) {
  if (!Array.isArray(rows)) return [];

  let cumulativeRuns = 0;
  const chartData = [];

  for (const row of rows) {
    if (typeof row?.runs === "number" && Number.isFinite(row.runs)) {
      cumulativeRuns += row.runs;
      chartData.push({
        match: chartData.length + 1,
        season: row.season ?? null,
        runs: cumulativeRuns,
      });
    }
  }

  return chartData;
}
