import { act, fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import api from "../../services/api";
import PlayerComparison from "../PlayerComparison";
import TeamComparison from "../TeamComparison";
import { computeBarPercent } from "../../utils/comparison";
import {
  PLAYER_COMPARISON_FIXTURE,
  TEAM_COMPARISON_FIXTURE,
  createAxiosError,
  createDeferred,
} from "../../test/fixtures";
import { renderWithRouter } from "../../test/renderWithRouter";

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

    const { unmount } = renderWithRouter(<PlayerComparison />, { route: "/compare" });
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

    const { unmount } = renderWithRouter(<TeamComparison />, { route: "/team-comparison" });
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

  it("TeamComparison replaces raw <img> with TeamBadge fallback, supports swap, and labels residual neutrally as Other Outcomes", async () => {
    const user = userEvent.setup();
    const compareCalls = [];

    vi.spyOn(api, "get").mockImplementation((url, config) => {
      if (url === "/teams/search") {
        const q = config.params.q.toLowerCase();
        if (q.includes("unk")) return Promise.resolve({ data: [{ team_name: "Unknown XI" }] });
        return Promise.resolve({ data: [{ team_name: "Royal Challengers Bengaluru" }] });
      }
      if (url === "/teams/compare") {
        compareCalls.push(config.params);
        return Promise.resolve({
          data: { matches: 10, team1_wins: 4, team2_wins: 4 },
        });
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });

    renderWithRouter(<TeamComparison />, { route: "/team-comparison" });
    const inputs = screen.getAllByPlaceholderText("Search team...");
    await user.type(inputs[0], "unk");
    await user.click(await screen.findByRole("option", { name: "Unknown XI" }));
    await user.type(inputs[1], "roy");
    await user.click(await screen.findByRole("option", { name: "Royal Challengers Bengaluru" }));

    // Swap updates both combobox labels without firing /teams/compare
    await user.click(screen.getByRole("button", { name: "Swap teams" }));
    expect(inputs[0]).toHaveValue("Royal Challengers Bengaluru");
    expect(inputs[1]).toHaveValue("Unknown XI");
    expect(compareCalls).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: "Compare" }));
    expect(compareCalls[0]).toEqual({
      team1: "Royal Challengers Bengaluru",
      team2: "Unknown XI",
    });

    // Unmapped team uses monogram fallback; known logo falls back cleanly on image error
    expect(await screen.findByRole("img", { name: "Unknown XI" })).toHaveTextContent("UX");
    const rcbLogo = screen.getByRole("img", { name: "Royal Challengers Bengaluru" });
    fireEvent.error(rcbLogo);
    expect(screen.getByRole("img", { name: "Royal Challengers Bengaluru" })).toHaveTextContent("RCB");

    // Canonical team profile links
    expect(screen.getByRole("link", { name: "Royal Challengers Bengaluru" })).toHaveAttribute(
      "href",
      "/teams/Royal%20Challengers%20Bengaluru",
    );
    expect(screen.getByRole("link", { name: "Unknown XI" })).toHaveAttribute(
      "href",
      "/teams/Unknown%20XI",
    );

    // Neutral residual label (never labeled exclusively as ties/draws/no-results)
    expect(screen.getByText("Other Outcomes: 2")).toBeInTheDocument();
    expect(
      screen.getByText(/endpoint does not distinguish ties and no-results/i),
    ).toBeInTheDocument();
  });

  it("PlayerComparison wraps table in ResponsiveTable, supports swap and same-player compare, links canonical IDs, and avoids NaN bars", async () => {
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    const user = userEvent.setup();
    const compareCalls = [];

    // Safe bar percentage helper checks (0, negative, null, NaN, Infinity, equal)
    expect(computeBarPercent(0, 0)).toBe(0);
    expect(computeBarPercent(null, 100)).toBe(0);
    expect(computeBarPercent(Number.NaN, 100)).toBe(0);
    expect(computeBarPercent(50, Number.POSITIVE_INFINITY)).toBe(0);
    expect(computeBarPercent(-10, 100)).toBe(0);
    expect(computeBarPercent(50, 50)).toBe(100);

    vi.spyOn(api, "get").mockImplementation((url, config) => {
      if (url === "/players/search") {
        const q = config.params.q.toLowerCase();
        if (q.includes("koh")) return Promise.resolve({ data: [{ player_id: "ba607b88", player_name: "V Kohli" }] });
        return Promise.resolve({ data: [{ player_id: "rg000001", player_name: "RG Sharma" }] });
      }
      if (url === "/player-comparison") {
        compareCalls.push(config.params);
        if (compareCalls.length === 1) {
          return Promise.resolve({ data: PLAYER_COMPARISON_FIXTURE });
        }
        return Promise.resolve({
          data: [PLAYER_COMPARISON_FIXTURE[0], PLAYER_COMPARISON_FIXTURE[0]],
        });
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });

    renderWithRouter(<PlayerComparison />, { route: "/compare" });
    const inputs = screen.getAllByPlaceholderText("Search player...");
    await user.type(inputs[0], "koh");
    await user.click(await screen.findByRole("option", { name: "V Kohli" }));
    await user.type(inputs[1], "roh");
    await user.click(await screen.findByRole("option", { name: "RG Sharma" }));

    // Swap reorders both display values and submitted params
    await user.click(screen.getByRole("button", { name: "Swap players" }));
    expect(inputs[0]).toHaveValue("RG Sharma");
    expect(inputs[1]).toHaveValue("V Kohli");
    expect(compareCalls).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: "Compare" }));
    expect(compareCalls[0]).toEqual({ player1: "rg000001", player2: "ba607b88" });

    const tableRegion = await screen.findByRole("region", {
      name: "Player comparison table",
    });
    expect(tableRegion).toHaveClass("overflow-x-auto");
    expect(within(tableRegion).getByRole("link", { name: "V Kohli" })).toHaveAttribute(
      "href",
      "/players/ba607b88",
    );
    expect(within(tableRegion).getByRole("link", { name: "RG Sharma" })).toHaveAttribute(
      "href",
      "/players/rg000001",
    );
    expect(within(tableRegion).getByText("9,336")).toBeInTheDocument();

    // Independent metric bars list rendered with no aggregate winner
    expect(screen.getByRole("list", { name: "Metric comparison bars" })).toBeInTheDocument();
    expect(screen.getByText(/No overall rating or winner is calculated/i)).toBeInTheDocument();

    // Same-player comparison renders both rows without duplicate React key warnings
    await user.clear(inputs[0]);
    await user.type(inputs[0], "koh");
    await user.click(await screen.findByRole("option", { name: "V Kohli" }));
    await user.click(screen.getByRole("button", { name: "Compare" }));
    expect(compareCalls[1]).toEqual({ player1: "ba607b88", player2: "ba607b88" });
    expect(await screen.findAllByRole("row")).toHaveLength(3);
    expect(errorSpy).not.toHaveBeenCalled();
  });

  it("guards TeamComparison against inconsistent outcome totals and cancels same-text pending searches on swap", async () => {
    const user = userEvent.setup();
    const pendingSearch = createDeferred();
    let searchCount = 0;

    vi.spyOn(api, "get").mockImplementation((url, config) => {
      if (url === "/teams/search") {
        searchCount += 1;
        if (searchCount === 1) {
          return Promise.resolve({ data: [{ team_name: "Mumbai Indians" }] });
        }
        if (config.params.q === "Mumbai Indians") {
          return pendingSearch.promise;
        }
        return Promise.resolve({ data: [{ team_name: "Chennai Super Kings" }] });
      }
      if (url === "/teams/compare") {
        return Promise.resolve({
          data: { matches: 5, team1_wins: 4, team2_wins: 4 },
        });
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });

    renderWithRouter(<TeamComparison />, { route: "/team-comparison" });
    const inputs = screen.getAllByPlaceholderText("Search team...");

    // Select Mumbai Indians in Team 2, type exact same text in Team 1, then Swap before search resolves
    await user.type(inputs[1], "mum");
    await user.click(await screen.findByRole("option", { name: "Mumbai Indians" }));
    await user.type(inputs[0], "Mumbai Indians");
    await act(async () => {
      await new Promise((r) => setTimeout(r, 350));
    });
    await user.click(screen.getByRole("button", { name: "Swap teams" }));
    await act(async () => {
      pendingSearch.resolve({ data: [{ team_name: "Stale Team" }] });
    });
    expect(screen.queryByRole("option", { name: "Stale Team" })).not.toBeInTheDocument();

    // Select CSK in Team 2 and submit inconsistent totals (4 + 4 > 5)
    await user.type(inputs[1], "che");
    await user.click(await screen.findByRole("option", { name: "Chennai Super Kings" }));
    await user.click(screen.getByRole("button", { name: "Compare" }));
    expect(
      await screen.findByText("Outcome distribution unavailable for inconsistent totals."),
    ).toBeInTheDocument();
  });
});
