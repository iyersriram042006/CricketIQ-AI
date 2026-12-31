import { useRef } from "react";
import { Search, X } from "lucide-react";

function SearchInput({
  value,
  onChange,
  onClear = null,
  placeholder = "Search...",
  maxLength,
  ariaLabel,
  id,
  name,
  disabled = false,
  className = "",
  inputClassName = "",
  ...rest
}) {
  const inputRef = useRef(null);
  const canClear = Boolean(onClear) && typeof value === "string" && value.length > 0 && !disabled;

  const handleClear = () => {
    onClear?.();
    inputRef.current?.focus();
  };

  return (
    <div className={`relative w-full min-w-0 ${className}`}>
      <Search
        size={16}
        aria-hidden="true"
        className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted"
      />
      <input
        ref={inputRef}
        id={id}
        name={name}
        type="text"
        value={value}
        onChange={onChange}
        placeholder={placeholder}
        maxLength={maxLength}
        disabled={disabled}
        aria-label={ariaLabel ?? placeholder}
        className={`min-h-11 w-full rounded-control border border-border-subtle bg-surface-low py-2.5 pl-10 text-sm text-on-surface placeholder:text-muted transition-colors duration-[var(--ciq-duration-state)] focus:border-focus-ring disabled:cursor-not-allowed disabled:opacity-50 ${
          canClear ? "pr-11" : "pr-3.5"
        } ${inputClassName}`}
        {...rest}
      />
      {canClear && (
        <button
          type="button"
          onClick={handleClear}
          aria-label="Clear search"
          className="absolute right-0.5 top-1/2 inline-flex h-10 w-10 -translate-y-1/2 items-center justify-center rounded-full text-muted transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-container hover:text-on-surface"
        >
          <X size={16} aria-hidden="true" />
        </button>
      )}
    </div>
  );
}

export default SearchInput;
