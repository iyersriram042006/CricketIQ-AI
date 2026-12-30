import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import api from "../../services/api";
import PlayerComparison from "../PlayerComparison";
import TeamComparison from "../TeamComparison";
import {
  PLAYER_COMPARISON_FIXTURE,
  TEAM_COMPARISON_FIXTURE,
  createAxiosError,
  createDeferred,
} from "../../test/fixtures";

describe("Comparison pages", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("PlayerComparison preserves order, clears stale results on failure, retries exact last params, disables concurrent clicks, and aborts on unmount", async () => {
    const user = userEvent.setup();
    const compareCalls = [];
    const pendingSignals = [];
    const pendingCompare = createDeferred();

    vi.spyOn(api, "get").mockImplementation((url, config) => {
      if (url === "/players/search") {
        const q = config.params.q.toLowerCase();
        if (q.includes("koh")) {
          return Promise.resolve({
            data: [{ player_id: "ba607b88", player_name: "V Kohli" }],
          });
        }
        if (q.includes("roh")) {
          return Promise.resolve({
            data: [{ player_id: "rg000001", player_name: "RG Sharma" }],
          });
        }
        return Promise.resolve({
          data: [{ player_id: "ms000001", player_name: "MS Dhoni" }],
        });
      }
      if (url === "/player-comparison") {
        compareCalls.push(config.params);
        pendingSignals.push(config.signal);
        if (compareCalls.length === 1) {
          return Promise.resolve({ data: PLAYER_COMPARISON_FIXTURE });
        }
        if (compareCalls.length === 2) {
          return Promise.reject(createAxiosError(503));
        }
        if (compareCalls.length === 3) {
          return Promise.resolve({ data: [PLAYER_COMPARISON_FIXTURE[1]] });
        }
        return pendingCompare.promise;
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });

    const { unmount } = render(<PlayerComparison />);
    const inputs = screen.getAllByPlaceholderText("Search player...");
    await user.type(inputs[0], "koh");
    await user.click(await screen.findByRole("option", { name: "V Kohli" }));
    await user.type(inputs[1], "roh");
    await user.click(await screen.findByRole("option", { name: "RG Sharma" }));

    await user.click(screen.getByRole("button", { name: "Compare" }));
    const rows = await screen.findAllByRole("row");
    expect(rows[1]).toHaveTextContent("V Kohli");
    expect(rows[2]).toHaveTextContent("RG Sharma");
    // Preserves 0 and null -> '–'
    expect(rows[2]).toHaveTextContent("0");
    expect(rows[2]).toHaveTextContent("–");

    // Failing compare clears stale table
    await user.click(screen.getByRole("button", { name: "Compare" }));
    expect(
      await screen.findByText(
        "Service temporarily unavailable. Please try again shortly.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();

    // Edit input selection clears parent player2 (disables Compare), then re-select MS Dhoni, then Retry -> MUST replay exact previous params
    await user.clear(inputs[1]);
    expect(screen.getByRole("button", { name: "Compare" })).toBeDisabled();
    await user.type(inputs[1], "dho");
    await user.click(await screen.findByRole("option", { name: "MS Dhoni" }));
    expect(screen.getByRole("button", { name: "Compare" })).toBeEnabled();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(compareCalls[2]).toEqual({
      player1: "ba607b88",
      player2: "rg000001",
    });
    expect(await screen.findByText("RG Sharma")).toBeInTheDocument();

    // Pending compare disables button and aborts cleanly on unmount (late resolution ignored)
    await user.click(screen.getByRole("button", { name: "Compare" }));
    expect(screen.getByRole("button", { name: "Comparing..." })).toBeDisabled();
    expect(pendingSignals[3].aborted).toBe(false);
    unmount();
    expect(pendingSignals[3].aborted).toBe(true);

    await act(async () => {
      pendingCompare.resolve({ data: PLAYER_COMPARISON_FIXTURE });
    });
  });

  it("TeamComparison preserves label consistency, clears stale results, retries exact last params, preserves zeros, and aborts on unmount", async () => {
    const user = userEvent.setup();
    const compareCalls = [];
    const signals = [];
    const pending = createDeferred();

    vi.spyOn(api, "get").mockImplementation((url, config) => {
      if (url === "/teams/search") {
        const q = config.params.q.toLowerCase();
        if (q.includes("roy")) {
          return Promise.resolve({
            data: [{ team_name: "Royal Challengers Bengaluru" }],
          });
        }
        if (q.includes("mum")) {
          return Promise.resolve({ data: [{ team_name: "Mumbai Indians" }] });
        }
        return Promise.resolve({ data: [{ team_name: "Chennai Super Kings" }] });
      }
      if (url === "/teams/compare") {
        compareCalls.push(config.params);
        signals.push(config.signal);
        if (compareCalls.length === 1) {
          return Promise.resolve({ data: TEAM_COMPARISON_FIXTURE });
        }
        if (compareCalls.length === 2) {
          return Promise.reject(createAxiosError(500));
        }
        if (compareCalls.length === 3) {
          return Promise.resolve({
            data: { matches: 0, team1_wins: 0, team2_wins: 0 },
          });
        }
        if (compareCalls.length === 4) {
          return Promise.resolve({ data: [null] });
        }
        return pending.promise;
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });

    const { unmount } = render(<TeamComparison />);
    const inputs = screen.getAllByPlaceholderText("Search team...");
    await user.type(inputs[0], "roy");
    await user.click(
      await screen.findByRole("option", { name: "Royal Challengers Bengaluru" }),
    );
    await user.type(inputs[1], "mum");
    await user.click(
      await screen.findByRole("option", { name: "Mumbai Indians" }),
    );

    await user.click(screen.getByRole("button", { name: "Compare" }));
    expect(await screen.findByText("Head to Head")).toBeInTheDocument();
    expect(
      screen.getByText("Royal Challengers Bengaluru Wins"),
    ).toBeInTheDocument();
    expect(screen.getByText("Mumbai Indians Wins")).toBeInTheDocument();
    expect(screen.getByText("36")).toBeInTheDocument();

    // Fail next compare -> stale result cleared
    await user.click(screen.getByRole("button", { name: "Compare" }));
    expect(
      await screen.findByText("Unable to load data. Please try again."),
    ).toBeInTheDocument();
    expect(screen.queryByText("Head to Head")).not.toBeInTheDocument();

    // Edit team2 clears parent team2 (disables Compare), re-select CSK, click Retry -> MUST replay RCB vs MI and label RCB vs MI
    await user.clear(inputs[1]);
    expect(screen.getByRole("button", { name: "Compare" })).toBeDisabled();
    await user.type(inputs[1], "che");
    await user.click(
      await screen.findByRole("option", { name: "Chennai Super Kings" }),
    );
    expect(screen.getByRole("button", { name: "Compare" })).toBeEnabled();
    await user.click(screen.getByRole("button", { name: "Retry" }));

    expect(compareCalls[2]).toEqual({
      team1: "Royal Challengers Bengaluru",
      team2: "Mumbai Indians",
    });
    expect(await screen.findByText("Mumbai Indians Wins")).toBeInTheDocument();
    expect(screen.queryByText("Chennai Super Kings Wins")).not.toBeInTheDocument();
    expect(screen.getAllByText("0")).toHaveLength(3);

    // Malformed object rejected
    await user.click(screen.getByRole("button", { name: "Compare" }));
    expect(
      await screen.findByText("Unable to load data. Please try again."),
    ).toBeInTheDocument();
    expect(compareCalls[3]).toEqual({
      team1: "Royal Challengers Bengaluru",
      team2: "Chennai Super Kings",
    });

    // Pending compare disables button and aborts on unmount
    await user.click(screen.getByRole("button", { name: "Compare" }));
    expect(screen.getByRole("button", { name: "Comparing..." })).toBeDisabled();
    expect(signals[4].aborted).toBe(false);
    unmount();
    expect(signals[4].aborted).toBe(true);
    await act(async () => {
      pending.resolve({ data: TEAM_COMPARISON_FIXTURE });
    });
  });

  it.todo("known defect: TeamComparison renders raw <img> without fallback for unmapped teams");
  it.todo("known defect: PlayerComparison table lacks overflow-x-auto wrapper");
});
