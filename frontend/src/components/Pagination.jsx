import { formatNumber } from "../utils/errors";
import Button from "./ui/Button";
import Select from "./ui/Select";

const PAGE_SIZE_OPTIONS = [25, 50, 100].map((size) => ({
  value: size,
  label: String(size),
}));

function Pagination({
  page,
  pageSize,
  total,
  itemCount,
  itemLabel = "items",
  onPageChange,
  onPageSizeChange,
  disabled = false,
}) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const start = total === 0 || itemCount === 0 ? 0 : (page - 1) * pageSize + 1;
  const end =
    total === 0 || itemCount === 0
      ? 0
      : Math.min(start + itemCount - 1, total);

  const rangeText =
    total === 0
      ? `Showing 0 of 0 ${itemLabel}`
      : itemCount === 0
        ? `Showing 0 of ${formatNumber(total)} ${itemLabel}`
        : `Showing ${formatNumber(start)}-${formatNumber(end)} of ${formatNumber(total)} ${itemLabel}`;

  const isPrevDisabled = disabled || page <= 1;
  const isNextDisabled = disabled || total === 0 || page >= totalPages;

  return (
    <nav
      aria-label="Pagination"
      className="mt-6 flex min-w-0 flex-col gap-4 rounded-lg border border-border-subtle bg-surface px-4 py-3 text-sm text-on-surface-variant sm:flex-row sm:items-center sm:justify-between"
    >
      <p className="tabular-nums">{rangeText}</p>

      <div className="flex flex-wrap items-center gap-3 sm:gap-4">
        <Select
          inline
          label="Per page"
          value={pageSize}
          options={PAGE_SIZE_OPTIONS}
          onChange={(e) => onPageSizeChange(Number(e.target.value))}
          disabled={disabled}
        />

        <span className="tabular-nums text-on-surface">
          Page {formatNumber(page)} of {formatNumber(totalPages)}
        </span>

        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="secondary"
            size="md"
            onClick={() => onPageChange(page - 1)}
            disabled={isPrevDisabled}
          >
            Previous
          </Button>

          <Button
            type="button"
            variant="primary"
            size="md"
            onClick={() => onPageChange(page + 1)}
            disabled={isNextDisabled}
          >
            Next
          </Button>
        </div>
      </div>
    </nav>
  );
}

export default Pagination;
