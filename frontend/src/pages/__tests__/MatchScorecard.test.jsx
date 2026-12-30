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

  it.todo("known defect: batting and wickets tables lack overflow-x-auto wrappers");
  it.todo("known defect: Runs, Balls, Bowler, and Dismissal headers omit alignment classes");
  it.todo("known defect: matchId is not passed through encodeURIComponent when building scorecard URL");
});
