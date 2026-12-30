const PAGE_SIZE_OPTIONS = [25, 50, 100];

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
        ? `Showing 0 of ${total.toLocaleString()} ${itemLabel}`
        : `Showing ${start.toLocaleString()}-${end.toLocaleString()} of ${total.toLocaleString()} ${itemLabel}`;

  const isPrevDisabled = disabled || page <= 1;
  const isNextDisabled = disabled || total === 0 || page >= totalPages;

  return (
    <div className="mt-6 flex flex-col gap-4 rounded-xl border border-slate-700 bg-slate-800 px-4 py-3 text-sm text-slate-300 sm:flex-row sm:items-center sm:justify-between">
      <p>{rangeText}</p>

      <div className="flex flex-wrap items-center gap-3 sm:gap-4">
        <label className="flex items-center gap-2">
          <span className="text-slate-400">Per page</span>
          <select
            value={pageSize}
            onChange={(e) => onPageSizeChange(Number(e.target.value))}
            disabled={disabled}
            className="rounded-lg border border-slate-600 bg-slate-900 px-2.5 py-1.5 text-white outline-none focus:border-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {PAGE_SIZE_OPTIONS.map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
          </select>
        </label>

        <span className="text-slate-300">
          Page {page} of {totalPages}
        </span>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => onPageChange(page - 1)}
            disabled={isPrevDisabled}
            className="rounded-lg bg-slate-700 px-3 py-1.5 font-medium text-white hover:bg-slate-600 disabled:cursor-not-allowed disabled:opacity-40"
          >
            Previous
          </button>

          <button
            type="button"
            onClick={() => onPageChange(page + 1)}
            disabled={isNextDisabled}
            className="rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-40"
          >
            Next
          </button>
        </div>
      </div>
    </div>
  );
}

export default Pagination;
