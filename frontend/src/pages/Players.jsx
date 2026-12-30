import { useEffect, useState } from "react";
import { ArrowDownZA, ArrowUpAZ, Users } from "lucide-react";

import api, { parseTotalCount } from "../services/api";
import ErrorBanner from "../components/ErrorBanner";
import Pagination from "../components/Pagination";
import SearchBar from "../components/SearchBar";
import PlayerCardGrid from "../components/players/PlayerCardGrid";
import {
  Button,
  Card,
  EmptyState,
} from "../components/ui";
import {
  MISSING_VALUE,
  formatNumber,
  getApiErrorMessage,
  isCanceledError,
  isObjectArray,
} from "../utils/errors";

const MAX_SEARCH_LENGTH = 100;
const DEFAULT_PAGE_SIZE = 50;

function Players() {
  const [players, setPlayers] = useState([]);
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [ascending, setAscending] = useState(true);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  const [total, setTotal] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (search === debouncedSearch) {
      return undefined;
    }

    const timeout = setTimeout(() => {
      setDebouncedSearch(search);
      setPage(1);
    }, 300);

    return () => clearTimeout(timeout);
  }, [search, debouncedSearch]);

  useEffect(() => {
    const hasSearch = debouncedSearch.trim().length > 0;
    if (hasSearch && debouncedSearch.length > MAX_SEARCH_LENGTH) {
      setPlayers([]);
      setTotal(null);
      setLoading(false);
      setError(`Search query must be ${MAX_SEARCH_LENGTH} characters or fewer.`);
      return undefined;
    }

    const controller = new AbortController();
    let active = true;

    setLoading(true);
    setError(null);

    const params = {
      skip: (page - 1) * pageSize,
      limit: pageSize,
      sort: ascending ? "asc" : "desc",
    };

    if (hasSearch) {
      params.q = debouncedSearch;
    }

    api
      .get("/players", { params, signal: controller.signal })
      .then((response) => {
        if (!active) return;

        if (
          !isObjectArray(response.data) ||
          !response.data.every(
            (player) =>
              player.player_id !== null &&
              player.player_id !== undefined &&
              player.player_id !== "" &&
              typeof player.player_name === "string"
          )
        ) {
          setPlayers([]);
          setTotal(null);
          setError("Unexpected response format while loading players.");
          return;
        }

        const totalCount = parseTotalCount(response.headers);
        if (totalCount === null) {
          setPlayers([]);
          setTotal(null);
          setError("Missing or invalid total count from server response.");
          return;
        }

        setPlayers(response.data);
        setTotal(totalCount);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) {
          return;
        }
        setPlayers([]);
        setTotal(null);
        setError(getApiErrorMessage(err, "Players"));
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [debouncedSearch, ascending, page, pageSize, reloadKey]);

  const handleToggleSort = () => {
    setAscending((prev) => !prev);
    setPage(1);
  };

  const handlePageSizeChange = (nextSize) => {
    setPageSize(nextSize);
    setPage(1);
  };

  const handleClearSearch = () => {
    setSearch("");
  };

  const hasActiveSearch = debouncedSearch.trim().length > 0;
  const totalPages = total !== null ? Math.max(1, Math.ceil(total / pageSize)) : null;

  return (
    <div className="flex min-w-0 flex-col gap-6">
      <Card as="section" padding="lg" className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wider text-primary">
            Historical Player Index
          </p>
          <h1 className="mt-1 font-display text-3xl font-extrabold tracking-tight text-on-surface sm:text-4xl">
            Players
          </h1>
          <p className="mt-1.5 max-w-2xl text-sm text-on-surface-variant sm:text-base">
            Browse the player directory. Search by name or sort alphabetically to open any player profile.
          </p>
        </div>

        <div className="shrink-0 rounded-lg border border-border-subtle bg-surface-low px-4 py-3 sm:text-right">
          <p className="font-mono text-sm font-semibold tabular-nums text-on-surface sm:text-base">
            Total Players: {total !== null ? formatNumber(total) : MISSING_VALUE}
          </p>
          {totalPages !== null && !error && (
            <p className="mt-0.5 text-xs text-muted tabular-nums">
              Page {formatNumber(page)} of {formatNumber(totalPages)}
            </p>
          )}
        </div>
      </Card>

      <Card padding="sm" className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0 flex-1">
          <SearchBar
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onClear={handleClearSearch}
            placeholder="Search player..."
            maxLength={MAX_SEARCH_LENGTH}
            ariaLabel="Search player"
          />
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <Button
            type="button"
            variant="primary"
            size="md"
            onClick={handleToggleSort}
            title={ascending ? "Sorting ascending (A to Z). Click for Z to A." : "Sorting descending (Z to A). Click for A to Z."}
            className="w-full sm:w-auto"
          >
            {ascending ? (
              <ArrowUpAZ size={16} aria-hidden="true" />
            ) : (
              <ArrowDownZA size={16} aria-hidden="true" />
            )}
            <span>{ascending ? "A → Z" : "Z → A"}</span>
          </Button>
        </div>
      </Card>

      {loading && (
        <div
          role="status"
          aria-busy="true"
          aria-live="polite"
          className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4"
        >
          <span className="sr-only">Loading players...</span>
          {Array.from({ length: 12 }).map((_, idx) => (
            <div
              key={idx}
              aria-hidden="true"
              className="flex min-h-[68px] items-center gap-3 rounded-lg border border-border-subtle bg-surface-low px-4 py-3"
            >
              <div className="h-10 w-10 shrink-0 animate-pulse rounded-full bg-surface-container" />
              <div className="min-w-0 flex-1 space-y-2">
                <div className="h-4 w-3/4 animate-pulse rounded bg-surface-container" />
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

      {!loading && !error && players.length === 0 && (
        <EmptyState
          icon={Users}
          title="No players found."
          description={
            hasActiveSearch
              ? "Try a different name or clear the search filter."
              : "No players are currently available."
          }
          action={
            hasActiveSearch ? (
              <Button variant="secondary" size="md" onClick={handleClearSearch}>
                Clear search
              </Button>
            ) : null
          }
        />
      )}

      {!loading && !error && players.length > 0 && (
        <PlayerCardGrid players={players} />
      )}

      {!error && total !== null && (
        <Pagination
          page={page}
          pageSize={pageSize}
          total={total}
          itemCount={players.length}
          itemLabel="players"
          onPageChange={setPage}
          onPageSizeChange={handlePageSizeChange}
          disabled={loading}
        />
      )}
    </div>
  );
}

export default Players;
