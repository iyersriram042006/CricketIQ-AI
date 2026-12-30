const VARIANTS = {
  primary:
    "bg-primary text-on-primary hover:bg-primary-container hover:text-on-primary-container",
  secondary:
    "border border-border-subtle bg-surface-low text-on-surface hover:bg-surface-container",
  ghost:
    "text-on-surface-variant hover:bg-surface-low hover:text-on-surface",
  danger:
    "bg-error text-on-error hover:opacity-90",
};

const SIZES = {
  sm: "min-h-11 px-3 py-1.5 text-xs sm:min-h-9",
  md: "min-h-11 px-4 py-2 text-sm",
  lg: "min-h-12 px-5 py-2.5 text-sm",
};

function Button({
  children,
  type = "button",
  variant = "primary",
  size = "md",
  loading = false,
  disabled = false,
  className = "",
  ...rest
}) {
  const variantClasses = VARIANTS[variant] ?? VARIANTS.primary;
  const sizeClasses = SIZES[size] ?? SIZES.md;

  return (
    <button
      type={type}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={`inline-flex items-center justify-center gap-2 rounded-control font-semibold transition-colors duration-[var(--ciq-duration-state)] disabled:cursor-not-allowed disabled:opacity-50 ${variantClasses} ${sizeClasses} ${className}`}
      {...rest}
    >
      {children}
    </button>
  );
}

export default Button;
