function SectionHeader({
  as: Heading = "h2",
  id = undefined,
  title,
  description = null,
  actions = null,
  className = "",
}) {
  return (
    <div
      className={`flex min-w-0 flex-col gap-3 sm:flex-row sm:items-center sm:justify-between ${className}`}
    >
      <div className="min-w-0">
        <Heading id={id} className="font-display text-lg font-bold tracking-tight text-on-surface sm:text-[22px]">
          {title}
        </Heading>
        {description && (
          <p className="mt-0.5 text-sm text-on-surface-variant">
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

export default SectionHeader;
