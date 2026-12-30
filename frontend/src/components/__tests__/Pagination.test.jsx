import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import Pagination from "../Pagination";

describe("Pagination", () => {
  it("renders range text, total pages, and default page size options 25/50/100", () => {
    render(
      <Pagination
        page={1}
        pageSize={50}
        total={809}
        itemCount={50}
        itemLabel="players"
        onPageChange={vi.fn()}
        onPageSizeChange={vi.fn()}
      />,
    );

    expect(screen.getByText("Showing 1-50 of 809 players")).toBeInTheDocument();
    expect(screen.getByText("Page 1 of 17")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Next" })).toBeEnabled();

    const select = screen.getByRole("combobox");
    expect(select).toHaveValue("50");
    expect(screen.getAllByRole("option").map((o) => o.value)).toEqual([
      "25",
      "50",
      "100",
    ]);
  });

  it("invokes callbacks on page navigation and page-size changes", async () => {
    const user = userEvent.setup();
    const onPageChange = vi.fn();
    const onPageSizeChange = vi.fn();

    render(
      <Pagination
        page={2}
        pageSize={25}
        total={100}
        itemCount={25}
        itemLabel="matches"
        onPageChange={onPageChange}
        onPageSizeChange={onPageSizeChange}
      />,
    );

    expect(screen.getByText("Showing 26-50 of 100 matches")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Previous" }));
    expect(onPageChange).toHaveBeenCalledWith(1);

    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(onPageChange).toHaveBeenCalledWith(3);

    await user.selectOptions(screen.getByRole("combobox"), "100");
    expect(onPageSizeChange).toHaveBeenCalledWith(100);
  });

  it("handles last page, zero total, empty slice, and disabled state", () => {
    const { rerender } = render(
      <Pagination
        page={17}
        pageSize={50}
        total={809}
        itemCount={9}
        itemLabel="players"
        onPageChange={vi.fn()}
        onPageSizeChange={vi.fn()}
      />,
    );

    expect(screen.getByText("Showing 801-809 of 809 players")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();

    rerender(
      <Pagination
        page={1}
        pageSize={50}
        total={0}
        itemCount={0}
        itemLabel="players"
        onPageChange={vi.fn()}
        onPageSizeChange={vi.fn()}
      />,
    );
    expect(screen.getByText("Showing 0 of 0 players")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();

    rerender(
      <Pagination
        page={20}
        pageSize={50}
        total={809}
        itemCount={0}
        itemLabel="players"
        onPageChange={vi.fn()}
        onPageSizeChange={vi.fn()}
        disabled
      />,
    );
    expect(screen.getByText("Showing 0 of 809 players")).toBeInTheDocument();
    expect(screen.getByRole("combobox")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
  });

  it("wraps controls in <nav aria-label=\"Pagination\"> with 44px minimum mobile touch targets and en-US grouping", () => {
    render(
      <Pagination
        page={2}
        pageSize={50}
        total={1243}
        itemCount={50}
        itemLabel="matches"
        onPageChange={vi.fn()}
        onPageSizeChange={vi.fn()}
      />,
    );

    const nav = screen.getByRole("navigation", { name: "Pagination" });
    expect(nav).toBeInTheDocument();
    expect(screen.getByText("Showing 51-100 of 1,243 matches")).toBeInTheDocument();

    const prevBtn = screen.getByRole("button", { name: "Previous" });
    const nextBtn = screen.getByRole("button", { name: "Next" });
    const select = screen.getByLabelText("Per page");

    expect(prevBtn.className).toContain("min-h-11");
    expect(nextBtn.className).toContain("min-h-11");
    expect(select.className).toContain("min-h-11");
  });
});
