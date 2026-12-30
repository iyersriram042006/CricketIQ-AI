import { getInitials } from "../../utils/identity";

const SIZES = {
  sm: "h-8 w-8 text-xs",
  md: "h-10 w-10 text-sm",
  lg: "h-12 w-12 text-base",
  xl: "h-16 w-16 text-xl",
};

function PlayerAvatar({
  name,
  size = "md",
  decorative = false,
  className = "",
}) {
  const initials = getInitials(name, 2);
  const sizeClasses = SIZES[size] ?? SIZES.md;

  return (
    <span
      role={decorative ? undefined : "img"}
      aria-label={decorative ? undefined : name ? `${name} initials` : "Player initials"}
      aria-hidden={decorative ? "true" : undefined}
      className={`inline-flex shrink-0 select-none items-center justify-center rounded-full border border-border-subtle bg-surface-container font-display font-bold uppercase text-primary ${sizeClasses} ${className}`}
    >
      {initials}
    </span>
  );
}

export default PlayerAvatar;
