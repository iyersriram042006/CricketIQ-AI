import { useEffect, useState } from "react";
import { BarChart3, Shield } from "lucide-react";
import { Link } from "react-router-dom";
import api from "../services/api";
import ErrorBanner from "../components/ErrorBanner";
import TopBattersChart from "../components/TopBattersChart";
import TopBattersTable from "../components/TopBattersTable";
import TopBowlersTable from "../components/TopBowlersTable";
import TopTeamsTable from "../components/TopTeamsTable";
import FeaturedLeaderCard from "../components/dashboard/FeaturedLeaderCard";
import {
  SectionHeader,
  StatCard,
} from "../components/ui";
import {
  formatNumber,
  formatStat,
  getApiErrorMessage,
  isCanceledError,
  isObjectArray,
  isPlainObject,
} from "../utils/errors";

function useDashboardEndpoint(url, { expectArray, resourceLabel }) {
  const [data, setData] = useState(expectArray ? [] : null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setData(expectArray ? [] : null);
    setLoading(true);
    setError(null);

    api
      .get(url, { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        const valid = expectArray ? isObjectArray(res.data) : isPlainObject(res.data);
        if (!valid) {
          setError("Unable to load data. Please try again.");
          return;
        }
        setData(res.data);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setError(getApiErrorMessage(err, resourceLabel));
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [url, expectArray, resourceLabel, reloadKey]);

  const retry = () => setReloadKey((prev) => prev + 1);
  return { data, loading, error, retry };
}

function Dashboard() {
  const kpis = useDashboardEndpoint("/analytics/dashboard", {
    expectArray: false,
    resourceLabel: "Dashboard statistics",
  });
  const batters = useDashboardEndpoint("/analytics/top-batters", {
    expectArray: true,
    resourceLabel: "Top batters",
  });
  const bowlers = useDashboardEndpoint("/analytics/top-bowlers", {
    expectArray: true,
    resourceLabel: "Top bowlers",
  });
  const teams = useDashboardEndpoint("/analytics/top-teams", {
    expectArray: true,
    resourceLabel: "Top teams",
  });

  const leadBatter = batters.data.length > 0 ? batters.data[0] : null;
  const leadBowler = bowlers.data.length > 0 ? bowlers.data[0] : null;

  return (
    <div className="flex min-w-0 flex-col gap-8 sm:gap-10">
      {/* Cricket-themed Intelligence Studio hero (original CSS/SVG field geometry; no unverified photos) */}
      <section
        aria-label="CricketIQ Intelligence Studio overview"
        className="relative overflow-hidden rounded-xl border border-border-subtle bg-[#081425] px-5 py-7 text-[#d8e3fb] sm:px-8 sm:py-10 lg:px-10 lg:py-12"
      >
        {/* Subtle decorative pitch & inner-circle lines */}
        <svg
          aria-hidden="true"
          viewBox="0 0 360 220"
          className="pointer-events-none absolute -right-10 top-1/2 hidden h-[240px] w-[360px] -translate-y-1/2 opacity-20 md:block"
          fill="none"
        >
          <ellipse cx="180" cy="110" rx="150" ry="96" stroke="#89ceff" strokeWidth="1.25" />
          <ellipse cx="180" cy="110" rx="82" ry="52" stroke="#89ceff" strokeDasharray="5 5" strokeWidth="1" />
          <rect x="166" y="76" width="28" height="68" rx="2" stroke="#b5c4ff" strokeWidth="1.25" />
          <line x1="158" y1="86" x2="202" y2="86" stroke="#b5c4ff" strokeWidth="1" />
          <line x1="158" y1="134" x2="202" y2="134" stroke="#b5c4ff" strokeWidth="1" />
          <circle cx="180" cy="110" r="3" fill="#89ceff" />
        </svg>

        <div className="relative z-10 flex flex-col gap-6 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-2xl">
            <span className="inline-flex items-center gap-2 rounded-full border border-[#434656] bg-[#111c2d] px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-[#d8e3fb]">
              <span aria-hidden="true" className="h-2 w-2 rounded-full bg-[#38bdf8]" />
              CricketIQ Intelligence Studio
            </span>

            <h1 className="mt-4 font-display text-[32px] font-extrabold leading-[1.08] tracking-tight text-white sm:text-[42px] lg:text-[52px]">
              Cricket. Beyond the Scorecard.
            </h1>

            <p className="mt-3 max-w-xl text-sm leading-relaxed text-[#c3c5d8] sm:text-base">
              Explore verified historical batting, bowling, and franchise benchmarks built for analytical clarity.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <Link
              to="/analytics"
              className="inline-flex min-h-11 items-center justify-center gap-2 rounded-control bg-[#1d63ff] px-5 py-2.5 text-sm font-semibold text-white transition-colors duration-[var(--ciq-duration-state)] hover:bg-[#004bd3]"
            >
              <BarChart3 size={16} aria-hidden="true" />
              <span>Analytics</span>
            </Link>
            <Link
              to="/teams"
              className="inline-flex min-h-11 items-center justify-center gap-2 rounded-control border border-[#434656] bg-[#111c2d] px-5 py-2.5 text-sm font-semibold text-[#d8e3fb] transition-colors duration-[var(--ciq-duration-state)] hover:bg-[#1f2a3c]"
            >
              <Shield size={16} aria-hidden="true" />
              <span>Franchise Index</span>
            </Link>
          </div>
        </div>
      </section>

      {/* Six dataset overview KPI cards */}
      <section aria-label="Dataset overview" className="flex flex-col gap-4">
        {kpis.loading && (
          <div
            role="status"
            aria-busy="true"
            aria-live="polite"
            className="grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-3 xl:grid-cols-6"
          >
            <span className="sr-only">Loading dashboard statistics...</span>
            {Array.from({ length: 6 }).map((_, idx) => (
              <div
                key={idx}
                aria-hidden="true"
                className="rounded-lg border border-border-subtle bg-surface-low p-4 sm:p-6"
              >
                <div className="h-3.5 w-16 animate-pulse rounded-md bg-surface-container" />
                <div className="mt-3 h-7 w-24 animate-pulse rounded-md bg-surface-container" />
              </div>
            ))}
          </div>
        )}

        {!kpis.loading && kpis.error && (
          <ErrorBanner message={kpis.error} onRetry={kpis.retry} />
        )}

        {!kpis.loading && !kpis.error && kpis.data && (
          <div className="grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-3 xl:grid-cols-6">
            <StatCard label="Matches" value={kpis.data.matches} />
            <StatCard label="Players" value={kpis.data.players} />
            <StatCard label="Teams" value={kpis.data.teams} />
            <StatCard label="Venues" value={kpis.data.venues} />
            <StatCard label="Deliveries" value={kpis.data.deliveries} />
            <StatCard label="Wickets" value={kpis.data.wickets} />
          </div>
        )}
      </section>

      {/* Featured all-time leaders derived from live leaderboard API responses */}
      <section aria-label="Featured leaders" className="flex flex-col gap-4">
        <SectionHeader
          title="Featured Batting & Bowling Leaders"
          description="All-time cumulative records — distinct from season-specific caps"
        />

        <div className="grid gap-4 lg:grid-cols-2 lg:gap-6">
          <FeaturedLeaderCard
            eyebrow="#1 All-Time Run Scorer"
            accent="primary"
            playerId={leadBatter?.player_id}
            name={leadBatter?.batter}
            headlineValue={leadBatter?.runs}
            headlineLabel="Career Runs"
            loading={batters.loading}
            error={batters.error}
            onRetry={batters.retry}
            emptyTitle="No featured batter available."
            stats={[
              { label: "Balls", value: formatNumber(leadBatter?.balls_faced) },
              { label: "4s", value: formatNumber(leadBatter?.fours) },
              { label: "6s", value: formatNumber(leadBatter?.sixes) },
              { label: "SR", value: formatStat(leadBatter?.strike_rate) },
            ]}
          />

          <FeaturedLeaderCard
            eyebrow="#1 All-Time Wicket Taker"
            accent="secondary"
            playerId={leadBowler?.player_id}
            name={leadBowler?.bowler}
            headlineValue={leadBowler?.wickets}
            headlineLabel="Career Wickets"
            loading={bowlers.loading}
            error={bowlers.error}
            onRetry={bowlers.retry}
            emptyTitle="No featured bowler available."
            stats={[
              { label: "Matches", value: formatNumber(leadBowler?.matches) },
            ]}
          />
        </div>
      </section>

      {/* Top 10 Batting & Bowling leaderboards */}
      <div className="grid gap-6 xl:grid-cols-2">
        <TopBattersTable
          data={batters.data}
          loading={batters.loading}
          error={batters.error}
          onRetry={batters.retry}
        />

        <TopBowlersTable
          data={bowlers.data}
          loading={bowlers.loading}
          error={bowlers.error}
          onRetry={bowlers.retry}
        />
      </div>

      {/* Top Run Scorers chart */}
      <TopBattersChart />

      {/* Top Teams leaderboard */}
      <TopTeamsTable
        data={teams.data}
        loading={teams.loading}
        error={teams.error}
        onRetry={teams.retry}
      />
    </div>
  );
}

export default Dashboard;
