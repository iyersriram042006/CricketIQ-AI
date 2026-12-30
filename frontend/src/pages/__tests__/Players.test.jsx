import { act, fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import api from "../../services/api";
import Players from "../Players";
import {
  PLAYERS_LIST_FIXTURE,
  createCancelError,
  createDeferred,
  createNetworkError,
} from "../../test/fixtures";
import { renderWithRouter } from "../../test/renderWithRouter";

function okPlayers(data = PLAYERS_LIST_FIXTURE, total = "809") {
  return { data, headers: { "x-total-count": total } };
}

describe("Players page", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("requests default skip=0, limit=50, sort=asc without q and reads X-Total-Count", async () => {
    const getSpy = vi.spyOn(api, "get").mockResolvedValue(okPlayers());

    renderWithRouter(<Players />, { route: "/players" });

    expect(await screen.findByText("V Kohli")).toBeInTheDocument();
    expect(screen.getByText("Total Players: 809")).toBeInTheDocument();
    expect(screen.getByText("Showing 1-2 of 809 players")).toBeInTheDocument();

    expect(getSpy).toHaveBeenCalledWith(
      "/players",
      expect.objectContaining({
        params: { skip: 0, limit: 50, sort: "asc" },
        signal: expect.any(AbortSignal),
      }),
    );
    expect(getSpy.mock.calls[0][1].params.q).toBeUndefined();
  });

  it("supports pagination, page-size resets, and sort toggle resetting to page 1", async () => {
    const user = userEvent.setup();
    const getSpy = vi.spyOn(api, "get").mockResolvedValue(okPlayers());

    renderWithRouter(<Players />, { route: "/players" });
    await screen.findByText("V Kohli");

    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(getSpy).toHaveBeenLastCalledWith(
      "/players",
      expect.objectContaining({
        params: { skip: 50, limit: 50, sort: "asc" },
      }),
    );

    await user.selectOptions(screen.getByRole("combobox"), "25");
    expect(getSpy).toHaveBeenLastCalledWith(
      "/players",
      expect.objectContaining({
        params: { skip: 0, limit: 25, sort: "asc" },
      }),
    );

    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(getSpy).toHaveBeenLastCalledWith(
      "/players",
      expect.objectContaining({
        params: { skip: 25, limit: 25, sort: "asc" },
      }),
    );

    await user.click(screen.getByRole("button", { name: "A → Z" }));
    expect(screen.getByRole("button", { name: "Z → A" })).toBeInTheDocument();
    expect(getSpy).toHaveBeenLastCalledWith(
      "/players",
      expect.objectContaining({
        params: { skip: 0, limit: 25, sort: "desc" },
      }),
    );
  });

  it("debounces search 300ms, omits whitespace-only q, and preserves literal %, _, \\", async () => {
    vi.useFakeTimers();
    const getSpy = vi.spyOn(api, "get").mockResolvedValue(okPlayers());

    renderWithRouter(<Players />, { route: "/players" });
    await act(async () => {
      await Promise.resolve();
    });

    const input = screen.getByPlaceholderText("Search player...");
    fireEvent.change(input, { target: { value: "   " } });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(300);
    });
    expect(getSpy.mock.calls.at(-1)[1].params.q).toBeUndefined();

    fireEvent.change(input, { target: { value: "a" } });
    fireEvent.change(input, { target: { value: "100%_\\" } });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(299);
    });
    expect(getSpy.mock.calls.at(-1)[1].params.q).toBeUndefined();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1);
    });
    expect(getSpy).toHaveBeenLastCalledWith(
      "/players",
      expect.objectContaining({
        params: { skip: 0, limit: 50, sort: "asc", q: "100%_\\" },
      }),
    );
    expect(input).toHaveAttribute("maxLength", "100");
  });

  it("ignores out-of-order responses even when mocked requests ignore cancellation", async () => {
    vi.useFakeTimers();
    const initial = createDeferred();
    const newer = createDeferred();
    let calls = 0;

    vi.spyOn(api, "get").mockImplementation(() => {
      calls += 1;
      return calls === 1 ? initial.promise : newer.promise;
    });

    renderWithRouter(<Players />, { route: "/players" });
    fireEvent.change(screen.getByPlaceholderText("Search player..."), {
      target: { value: "kohli" },
    });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(300);
    });

    await act(async () => {
      newer.resolve(
        okPlayers([{ player_id: "new1", player_name: "Newer Player" }], "1"),
      );
    });
    expect(screen.getByText("Newer Player")).toBeInTheDocument();

    await act(async () => {
      initial.resolve(
        okPlayers([{ player_id: "old1", player_name: "Stale Player" }], "1"),
      );
    });
    expect(screen.getByText("Newer Player")).toBeInTheDocument();
    expect(screen.queryByText("Stale Player")).not.toBeInTheDocument();
  });

  it("rejects missing/invalid X-Total-Count, malformed payloads, handles empty/retry, and silences cancels", async () => {
    const user = userEvent.setup();
    const getSpy = vi
      .spyOn(api, "get")
      .mockResolvedValueOnce({ data: PLAYERS_LIST_FIXTURE, headers: {} })
      .mockResolvedValueOnce({
        data: PLAYERS_LIST_FIXTURE,
        headers: { "x-total-count": "abc" },
      })
      .mockResolvedValueOnce(okPlayers([null], "1"))
      .mockRejectedValueOnce(createNetworkError())
      .mockResolvedValueOnce(okPlayers([], "0"));

    renderWithRouter(<Players />, { route: "/players" });
    expect(
      await screen.findByText(
        "Missing or invalid total count from server response.",
      ),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByText(
        "Missing or invalid total count from server response.",
      ),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByText("Unexpected response format while loading players."),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByText("Failed to load players. Please try again."),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("No players found.")).toBeInTheDocument();
    expect(screen.getByText("Total Players: 0")).toBeInTheDocument();
    expect(getSpy).toHaveBeenCalledTimes(5);

    // Unmount aborts in-flight request cleanly and cancel errors do not flash
    let capturedSignal;
    getSpy.mockImplementationOnce((_url, config) => {
      capturedSignal = config.signal;
      return Promise.reject(createCancelError());
    });
    const { unmount } = renderWithRouter(<Players />, { route: "/players" });
    unmount();
    expect(capturedSignal.aborted).toBe(true);
  });

  it.todo("known defect: uses generic error string and inline banner instead of getApiErrorMessage and ErrorBanner");
  it.todo("known defect: PlayerTable uses <tr onClick> instead of keyboard-accessible <Link>");
  it("uses standardized en-dash '–' for unknown total", async () => {
    vi.spyOn(api, "get").mockRejectedValueOnce(createNetworkError());
    renderWithRouter(<Players />, { route: "/players" });
    expect(await screen.findByText("Total Players: –")).toBeInTheDocument();
  });
});
