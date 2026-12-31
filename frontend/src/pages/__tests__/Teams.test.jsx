import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes, useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import api from "../../services/api";
import Teams from "../Teams";
import {
  TEAMS_LIST_FIXTURE,
  createAxiosError,
} from "../../test/fixtures";
import { renderWithRouter } from "../../test/renderWithRouter";

function TeamRouteProbe() {
  const location = useLocation();
  return <p>Navigated: {location.pathname}</p>;
}

describe("Teams page", () => {
  it("renders canonical team names, Pune Warriors logo, filters, and navigates encoded URLs", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "get").mockResolvedValue({ data: TEAMS_LIST_FIXTURE });

    renderWithRouter(
      <Routes>
        <Route path="/teams" element={<Teams />} />
        <Route path="/teams/:teamName" element={<TeamRouteProbe />} />
      </Routes>,
      { route: "/teams" },
    );

    expect(
      await screen.findByText("Royal Challengers Bengaluru"),
    ).toBeInTheDocument();
    expect(screen.getByText("Delhi Capitals")).toBeInTheDocument();
    expect(screen.getByText("Punjab Kings")).toBeInTheDocument();
    expect(screen.getByText("Pune Warriors")).toBeInTheDocument();
    expect(screen.getByText("Kochi Tuskers Kerala")).toBeInTheDocument();
    expect(screen.getByText("Total Teams: 5")).toBeInTheDocument();

    // Canonical Pune Warriors logo now maps cleanly
    expect(screen.getByRole("img", { name: "Pune Warriors" })).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: "Royal Challengers Bengaluru" }),
    ).toBeInTheDocument();

    const search = screen.getByPlaceholderText("Search team...");
    await user.type(search, "bengaluru");
    expect(screen.getByText("Total Teams: 1")).toBeInTheDocument();
    expect(screen.queryByText("Delhi Capitals")).not.toBeInTheDocument();

    await user.click(screen.getByRole("link", { name: /Royal Challengers Bengaluru/ }));
    expect(
      await screen.findByText(
        "Navigated: /teams/Royal%20Challengers%20Bengaluru",
      ),
    ).toBeInTheDocument();
  });

  it("handles empty search matches, malformed responses, and error retry", async () => {
    const user = userEvent.setup();
    const getSpy = vi
      .spyOn(api, "get")
      .mockResolvedValueOnce({ data: [null] })
      .mockRejectedValueOnce(createAxiosError(500))
      .mockResolvedValueOnce({ data: TEAMS_LIST_FIXTURE });

    renderWithRouter(<Teams />, { route: "/teams" });
    expect(
      await screen.findByText("Unable to load data. Please try again."),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByText("Unable to load data. Please try again."),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Delhi Capitals")).toBeInTheDocument();
    expect(getSpy).toHaveBeenCalledTimes(3);

    await user.type(screen.getByPlaceholderText("Search team..."), "zzzz");
    expect(screen.getByText("No teams found.")).toBeInTheDocument();
    expect(screen.getByText("Total Teams: 0")).toBeInTheDocument();
  });

  it("maps canonical 'Pune Warriors' logo in teamLogos.js", async () => {
    const { default: TEAM_LOGOS, getTeamLogo } = await import("../../utils/teamLogos");
    expect(TEAM_LOGOS["Pune Warriors"]).toBeTruthy();
    expect(getTeamLogo("Pune Warriors")).toBe(TEAM_LOGOS["Pune Warriors India"]);
  });

  it("renders accessible franchise-card links with URL-encoded paths and no clickable table rows", async () => {
    vi.spyOn(api, "get").mockResolvedValue({
      data: [
        ...TEAMS_LIST_FIXTURE,
        { team_id: 99, team_name: "Unknown XI" },
      ],
    });

    renderWithRouter(<Teams />, { route: "/teams" });
    expect(await screen.findByRole("list", { name: "Teams directory" })).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Royal Challengers Bengaluru/ }),
    ).toHaveAttribute("href", "/teams/Royal%20Challengers%20Bengaluru");
    expect(
      screen.getByRole("link", { name: /Pune Warriors/ }),
    ).toHaveAttribute("href", "/teams/Pune%20Warriors");
    expect(screen.getByRole("img", { name: "Unknown XI" })).toHaveTextContent("UX");
  });
});
