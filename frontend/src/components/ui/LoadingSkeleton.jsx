function LoadingSkeleton({
  variant = "block",
  lines = 3,
  rows = 5,
  label = "Loading content...",
  className = "",
}) {
  const pulse = "animate-pulse rounded-md bg-surface-container";

  return (
    <div
      role="status"
      aria-busy="true"
      aria-live="polite"
      className={`w-full min-w-0 ${className}`}
    >
      <span className="sr-only">{label}</span>

      {variant === "line" && (
        <div className="space-y-2.5" aria-hidden="true">
          {Array.from({ length: lines }).map((_, idx) => (
            <div
              key={idx}
              className={`${pulse} h-4 ${idx === lines - 1 ? "w-2/3" : "w-full"}`}
            />
          ))}
        </div>
      )}

      {variant === "card" && (
        <div
          aria-hidden="true"
          className="rounded-lg border border-border-subtle bg-surface-low p-4 sm:p-6"
        >
          <div className={`${pulse} h-3.5 w-24`} />
          <div className={`${pulse} mt-3 h-8 w-32`} />
          <div className={`${pulse} mt-3 h-3 w-40`} />
        </div>
      )}

      {variant === "table" && (
        <div
          aria-hidden="true"
          className="overflow-hidden rounded-lg border border-border-subtle bg-surface-low"
        >
          <div className="border-b border-border-subtle px-4 py-3">
            <div className={`${pulse} h-4 w-48`} />
          </div>
          <div className="divide-y divide-border-subtle">
            {Array.from({ length: rows }).map((_, idx) => (
              <div key={idx} className="flex items-center gap-4 px-4 py-3.5">
                <div className={`${pulse} h-4 w-8 shrink-0`} />
                <div className={`${pulse} h-4 flex-1`} />
                <div className={`${pulse} h-4 w-16 shrink-0`} />
              </div>
            ))}
          </div>
        </div>
      )}

      {variant === "block" && (
        <div aria-hidden="true" className={`${pulse} h-28 w-full rounded-lg`} />
      )}
    </div>
  );
}

export default LoadingSkeleton;
