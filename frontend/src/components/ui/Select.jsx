import { useId } from "react";
import { ChevronDown } from "lucide-react";

function Select({
  label = null,
  value,
  onChange,
  options = [],
  id,
  name,
  disabled = false,
  inline = false,
  className = "",
  selectClassName = "",
  children,
  ...rest
}) {
  const autoId = useId();
  const selectId = id ?? autoId;

  const selectControl = (
    <div className="relative inline-flex max-w-full self-start items-center">
      <select
        id={selectId}
        name={name}
        value={value}
        onChange={onChange}
        disabled={disabled}
        className={`min-h-11 appearance-none rounded-control border border-border-subtle bg-surface-low py-2 pl-3 pr-9 text-sm font-medium text-on-surface transition-colors duration-[var(--ciq-duration-state)] focus:border-focus-ring disabled:cursor-not-allowed disabled:opacity-50 sm:min-h-9 sm:py-1.5 ${selectClassName}`}
        {...rest}
      >
        {children ??
          options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
      </select>
      <ChevronDown
        size={15}
        aria-hidden="true"
        className="pointer-events-none absolute right-2.5 text-on-surface-variant"
      />
    </div>
  );

  if (!label) {
    return <div className={className}>{selectControl}</div>;
  }

  return (
    <div
      className={`${
        inline ? "inline-flex items-center gap-2" : "flex flex-col gap-1.5"
      } ${className}`}
    >
      <label
        htmlFor={selectId}
        className="text-xs font-semibold text-on-surface-variant sm:text-sm sm:font-medium"
      >
        {label}
      </label>
      {selectControl}
    </div>
  );
}

export default Select;
