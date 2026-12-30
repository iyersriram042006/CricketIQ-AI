const VARIANTS = {
  ghost:
    "text-on-surface-variant hover:bg-surface-low hover:text-on-surface",
  surface:
    "border border-border-subtle bg-surface-low text-on-surface hover:bg-surface-container",
  primary:
    "bg-primary text-on-primary hover:bg-primary-container hover:text-on-primary-container",
};

const SIZES = {
  sm: "h-11 w-11 sm:h-9 sm:w-9",
  md: "h-11 w-11",
};

function IconButton({
  label,
  children,
  type = "button",
  variant = "surface",
  size = "md",
  className = "",
  ...rest
}) {
  const variantClasses = VARIANTS[variant] ?? VARIANTS.surface;
  const sizeClasses = SIZES[size] ?? SIZES.md;

  return (
    <button
      type={type}
      aria-label={label}
      title={label}
      className={`inline-flex shrink-0 items-center justify-center rounded-full transition-colors duration-[var(--ciq-duration-state)] disabled:cursor-not-allowed disabled:opacity-50 ${variantClasses} ${sizeClasses} ${className}`}
      {...rest}
    >
      {children}
    </button>
  );
}

export default IconButton;
