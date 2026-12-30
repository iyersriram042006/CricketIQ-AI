import { useRef } from "react";
import { Monitor, Moon, Sun } from "lucide-react";
import { useTheme } from "../../hooks/useTheme";

const OPTIONS = [
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
  { value: "system", label: "System", icon: Monitor },
];

function ThemeSelector({ showLabels = false, compact = false }) {
  const { preference, setPreference } = useTheme();
  const radioRefs = useRef([]);

  const selectAndFocus = (index) => {
    const wrapped = (index + OPTIONS.length) % OPTIONS.length;
    setPreference(OPTIONS[wrapped].value);
    radioRefs.current[wrapped]?.focus();
  };

  const handleKeyDown = (event, index) => {
    if (event.key === "ArrowRight" || event.key === "ArrowDown") {
      event.preventDefault();
      selectAndFocus(index + 1);
    } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
      event.preventDefault();
      selectAndFocus(index - 1);
    } else if (event.key === "Home") {
      event.preventDefault();
      selectAndFocus(0);
    } else if (event.key === "End") {
      event.preventDefault();
      selectAndFocus(OPTIONS.length - 1);
    }
  };

  return (
    <div
      role="radiogroup"
      aria-label="Theme preference"
      className="inline-flex items-center gap-0.5 rounded-full border border-border-subtle bg-surface-low p-0.5"
    >
      {OPTIONS.map(({ value, label, icon: Icon }, index) => {
        const selected = preference === value;
        return (
          <button
            key={value}
            ref={(el) => {
              radioRefs.current[index] = el;
            }}
            type="button"
            role="radio"
            tabIndex={selected ? 0 : -1}
            aria-checked={selected}
            aria-label={`${label} theme`}
            title={`${label} theme`}
            onClick={() => setPreference(value)}
            onKeyDown={(e) => handleKeyDown(e, index)}
            className={`inline-flex items-center justify-center gap-1.5 rounded-full font-medium transition-colors duration-[var(--ciq-duration-state)] ${
              showLabels
                ? "min-h-11 px-3 text-xs"
                : compact
                  ? "h-9 w-9"
                  : "h-9 w-9 xl:h-8 xl:w-8"
            } ${
              selected
                ? "bg-primary text-on-primary"
                : "text-on-surface-variant hover:bg-surface-container hover:text-on-surface"
            }`}
          >
            <Icon size={16} aria-hidden="true" />
            {showLabels && <span>{label}</span>}
          </button>
        );
      })}
    </div>
  );
}

export default ThemeSelector;
