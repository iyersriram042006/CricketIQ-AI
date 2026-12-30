function EmptyState({
  icon: Icon = null,
  title,
  description = null,
  action = null,
  className = "",
}) {
  return (
    <div
      className={`flex min-w-0 flex-col items-center justify-center rounded-lg border border-border-subtle bg-surface-low px-4 py-8 text-center sm:px-6 sm:py-10 ${className}`}
    >
      {Icon && (
        <span
          aria-hidden="true"
          className="mb-3 inline-flex h-10 w-10 items-center justify-center rounded-full bg-surface-container text-on-surface-variant"
        >
          <Icon size={20} />
        </span>
      )}
      <p className="font-display text-base font-bold text-on-surface">
        {title}
      </p>
      {description && (
        <p className="mt-1 max-w-md text-sm text-on-surface-variant">
          {description}
        </p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export default EmptyState;
