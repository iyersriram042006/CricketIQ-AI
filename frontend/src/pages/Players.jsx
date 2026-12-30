import { useEffect, useState } from "react";
import axios from "axios";

import api, { parseTotalCount } from "../services/api";
import Pagination from "../components/Pagination";
import PlayerTable from "../components/PlayerTable";
import SearchBar from "../components/SearchBar";
import { MISSING_VALUE, formatNumber, isObjectArray } from "../utils/errors";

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
        if (!active || axios.isCancel(err) || err?.code === "ERR_CANCELED") {
          return;
        }
        setPlayers([]);
        setTotal(null);
        setError("Failed to load players. Please try again.");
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

  return (
    <div className="text-white">
      <h1 className="mb-2 text-5xl font-bold">Players</h1>

      <p className="mb-6 text-slate-400">
        Total Players: {total !== null ? formatNumber(total) : MISSING_VALUE}
      </p>

      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-center">
        <div className="flex-1">
          <SearchBar
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search player..."
            maxLength={MAX_SEARCH_LENGTH}
          />
        </div>

        <button
          type="button"
          onClick={handleToggleSort}
          className="rounded-lg bg-blue-600 px-5 py-3 font-semibold hover:bg-blue-700"
        >
          {ascending ? "A → Z" : "Z → A"}
        </button>
      </div>

      {loading && (
        <div className="rounded-xl border border-slate-700 bg-slate-800 p-6 text-slate-300">
          Loading players...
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

      {!loading && !error && players.length === 0 && (
        <div className="rounded-xl border border-slate-700 bg-slate-800 p-6 text-slate-300">
          No players found.
        </div>
      )}

      {!loading && !error && players.length > 0 && (
        <PlayerTable players={players} />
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