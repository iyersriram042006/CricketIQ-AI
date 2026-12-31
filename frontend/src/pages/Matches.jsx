import { useEffect, useState } from "react";
import { CalendarDays } from "lucide-react";

import api, { parseTotalCount } from "../services/api";
import ErrorBanner from "../components/ErrorBanner";
import Pagination from "../components/Pagination";
import SearchBar from "../components/SearchBar";
import MatchCardGrid from "../components/matches/MatchCardGrid";
import { Button, Card, EmptyState, PageHeader } from "../components/ui";
import {
  MISSING_VALUE,
  formatNumber,
  getApiErrorMessage,
  isCanceledError,
  isObjectArray,
} from "../utils/errors";

const MAX_SEARCH_LENGTH = 100;
const DEFAULT_PAGE_SIZE = 50;

function Matches() {
  const [matches, setMatches] = useState([]);
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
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
      setMatches([]);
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
    };

    if (hasSearch) {
      params.q = debouncedSearch;
    }

    api
      .get("/matches", { params, signal: controller.signal })
      .then((res) => {
        if (!active) return;

        if (
          !isObjectArray(res.data) ||
          !res.data.every(
            (match) =>
              match.match_id !== null &&
              match.match_id !== undefined,
          )
        ) {
          setMatches([]);
          setTotal(null);
          setError("Unexpected response format while loading matches.");
          return;
        }

        const totalCount = parseTotalCount(res.headers);
        if (totalCount === null) {
          setMatches([]);
          setTotal(null);
          setError("Missing or invalid total count from server response.");
          return;
        }

        setMatches(res.data);
        setTotal(totalCount);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) {
          return;
        }
        setMatches([]);
        setTotal(null);
        setError(getApiErrorMessage(err, "Matches"));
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
  }, [debouncedSearch, page, pageSize, reloadKey]);

  const handlePageSizeChange = (nextSize) => {
    setPageSize(nextSize);
    setPage(1);
  };

  const hasSearch = search.trim().length > 0;

  return (
    <div className="flex min-w-0 flex-col gap-6">
      <Card as="section" padding="lg">
        <PageHeader
          eyebrow="Historical Match Archive"
          title="Matches"
          description="Browse recorded IPL fixtures by team, venue, or season. Select any match card to open its full scorecard."
          actions={
            <div className="rounded-lg border border-border-subtle bg-surface-low px-4 py-3 sm:text-right">
              <p className="font-mono text-sm font-semibold tabular-nums text-on-surface sm:text-base">
                Total Matches: {total !== null ? formatNumber(total) : MISSING_VALUE}
              </p>
            </div>
          }
        />
      </Card>

      <Card padding="sm">
        <SearchBar
          value={search}
          maxLength={MAX_SEARCH_LENGTH}
          onChange={(e) => setSearch(e.target.value)}
          onClear={() => setSearch("")}
          placeholder="Search by team, venue or season..."
          ariaLabel="Search by team, venue or season"
        />
      </Card>

      {loading && (
        <div
          role="status"
          aria-busy="true"
          aria-live="polite"
          className="grid grid-cols-1 gap-4 lg:grid-cols-2"
        >
          <span className="sr-only">Loading matches...</span>
          {Array.from({ length: 6 }).map((_, idx) => (
            <div
              key={idx}
              aria-hidden="true"
              className="flex flex-col gap-4 rounded-lg border border-border-subtle bg-surface-low p-5"
            >
              <div className="flex items-center gap-2">
                <div className="h-4 w-24 animate-pulse rounded bg-surface-container" />
                <div className="h-5 w-20 animate-pulse rounded-full bg-surface-container" />
              </div>
              <div className="flex items-center gap-3">
                <div className="h-8 w-8 shrink-0 animate-pulse rounded-md bg-surface-container" />
                <div className="h-8 w-8 shrink-0 animate-pulse rounded-md bg-surface-container" />
                <div className="h-5 w-2/3 animate-pulse rounded bg-surface-container" />
              </div>
              <div className="space-y-2 border-t border-border-subtle pt-3">
                <div className="h-4 w-3/4 animate-pulse rounded bg-surface-container" />
                <div className="h-4 w-1/2 animate-pulse rounded bg-surface-container" />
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

      {!loading && !error && matches.length === 0 && (
        <EmptyState
          icon={CalendarDays}
          title="No matches found."
          description={
            hasSearch
              ? "Try a different team, venue, or season, or clear the search filter."
              : "No matches are currently available."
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

      {!loading && !error && matches.length > 0 && (
        <MatchCardGrid matches={matches} />
      )}

      {!error && total !== null && (
        <Pagination
          page={page}
          pageSize={pageSize}
          total={total}
          itemCount={matches.length}
          itemLabel="matches"
          onPageChange={setPage}
          onPageSizeChange={handlePageSizeChange}
          disabled={loading}
        />
      )}
    </div>
  );
}

export default Matches;
