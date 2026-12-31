import { useEffect, useMemo, useState } from "react";
import { Shield } from "lucide-react";

import api from "../services/api";
import ErrorBanner from "../components/ErrorBanner";
import SearchBar from "../components/SearchBar";
import TeamCardGrid from "../components/teams/TeamCardGrid";
import { Button, Card, EmptyState } from "../components/ui";
import {
  MISSING_VALUE,
  formatNumber,
  getApiErrorMessage,
  isCanceledError,
  isObjectArray,
} from "../utils/errors";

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

  const hasSearch = search.trim().length > 0;

  return (
    <div className="flex min-w-0 flex-col gap-6">
      <Card as="section" padding="lg" className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wider text-primary">
            Franchise Index
          </p>
          <h1 className="mt-1 font-display text-3xl font-extrabold tracking-tight text-on-surface sm:text-4xl">
            Teams
          </h1>
          <p className="mt-1.5 max-w-2xl text-sm text-on-surface-variant sm:text-base">
            Explore all canonical franchises returned by the dataset, including historical teams. Select any card to view its profile.
          </p>
        </div>

        <div className="shrink-0 rounded-lg border border-border-subtle bg-surface-low px-4 py-3 sm:text-right">
          <p className="font-mono text-sm font-semibold tabular-nums text-on-surface sm:text-base">
            Total Teams: {!loading && !error ? formatNumber(filteredTeams.length) : MISSING_VALUE}
          </p>
        </div>
      </Card>

      <Card padding="sm">
        <SearchBar
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          onClear={() => setSearch("")}
          placeholder="Search team..."
          ariaLabel="Search team"
        />
      </Card>

      {loading && (
        <div
          role="status"
          aria-busy="true"
          aria-live="polite"
          className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3"
        >
          <span className="sr-only">Loading teams...</span>
          {Array.from({ length: 6 }).map((_, idx) => (
            <div
              key={idx}
              aria-hidden="true"
              className="flex min-h-[96px] items-center gap-4 rounded-lg border border-border-subtle bg-surface-low p-5"
            >
              <div className="h-14 w-14 shrink-0 animate-pulse rounded-md bg-surface-container" />
              <div className="min-w-0 flex-1 space-y-2">
                <div className="h-5 w-3/4 animate-pulse rounded bg-surface-container" />
                <div className="h-3 w-1/3 animate-pulse rounded bg-surface-container" />
              </div>
            </div>
          ))}
        </div>
      )}

      {!loading && error && (
        <ErrorBanner
          message={error}
          onRetry={() => setReloadKey((prev) => prev + 1)}
        />
      )}

      {!loading && !error && filteredTeams.length === 0 && (
        <EmptyState
          icon={Shield}
          title="No teams found."
          description={
            hasSearch
              ? "Try a different franchise name or clear the search filter."
              : "No teams are currently available."
          }
          action={
            hasSearch ? (
              <Button variant="secondary" size="md" onClick={() => setSearch("")}>
                Clear search
              </Button>
            ) : null
          }
        />
      )}

      {!loading && !error && filteredTeams.length > 0 && (
        <TeamCardGrid teams={filteredTeams} />
      )}
    </div>
  );
}

export default Teams;
