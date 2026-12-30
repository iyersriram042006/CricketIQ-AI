import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import axios from "axios";

import api, { parseTotalCount } from "../services/api";
import Pagination from "../components/Pagination";
import { MISSING_VALUE, formatNumber, isObjectArray } from "../utils/errors";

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

  const navigate = useNavigate();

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
              match.match_id !== undefined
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
        if (!active || axios.isCancel(err) || err?.code === "ERR_CANCELED") {
          return;
        }
        setMatches([]);
        setTotal(null);
        setError("Failed to load matches. Please try again.");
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

  return (
    <div className="text-white">

      <h1 className="mb-8 text-5xl font-bold">
        Matches
      </h1>

      <input
        type="text"
        placeholder="Search by team, venue or season..."
        value={search}
        maxLength={MAX_SEARCH_LENGTH}
        onChange={(e) => setSearch(e.target.value)}
        className="mb-8 w-full rounded-xl bg-slate-800 p-4 text-white outline-none"
      />

      <p className="mb-6 text-slate-400">
        Total Matches: {total !== null ? formatNumber(total) : MISSING_VALUE}
      </p>

      {loading && (
        <div className="rounded-xl border border-slate-700 bg-slate-800 p-6 text-slate-300">
          Loading matches...
        </div>
      )}

      {!loading && error && (
        <div className="rounded-xl border border-red-700 bg-red-950/60 p-6 text-red-200">
          <p className="mb-4">{error}</p>
          <button
            type="button"
            onClick={() => setReloadKey((prev) => prev + 1)}
            className="rounded-lg bg-blue-600 px-4 py-2 font-semibold text-white hover:bg-blue-700"
          >
            Retry
          </button>
        </div>
      )}

      {!loading && !error && matches.length === 0 && (
        <div className="rounded-xl border border-slate-700 bg-slate-800 p-6 text-slate-300">
          No matches found.
        </div>
      )}

      {!loading && !error && matches.length > 0 && (
        <div className="space-y-4">

          {matches.map((match) => (

            <div
              key={match.match_id}
              onClick={() => navigate(`/matches/${match.match_id}`)}
              className="cursor-pointer rounded-xl bg-slate-800 p-6 transition hover:bg-slate-700"
            >

              <h2 className="text-2xl font-bold">
                {match.team_1} vs {match.team_2}
              </h2>

              <p className="mt-2 text-slate-300">
                <strong>Season:</strong> {match.season ?? "–"}
              </p>

              <p className="text-slate-300">
                <strong>Venue:</strong> {match.venue ?? "–"}
              </p>

              <p className="text-slate-300">
                <strong>Winner:</strong> {match.match_winner ?? "–"}
              </p>

            </div>

          ))}

        </div>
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