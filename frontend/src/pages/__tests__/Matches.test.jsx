import { act, fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import api from "../../services/api";
import Matches from "../Matches";
import {
  MATCHES_LIST_FIXTURE,
  createCancelError,
  createDeferred,
  createNetworkError,
} from "../../test/fixtures";
import { renderWithRouter } from "../../test/renderWithRouter";

function okMatches(data = MATCHES_LIST_FIXTURE, total = "1243") {
  return { data, headers: { "x-total-count": total } };
}

describe("Matches page", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("loads default skip=0, limit=50 without q, renders nullable venue safely, and paginates", async () => {
    const user = userEvent.setup();
    const getSpy = vi.spyOn(api, "get").mockResolvedValue(okMatches());

    renderWithRouter(<Matches />, { route: "/matches" });

    expect(
      await screen.findByText(
        "Royal Challengers Bangalore vs Kolkata Knight Riders",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("Total Matches: 1,243")).toBeInTheDocument();
    expect(screen.getByText("Showing 1-2 of 1,243 matches")).toBeInTheDocument();
    // Nullable venue/winner rendered safely as en-dash
    expect(screen.getAllByText("–").length).toBeGreaterThanOrEqual(2);

    expect(getSpy).toHaveBeenCalledWith(
      "/matches",
      expect.objectContaining({
        params: { skip: 0, limit: 50 },
        signal: expect.any(AbortSignal),
      }),
    );

    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(getSpy).toHaveBeenLastCalledWith(
      "/matches",
      expect.objectContaining({ params: { skip: 50, limit: 50 } }),
    );

    await user.selectOptions(screen.getByRole("combobox"), "100");
    expect(getSpy).toHaveBeenLastCalledWith(
      "/matches",
      expect.objectContaining({ params: { skip: 0, limit: 100 } }),
    );
  });

  it("debounces search 300ms, omits whitespace-only q, and preserves literal %, _, \\", async () => {
    vi.useFakeTimers();
    const getSpy = vi.spyOn(api, "get").mockResolvedValue(okMatches());

    renderWithRouter(<Matches />, { route: "/matches" });
    await act(async () => {
      await Promise.resolve();
    });

    const input = screen.getByPlaceholderText(
      "Search by team, venue or season...",
    );
    fireEvent.change(input, { target: { value: "  " } });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(300);
    });
    expect(getSpy.mock.calls.at(-1)[1].params.q).toBeUndefined();

    fireEvent.change(input, { target: { value: "2024%_\\" } });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(300);
    });
    expect(getSpy).toHaveBeenLastCalledWith(
      "/matches",
      expect.objectContaining({
        params: { skip: 0, limit: 50, q: "2024%_\\" },
      }),
    );
    expect(input).toHaveAttribute("maxLength", "100");
  });

  it("ignores out-of-order responses even when mock ignores cancellation", async () => {
    vi.useFakeTimers();
    const first = createDeferred();
    const second = createDeferred();
    let calls = 0;

    vi.spyOn(api, "get").mockImplementation(() => {
      calls += 1;
      return calls === 1 ? first.promise : second.promise;
    });

    renderWithRouter(<Matches />, { route: "/matches" });
    fireEvent.change(
      screen.getByPlaceholderText("Search by team, venue or season..."),
      { target: { value: "chennai" } },
    );
    await act(async () => {
      await vi.advanceTimersByTimeAsync(300);
    });

    await act(async () => {
      second.resolve(
        okMatches(
          [
            {
              ...MATCHES_LIST_FIXTURE[0],
              match_id: 2,
              team_1: "New Team A",
              team_2: "New Team B",
            },
          ],
          "1",
        ),
      );
    });
    expect(screen.getByText("New Team A vs New Team B")).toBeInTheDocument();

    await act(async () => {
      first.resolve(
        okMatches(
          [
            {
              ...MATCHES_LIST_FIXTURE[0],
              match_id: 1,
              team_1: "Stale Team A",
              team_2: "Stale Team B",
            },
          ],
          "1",
        ),
      );
    });
    expect(screen.getByText("New Team A vs New Team B")).toBeInTheDocument();
    expect(
      screen.queryByText("Stale Team A vs Stale Team B"),
    ).not.toBeInTheDocument();
  });

  it("fails explicitly on missing X-Total-Count, malformed items, handles retry, empty, and unmount abort", async () => {
    const user = userEvent.setup();
    const getSpy = vi
      .spyOn(api, "get")
      .mockResolvedValueOnce({ data: MATCHES_LIST_FIXTURE, headers: {} })
      .mockResolvedValueOnce(okMatches([{ match_id: null }], "1"))
      .mockRejectedValueOnce(createNetworkError())
      .mockResolvedValueOnce(okMatches([], "0"));

    renderWithRouter(<Matches />, { route: "/matches" });
    expect(
      await screen.findByText(
        "Missing or invalid total count from server response.",
      ),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByText("Unexpected response format while loading matches."),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByText("Failed to load matches. Please try again."),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("No matches found.")).toBeInTheDocument();
    expect(getSpy).toHaveBeenCalledTimes(4);

    let capturedSignal;
    getSpy.mockImplementationOnce((_url, config) => {
      capturedSignal = config.signal;
      return Promise.reject(createCancelError());
    });
    const { unmount } = renderWithRouter(<Matches />, { route: "/matches" });
    unmount();
    expect(capturedSignal.aborted).toBe(true);
  });

  it.todo("known defect: search input sets outline-none with no replacement focus ring");
  it.todo("known defect: match cards use <div onClick> instead of keyboard-accessible <Link>");
  it.todo("known defect: uses generic error string and inline banner instead of getApiErrorMessage and ErrorBanner");
  it("uses standardized en-dash '–' for unknown total", async () => {
    vi.spyOn(api, "get").mockRejectedValueOnce(createNetworkError());
    renderWithRouter(<Matches />, { route: "/matches" });
    expect(await screen.findByText("Total Matches: –")).toBeInTheDocument();
  });
});
