import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Inbox, Plus } from "lucide-react";
import { describe, expect, it, vi } from "vitest";
import ErrorBanner from "../ErrorBanner";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  IconButton,
  LoadingSkeleton,
  PageHeader,
  PlayerAvatar,
  ResponsiveTable,
  SearchInput,
  SectionHeader,
  Select,
  StatCard,
  TeamBadge,
} from "../ui";
import { getTeamLogo } from "../../utils/teamLogos";
import { getInitials, getTeamAccentVar, getTeamMonogram } from "../../utils/identity";
import {
  CHART_SERIES_COLORS,
  getChartAxisProps,
  getChartGridProps,
  getChartTooltipProps,
} from "../../utils/chartTheme";

describe("Shared UI primitives, identity helpers, and chart theme", () => {
  it("renders Button variants, loading state, and IconButton accessible label", async () => {
    const user = userEvent.setup();
    const onClick = vi.fn();

    render(
      <div>
        <Button variant="primary" size="md" onClick={onClick}>
          Save
        </Button>
        <Button variant="secondary" size="sm" loading>
          Saving
        </Button>
        <IconButton label="Add item" onClick={onClick}>
          <Plus size={16} aria-hidden="true" />
        </IconButton>
      </div>,
    );

    const saveBtn = screen.getByRole("button", { name: "Save" });
    await user.click(saveBtn);
    expect(onClick).toHaveBeenCalledTimes(1);

    const loadingBtn = screen.getByRole("button", { name: "Saving" });
    expect(loadingBtn).toBeDisabled();
    expect(loadingBtn).toHaveAttribute("aria-busy", "true");

    const iconBtn = screen.getByRole("button", { name: "Add item" });
    expect(iconBtn).toHaveAttribute("title", "Add item");
    await user.click(iconBtn);
    expect(onClick).toHaveBeenCalledTimes(2);
  });

  it("renders Card, StatCard (en-US grouping, zero, missing), headers, and Badge", () => {
    render(
      <div>
        <PageHeader
          eyebrow="IPL Analytics"
          title="Overview"
          description="Historical dataset"
          actions={<Badge variant="orange">Orange Cap</Badge>}
        />
        <SectionHeader title="Leaders" description="Top performers" />
        <Card variant="low" padding="sm">
          <StatCard label="Deliveries" value={295732} />
          <StatCard label="Wickets" value={0} />
          <StatCard label="Missing" value={null} />
          <StatCard label="Rate" value={134.8} format="stat" suffix="%" />
        </Card>
      </div>,
    );

    expect(screen.getByRole("heading", { level: 1, name: "Overview" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Leaders" })).toBeInTheDocument();
    expect(screen.getByText("Orange Cap")).toBeInTheDocument();
    expect(screen.getByText("295,732")).toBeInTheDocument();
    expect(screen.getByText("0")).toBeInTheDocument();
    expect(screen.getByText("–")).toBeInTheDocument();
    expect(screen.getByText("134.8%")).toBeInTheDocument();
  });

  it("renders SearchInput with clear button and Select with accessible label", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    const onClear = vi.fn();
    const onSelect = vi.fn();

    render(
      <div>
        <SearchInput
          value="Kohli"
          onChange={onChange}
          onClear={onClear}
          placeholder="Search player..."
        />
        <Select
          label="Limit"
          value={10}
          onChange={onSelect}
          options={[
            { value: 5, label: "Top 5" },
            { value: 10, label: "Top 10" },
          ]}
        />
      </div>,
    );

    await user.click(screen.getByRole("button", { name: "Clear search" }));
    expect(onClear).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("textbox", { name: "Search player..." })).toHaveFocus();

    const select = screen.getByLabelText("Limit");
    expect(select).toHaveValue("10");
    await user.selectOptions(select, "5");
    expect(onSelect).toHaveBeenCalledTimes(1);
  });

  it("keeps compact, custom-width and disabled selects aligned with their own chevron", () => {
    render(<div><Select label="Page size" inline value="25" onChange={() => {}} options={[{ value: "25", label: "25" }]} selectClassName="w-32" /><Select label="Disabled filter" value="all" disabled options={[{ value: "all", label: "All" }]} /></div>);
    const pageSize = screen.getByRole("combobox", { name: "Page size" });
    const control = pageSize.parentElement;
    expect(control).toHaveClass("self-start", "max-w-full");
    expect(control.querySelector("svg")).toHaveClass("absolute", "right-2.5");
    expect(pageSize).toHaveClass("w-32");
    expect(screen.getByRole("combobox", { name: "Disabled filter" })).toBeDisabled();
  });

  it("shows the table scroll hint only while its content overflows, including after resize", () => {
    let observer;
    vi.stubGlobal("ResizeObserver", class {
      constructor(callback) { observer = callback; }
      observe() {}
      disconnect() {}
    });
    let width = 300;
    render(<ResponsiveTable label="Wide data"><table><tbody><tr><td>Data</td></tr></tbody></table></ResponsiveTable>);
    const region = screen.getByRole("region", { name: "Wide data" });
    Object.defineProperties(region, { clientWidth: { configurable: true, get: () => 300 }, scrollWidth: { configurable: true, get: () => width } });
    act(() => observer());
    expect(screen.queryByText(/Scroll table horizontally/)).not.toBeInTheDocument();
    width = 900;
    act(() => observer());
    expect(screen.getByText(/Scroll table horizontally/)).toBeInTheDocument();
    width = 300;
    act(() => observer());
    expect(screen.queryByText(/Scroll table horizontally/)).not.toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it("renders LoadingSkeleton, EmptyState, ErrorBanner, and ResponsiveTable accessibly", async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();

    render(
      <div>
        <LoadingSkeleton variant="table" rows={3} label="Loading rows..." />
        <EmptyState
          icon={Inbox}
          title="No data"
          description="Try another filter."
          action={<Button onClick={onRetry}>Reset</Button>}
        />
        <ErrorBanner message="Service unavailable" onRetry={onRetry} />
        <ResponsiveTable label="Batting statistics">
          <table>
            <tbody>
              <tr>
                <td>V Kohli</td>
              </tr>
            </tbody>
          </table>
        </ResponsiveTable>
      </div>,
    );

    const status = screen.getByRole("status");
    expect(status).toHaveAttribute("aria-busy", "true");
    expect(status).toHaveTextContent("Loading rows...");
    expect(screen.getByText("No data")).toBeInTheDocument();

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Service unavailable");
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(onRetry).toHaveBeenCalledTimes(1);

    const region = screen.getByRole("region", { name: "Batting statistics" });
    expect(region).toHaveAttribute("tabindex", "0");
    expect(region.className).toContain("overflow-x-auto");
  });

  it("handles PlayerAvatar, TeamBadge (canonical Pune Warriors logo + fallback on missing/error), and identity helpers", () => {
    expect(getInitials("V Kohli")).toBe("VK");
    expect(getInitials("Dhoni")).toBe("DH");
    expect(getInitials("")).toBe("–");
    expect(getTeamMonogram("Pune Warriors")).toBe("PW");
    expect(getTeamMonogram("Royal Challengers Bengaluru")).toBe("RCB");
    expect(getTeamMonogram("Unknown XI")).toBe("UX");
    expect(getTeamMonogram(null)).toBe("–");
    expect(getTeamLogo("Pune Warriors")).toBeTruthy();
    expect(getTeamLogo("Unknown XI")).toBeNull();
    expect(getTeamAccentVar("Mumbai Indians")).toBe("var(--ciq-team-mi)");
    expect(getTeamAccentVar("Pune Warriors")).toBeNull();

    render(
      <div>
        <PlayerAvatar name="V Kohli" />
        <TeamBadge teamName="Pune Warriors" />
        <TeamBadge teamName="Unknown XI" showName />
      </div>,
    );

    expect(screen.getByRole("img", { name: "V Kohli initials" })).toHaveTextContent("VK");
    const pwLogo = screen.getByRole("img", { name: "Pune Warriors" });
    expect(pwLogo).toBeInTheDocument();

    // Image load failure falls back cleanly to deterministic monogram
    fireEvent.error(pwLogo);
    expect(screen.getByRole("img", { name: "Pune Warriors" })).toHaveTextContent("PW");

    expect(screen.getByText("Unknown XI")).toBeInTheDocument();
    expect(screen.getByText("UX")).toBeInTheDocument();
  });

  it("builds semantic Recharts helper props and merges overrides cleanly", () => {
    expect(CHART_SERIES_COLORS).toHaveLength(5);
    expect(CHART_SERIES_COLORS[0]).toBe("var(--ciq-chart-1)");

    const axis = getChartAxisProps({ tick: { fontSize: 11 } });
    expect(axis.tick.fill).toBe("var(--ciq-chart-axis)");
    expect(axis.tick.fontSize).toBe(11);
    expect(axis.axisLine.stroke).toBe("var(--ciq-chart-grid)");

    const grid = getChartGridProps({ vertical: true });
    expect(grid.stroke).toBe("var(--ciq-chart-grid)");
    expect(grid.vertical).toBe(true);

    const tooltip = getChartTooltipProps({ contentStyle: { padding: "8px" } });
    expect(tooltip.contentStyle.backgroundColor).toBe("var(--ciq-chart-tooltip-bg)");
    expect(tooltip.contentStyle.padding).toBe("8px");
  });
});
