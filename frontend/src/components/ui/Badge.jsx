const VARIANTS = {
  neutral: "border border-border-subtle bg-surface-low text-on-surface-variant",
  primary: "bg-surface-container text-primary",
  secondary: "bg-surface-container text-secondary",
  success: "bg-success-container text-on-success-container",
  warning: "bg-warning-container text-on-warning-container",
  error: "bg-error-container text-on-error-container",
  orange: "border border-cap-orange/40 bg-surface-low text-cap-orange",
  purple: "border border-cap-purple/40 bg-surface-low text-cap-purple",
};

function Badge({
  children,
  variant = "neutral",
  className = "",
  ...rest
}) {
  const variantClasses = VARIANTS[variant] ?? VARIANTS.neutral;

  return (
    <span
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ${variantClasses} ${className}`}
      {...rest}
    >
      {children}
    </span>
  );
}

export default Badge;
