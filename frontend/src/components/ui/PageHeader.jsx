function PageHeader({
  eyebrow = null,
  title,
  description = null,
  actions = null,
  className = "",
}) {
  return (
    <div
      className={`flex min-w-0 flex-col gap-4 sm:flex-row sm:items-end sm:justify-between ${className}`}
    >
      <div className="min-w-0">
        {eyebrow && (
          <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-primary">
            {eyebrow}
          </p>
        )}
        <h1 className="font-display text-2xl font-extrabold tracking-tight text-on-surface sm:text-4xl">
          {title}
        </h1>
        {description && (
          <p className="mt-1.5 text-sm text-on-surface-variant sm:text-base">
            {description}
          </p>
        )}
      </div>
      {actions && (
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          {actions}
        </div>
      )}
    </div>
  );
}

export default PageHeader;
