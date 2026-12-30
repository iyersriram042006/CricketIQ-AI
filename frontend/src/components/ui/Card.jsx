const VARIANTS = {
  default: "border border-border-subtle bg-surface text-on-surface",
  low: "border border-border-subtle bg-surface-low text-on-surface",
  container: "border border-border-subtle bg-surface-container text-on-surface",
};

const PADDING = {
  none: "",
  sm: "p-4",
  md: "p-4 sm:p-6",
  lg: "p-6 sm:p-8",
};

function Card({
  as: Component = "div",
  variant = "default",
  padding = "md",
  className = "",
  children,
  ...rest
}) {
  const variantClasses = VARIANTS[variant] ?? VARIANTS.default;
  const paddingClasses = PADDING[padding] ?? PADDING.md;

  return (
    <Component
      className={`min-w-0 rounded-lg ${variantClasses} ${paddingClasses} ${className}`}
      {...rest}
    >
      {children}
    </Component>
  );
}

export default Card;
