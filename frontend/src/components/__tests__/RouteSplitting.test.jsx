import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import RouteErrorBoundary from "../RouteErrorBoundary";
import { isChunkLoadError } from "../../utils/chunkError";
import RouteFallback from "../RouteFallback";
import NotFound from "../../pages/NotFound";

function FlakyChild({ shouldThrow, error }) {
  if (shouldThrow) throw error;
  return <p>Loaded route content</p>;
}

describe("Route splitting fallback and error boundary", () => {
  it("renders accessible loading fallback skeleton inside main layout", () => {
    render(<RouteFallback />);
    expect(screen.getByTestId("route-fallback")).toBeInTheDocument();
    expect(screen.getAllByRole("status").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("Loading page...")).toBeInTheDocument();
  });

  it("uses a profile-shaped route fallback for direct player tabs", () => {
    render(<RouteFallback pathname="/players/ba607b88" search="?tab=fielding" />);
    const loading = screen.getByTestId("player-profile-loading");
    expect(loading).toHaveAttribute("data-loading-tab", "fielding");
    expect(loading).toHaveAttribute("aria-busy", "true");
    expect(loading).toHaveTextContent("Loading player profile...");
    expect(loading.querySelectorAll("[aria-hidden='true'] .rounded-lg").length).toBeGreaterThan(6);
    expect(screen.queryByText("Loading page content...")).not.toBeInTheDocument();
  });

  it("uses the overview shape for an unsupported direct tab value", () => {
    render(<RouteFallback pathname="/players/ba607b88" search="?tab=unknown" />);
    expect(screen.getByTestId("player-profile-loading")).toHaveAttribute("data-loading-tab", "overview");
  });

  it("classifies dynamic import failures as chunk load errors", () => {
    expect(isChunkLoadError({ name: "ChunkLoadError", message: "boom" })).toBe(true);
    expect(
      isChunkLoadError(new TypeError("Failed to fetch dynamically imported module: /assets/Foo.js")),
    ).toBe(true);
    expect(isChunkLoadError(new Error("Importing a module script failed."))).toBe(true);
    expect(isChunkLoadError(new Error("Loading chunk 42 failed."))).toBe(true);
    expect(isChunkLoadError(new Error("Regular render error"))).toBe(false);
  });

  it("recovers from chunk load errors on Try again and route change without auto-reloading", async () => {
    const user = userEvent.setup();
    const consoleErrorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    const chunkErr = new TypeError("Failed to fetch dynamically imported module: /assets/Teams.js");

    const { rerender } = render(
      <RouteErrorBoundary key="/teams">
        <FlakyChild shouldThrow error={chunkErr} />
      </RouteErrorBoundary>,
    );

    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByText("Unable to load this page")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reload page" })).toBeInTheDocument();

    // Update child before retry -> Try again recovers cleanly
    rerender(
      <RouteErrorBoundary key="/teams">
        <FlakyChild shouldThrow={false} error={chunkErr} />
      </RouteErrorBoundary>,
    );
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByText("Loaded route content")).toBeInTheDocument();

    // Non-chunk error hides Reload page button and resets on key change (route change)
    rerender(
      <RouteErrorBoundary key="/teams">
        <FlakyChild shouldThrow error={new Error("Unexpected bug")} />
      </RouteErrorBoundary>,
    );
    expect(screen.getByText("Something went wrong")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Reload page" })).not.toBeInTheDocument();

    rerender(
      <RouteErrorBoundary key="/players">
        <FlakyChild shouldThrow={false} error={null} />
      </RouteErrorBoundary>,
    );
    expect(screen.getByText("Loaded route content")).toBeInTheDocument();
    consoleErrorSpy.mockRestore();
  });

  it("renders accessible NotFound page with link back to Dashboard", () => {
    render(
      <MemoryRouter initialEntries={["/unknown-route"]}>
        <NotFound />
      </MemoryRouter>,
    );
    expect(screen.getByRole("heading", { level: 1, name: "Page not found" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to Dashboard" })).toHaveAttribute("href", "/");
  });
});
