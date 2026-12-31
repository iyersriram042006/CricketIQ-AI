import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import api from "../../services/api";
import MatchScorecard from "../MatchScorecard";
import {
  SCORECARD_SUPER_OVER_FIXTURE,
  createAxiosError,
} from "../../test/fixtures";
import { renderWithRouter } from "../../test/renderWithRouter";

function renderScorecard(matchId = "1082625") {
  return renderWithRouter(<MatchScorecard />, {
    route: `/matches/${matchId}`,
    path: "/matches/:matchId",
  });
}

describe("MatchScorecard page", () => {
  it("renders regular and Super Over innings, nullable player IDs, duplicate bowlers, and 0 values without key warnings", async () => {
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    vi.spyOn(api, "get").mockResolvedValue({
      data: SCORECARD_SUPER_OVER_FIXTURE,
    });

    renderScorecard("1082625");

    expect(
      await screen.findByText("Gujarat Lions vs Mumbai Indians"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Mumbai Indians (Super Over)"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Gujarat Lions (Super Over)"),
    ).toBeInTheDocument();
    expect(screen.getByText("153/9 (20.0 overs)")).toBeInTheDocument();
    expect(screen.getByText("11/2 (1.0 overs)")).toBeInTheDocument();
    expect(screen.getByText("6/0 (1.0 overs)")).toBeInTheDocument();

    expect(screen.getAllByText("Ishan Kishan")).toHaveLength(2);
    expect(screen.getAllByText("JJ Bumrah")).toHaveLength(2);
    expect(screen.getAllByText("0").length).toBeGreaterThanOrEqual(2);
    expect(errorSpy).not.toHaveBeenCalled();
  });

  it("handles empty innings/batting/wickets cleanly", async () => {
    vi.spyOn(api, "get").mockResolvedValueOnce({
      data: {
        match: {
          ...SCORECARD_SUPER_OVER_FIXTURE.match,
          venue: null,
          match_winner: null,
        },
        innings: [],
        batting: [],
        wickets: [],
      },
    });

    const { unmount } = renderScorecard("999");
    expect(
      await screen.findByText("No innings data available for this match."),
    ).toBeInTheDocument();
    expect(screen.getAllByText("–").length).toBeGreaterThanOrEqual(2);
    unmount();

    vi.spyOn(api, "get").mockResolvedValueOnce({
      data: {
        match: SCORECARD_SUPER_OVER_FIXTURE.match,
        innings: [SCORECARD_SUPER_OVER_FIXTURE.innings[0]],
        batting: [],
        wickets: [],
      },
    });
    renderScorecard("999");
    expect(
      await screen.findByText("No batting records available."),
    ).toBeInTheDocument();
    expect(screen.getByText("No wickets fell.")).toBeInTheDocument();
  });

  it("rejects malformed payloads and handles 404/retry recovery", async () => {
    const user = userEvent.setup();
    const getSpy = vi
      .spyOn(api, "get")
      .mockResolvedValueOnce({ data: { match: null, innings: [], batting: [], wickets: [] } })
      .mockResolvedValueOnce({
        data: { ...SCORECARD_SUPER_OVER_FIXTURE, batting: [null] },
      })
      .mockRejectedValueOnce(createAxiosError(404))
      .mockResolvedValueOnce({ data: SCORECARD_SUPER_OVER_FIXTURE });

    renderScorecard("1082625");
    expect(
      await screen.findByText("Unable to load data. Please try again."),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByText("Unable to load data. Please try again."),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Match not found.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByText("Gujarat Lions vs Mumbai Indians"),
    ).toBeInTheDocument();
    expect(getSpy).toHaveBeenCalledTimes(4);
  });

  it("wraps batting and wickets tables in ResponsiveTable with overflow-x-auto", async () => {
    vi.spyOn(api, "get").mockResolvedValue({
      data: SCORECARD_SUPER_OVER_FIXTURE,
    });

    renderScorecard("1082625");
    expect(
      await screen.findByRole("region", {
        name: "Batting scorecard for Innings 1 Gujarat Lions",
      }),
    ).toHaveClass("overflow-x-auto");
    expect(
      screen.getByRole("region", {
        name: "Wickets for Innings 1 Gujarat Lions",
      }),
    ).toHaveClass("overflow-x-auto");
    expect(
      screen.getByRole("region", {
        name: "Batting scorecard for Innings 3 Mumbai Indians (Super Over)",
      }),
    ).toHaveClass("overflow-x-auto");
  });

  it("applies explicit header alignment classes for Runs, Balls, Bowler, and Dismissal", async () => {
    vi.spyOn(api, "get").mockResolvedValue({
      data: SCORECARD_SUPER_OVER_FIXTURE,
    });

    renderScorecard("1082625");
    await screen.findByText("Gujarat Lions vs Mumbai Indians");

    for (const header of screen.getAllByRole("columnheader", { name: "Batter" })) {
      expect(header).toHaveClass("text-left");
    }
    for (const header of screen.getAllByRole("columnheader", { name: "Runs" })) {
      expect(header).toHaveClass("text-right");
    }
    for (const header of screen.getAllByRole("columnheader", { name: "Balls" })) {
      expect(header).toHaveClass("text-right");
    }
    for (const header of screen.getAllByRole("columnheader", { name: "Batter Out" })) {
      expect(header).toHaveClass("text-left");
    }
    for (const header of screen.getAllByRole("columnheader", { name: "Bowler" })) {
      expect(header).toHaveClass("text-left");
    }
    for (const header of screen.getAllByRole("columnheader", { name: "Dismissal" })) {
      expect(header).toHaveClass("text-left");
    }
  });

  it("URL-encodes matchId, formats match_date without timezone shift, links only canonical player IDs, and aborts on unmount", async () => {
    const rawId = "1082625/extra?foo=bar";
    const signals = [];
    const getSpy = vi.spyOn(api, "get").mockImplementation((_url, config) => {
      signals.push(config.signal);
      return Promise.resolve({ data: SCORECARD_SUPER_OVER_FIXTURE });
    });

    const { unmount } = renderWithRouter(<MatchScorecard />, {
      route: `/matches/${encodeURIComponent(rawId)}`,
      path: "/matches/:matchId",
    });

    expect(
      await screen.findByText("Gujarat Lions vs Mumbai Indians"),
    ).toBeInTheDocument();
    expect(getSpy).toHaveBeenCalledWith(
      `/matches/${encodeURIComponent(rawId)}/scorecard`,
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    );
    expect(screen.getByText("29 Apr 2017")).toBeInTheDocument();
    expect(screen.getByText("Saurashtra Cricket Association Stadium")).toBeInTheDocument();
    expect(screen.getByText("Rajkot")).toBeInTheDocument();
    expect(screen.getByText("Gujarat Lions (bat)")).toBeInTheDocument();

    // Canonical IDs become player links; null IDs remain plain text
    expect(screen.getAllByRole("link", { name: "RG Sharma" })[0]).toHaveAttribute(
      "href",
      "/players/rg000001",
    );
    expect(screen.getAllByRole("link", { name: "JJ Bumrah" })[0]).toHaveAttribute(
      "href",
      "/players/jj000001",
    );
    expect(screen.queryByRole("link", { name: "Ishan Kishan" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Harbhajan Singh" })).not.toBeInTheDocument();

    unmount();
    expect(signals[0].aborted).toBe(true);
  });

  it("preserves cricket overs notation, multiple Super Overs, and non-dismissal wicket labels", async () => {
    vi.spyOn(api, "get").mockResolvedValue({
      data: {
        ...SCORECARD_SUPER_OVER_FIXTURE,
        innings: [
          {
            batting_team: "Gujarat Lions",
            innings_number: 1,
            runs: 153,
            overs: "19.5",
            wickets: 9,
            super_over: false,
          },
          {
            batting_team: "Mumbai Indians",
            innings_number: 2,
            runs: 153,
            overs: "20.0",
            wickets: 10,
            super_over: false,
          },
          {
            batting_team: "Mumbai Indians",
            innings_number: 3,
            runs: 11,
            overs: "1.0",
            wickets: 2,
            super_over: true,
          },
          {
            batting_team: "Gujarat Lions",
            innings_number: 4,
            runs: 11,
            overs: "1.0",
            wickets: 1,
            super_over: true,
          },
          {
            batting_team: "Gujarat Lions",
            innings_number: 5,
            runs: 12,
            overs: "1.0",
            wickets: 0,
            super_over: true,
          },
          {
            batting_team: "Mumbai Indians",
            innings_number: 6,
            runs: 15,
            overs: "0.5",
            wickets: 0,
            super_over: true,
          },
        ],
        wickets: [
          {
            innings_number: 1,
            batter_out_id: null,
            batter_out: "Test Batter",
            bowler_id: null,
            bowler: "Test Bowler",
            kind_of_wicket: "retired hurt",
          },
        ],
      },
    });

    renderScorecard("9999");
    expect(await screen.findByText("153/9 (19.5 overs)")).toBeInTheDocument();
    expect(screen.getByText("15/0 (0.5 overs)")).toBeInTheDocument();
    expect(screen.getAllByText("Innings 5")).toHaveLength(2);
    expect(screen.getAllByText("Innings 6")).toHaveLength(2);
    expect(screen.getByText(/retired hurt/)).toBeInTheDocument();
    expect(screen.getByText(/not counted as a dismissal/)).toBeInTheDocument();
  });
});
