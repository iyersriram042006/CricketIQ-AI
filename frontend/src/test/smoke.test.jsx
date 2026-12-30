import { useState } from "react";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useParams } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { formatNumber, formatStat } from "../utils/errors";
import { renderWithRouter } from "./renderWithRouter";

function CounterProbe() {
  const [count, setCount] = useState(0);
  return (
    <button type="button" onClick={() => setCount((prev) => prev + 1)}>
      Count: {count}
    </button>
  );
}

function RouteParamProbe() {
  const { id } = useParams();
  return <p>Route ID: {id}</p>;
}

describe("test infrastructure smoke test", () => {
  it("renders JSX with jest-dom matchers and handles user-event", async () => {
    const user = userEvent.setup();
    renderWithRouter(<CounterProbe />);

    const button = screen.getByRole("button", { name: "Count: 0" });
    expect(button).toBeInTheDocument();

    await user.click(button);
    expect(screen.getByRole("button", { name: "Count: 1" })).toBeInTheDocument();
  });

  it("supports React Router params via renderWithRouter", () => {
    renderWithRouter(<RouteParamProbe />, {
      route: "/items/ba607b88",
      path: "/items/:id",
    });

    expect(screen.getByText("Route ID: ba607b88")).toBeInTheDocument();
  });

  it("provides ResizeObserver and window.matchMedia stubs", () => {
    expect(typeof globalThis.ResizeObserver).toBe("function");
    const observer = new globalThis.ResizeObserver(() => {});
    expect(() => observer.observe(document.body)).not.toThrow();
    expect(() => observer.disconnect()).not.toThrow();

    expect(typeof window.matchMedia).toBe("function");
    const mql = window.matchMedia("(prefers-color-scheme: dark)");
    expect(mql.matches).toBe(false);
    expect(mql.media).toBe("(prefers-color-scheme: dark)");
  });

  it("imports existing frontend utilities cleanly under Vitest", () => {
    expect(formatStat(0)).toBe(0);
    expect(formatStat(null)).toBe("–");
    expect(formatNumber(9336)).toBe("9,336");
  });
});
