import { useEffect, useId, useRef, useState } from "react";
import api from "../../services/api";
import {
  formatStat,
  getApiErrorMessage,
  isCanceledError,
} from "../../utils/errors";

function SearchCombobox({
  label,
  placeholder,
  searchPath,
  validateItems,
  getItemValue,
  getItemLabel,
  getItemKey,
  onSelect,
  emptyText = "No results found.",
  resourceLabel = "Results",
  minChars = 2,
  debounceMs = 300,
  maxLength = 100,
  onSelectItem = null,
  externalDisplay = null,
}) {
  const listboxId = useId();
  const containerRef = useRef(null);
  const skipNextFetchRef = useRef(false);
  const selectedLabelRef = useRef(null);
  const onSelectRef = useRef(onSelect);
  const onSelectItemRef = useRef(onSelectItem);
  const lastExternalNonceRef = useRef(null);
  const queryRef = useRef("");
  const cancelActiveSearchRef = useRef(() => {});

  const [query, setQuery] = useState("");
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const [hasFetched, setHasFetched] = useState(false);

  useEffect(() => {
    onSelectRef.current = onSelect;
    onSelectItemRef.current = onSelectItem;
  }, [onSelect, onSelectItem]);

  useEffect(() => {
    if (!externalDisplay || externalDisplay.nonce === lastExternalNonceRef.current) {
      return;
    }
    lastExternalNonceRef.current = externalDisplay.nonce;
    const nextText = typeof externalDisplay.text === "string" ? externalDisplay.text : "";
    cancelActiveSearchRef.current();
    if (queryRef.current !== nextText) {
      skipNextFetchRef.current = true;
    }
    selectedLabelRef.current = nextText || null;
    queryRef.current = nextText;
    setQuery(nextText);
    setResults([]);
    setError(null);
    setLoading(false);
    setOpen(false);
    setActiveIndex(-1);
    setHasFetched(false);
  }, [externalDisplay]);

  useEffect(() => {
    const handlePointerDown = (event) => {
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        setOpen(false);
        setActiveIndex(-1);
      }
    };

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("touchstart", handlePointerDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("touchstart", handlePointerDown);
    };
  }, []);

  useEffect(() => {
    queryRef.current = query;
    if (skipNextFetchRef.current) {
      skipNextFetchRef.current = false;
      return undefined;
    }

    if (query.trim().length < minChars) {
      setResults([]);
      setLoading(false);
      setError(null);
      setOpen(false);
      setActiveIndex(-1);
      setHasFetched(false);
      return undefined;
    }

    const controller = new AbortController();
    let active = true;

    setResults([]);
    setError(null);
    setActiveIndex(-1);
    setHasFetched(false);

    const timeout = setTimeout(() => {
      setLoading(true);
      setOpen(true);

      api
        .get(searchPath, {
          params: { q: query },
          signal: controller.signal,
        })
        .then((res) => {
          if (!active) return;
          if (!validateItems(res.data)) {
            setResults([]);
            setError("Unable to load data. Please try again.");
            setHasFetched(true);
            return;
          }
          setResults(res.data);
          setHasFetched(true);
        })
        .catch((err) => {
          if (!active || isCanceledError(err)) return;
          setResults([]);
          setError(getApiErrorMessage(err, resourceLabel));
          setHasFetched(true);
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }, debounceMs);

    const cancelSearch = () => {
      active = false;
      clearTimeout(timeout);
      controller.abort();
    };
    cancelActiveSearchRef.current = cancelSearch;

    return () => {
      cancelSearch();
      if (cancelActiveSearchRef.current === cancelSearch) {
        cancelActiveSearchRef.current = () => {};
      }
    };
  }, [query, searchPath, validateItems, resourceLabel, minChars, debounceMs]);

  const commitSelection = (item) => {
    const itemValue = getItemValue(item);
    const itemLabel = getItemLabel(item);
    skipNextFetchRef.current = true;
    selectedLabelRef.current = itemLabel;
    queryRef.current = itemLabel;
    setQuery(itemLabel);
    setResults([]);
    setError(null);
    setLoading(false);
    setOpen(false);
    setActiveIndex(-1);
    setHasFetched(false);
    onSelectRef.current?.(itemValue);
    onSelectItemRef.current?.({ value: itemValue, label: itemLabel });
  };

  const handleChange = (event) => {
    const nextValue = event.target.value;
    if (selectedLabelRef.current !== null && nextValue !== selectedLabelRef.current) {
      selectedLabelRef.current = null;
      onSelectRef.current?.("");
      onSelectItemRef.current?.(null);
    }
    setQuery(nextValue);
  };

  const showOptions = open && !loading && !error && results.length > 0;
  const showEmpty = open && !loading && !error && hasFetched && results.length === 0;
  const showError = open && !loading && Boolean(error);
  const showLoading = open && loading;
  const activeOptionId =
    showOptions && activeIndex >= 0 && activeIndex < results.length
      ? `${listboxId}-option-${activeIndex}`
      : undefined;

  const handleKeyDown = (event) => {
    if (event.key === "ArrowDown") {
      if (results.length === 0) return;
      event.preventDefault();
      if (!open) {
        setOpen(true);
        setActiveIndex(0);
        return;
      }
      setActiveIndex((prev) => (prev + 1) % results.length);
    } else if (event.key === "ArrowUp") {
      if (results.length === 0) return;
      event.preventDefault();
      if (!open) {
        setOpen(true);
        setActiveIndex(results.length - 1);
        return;
      }
      setActiveIndex((prev) => (prev <= 0 ? results.length - 1 : prev - 1));
    } else if (event.key === "Home" && showOptions) {
      event.preventDefault();
      setActiveIndex(0);
    } else if (event.key === "End" && showOptions) {
      event.preventDefault();
      setActiveIndex(results.length - 1);
    } else if (event.key === "Enter" && showOptions && activeIndex >= 0) {
      event.preventDefault();
      commitSelection(results[activeIndex]);
    } else if (event.key === "Escape" && (showOptions || showEmpty || showError || showLoading)) {
      event.preventDefault();
      setOpen(false);
      setActiveIndex(-1);
    }
  };

  return (
    <div ref={containerRef} className="relative w-full min-w-0">
      <input
        type="text"
        role="combobox"
        aria-label={label}
        aria-autocomplete="list"
        aria-expanded={showOptions}
        aria-controls={listboxId}
        aria-activedescendant={activeOptionId}
        autoComplete="off"
        placeholder={placeholder}
        maxLength={maxLength}
        className="min-h-11 w-full rounded-control border border-border-subtle bg-surface-low px-3.5 py-2.5 text-sm text-on-surface placeholder:text-muted transition-colors duration-[var(--ciq-duration-state)] focus:border-focus-ring"
        value={query}
        onChange={handleChange}
        onKeyDown={handleKeyDown}
        onFocus={() => {
          if (results.length > 0 && selectedLabelRef.current === null) {
            setOpen(true);
          }
        }}
      />

      {showLoading && (
        <div
          role="status"
          className="absolute z-50 mt-1 w-full rounded-lg border border-border-subtle bg-surface px-4 py-3 text-sm text-muted shadow-lg"
        >
          Searching...
        </div>
      )}

      {showError && (
        <div
          role="alert"
          className="absolute z-50 mt-1 w-full rounded-lg border border-error bg-error-container px-4 py-3 text-sm font-medium text-on-error-container shadow-lg"
        >
          {error}
        </div>
      )}

      {showEmpty && (
        <div
          role="status"
          className="absolute z-50 mt-1 w-full rounded-lg border border-border-subtle bg-surface px-4 py-3 text-sm text-muted shadow-lg"
        >
          {emptyText}
        </div>
      )}

      <div
        id={listboxId}
        role="listbox"
        aria-label={`${label} results`}
        hidden={!showOptions}
        className="absolute z-50 mt-1 max-h-64 w-full overflow-y-auto rounded-lg border border-border-subtle bg-surface text-on-surface shadow-lg"
      >
        {showOptions &&
          results.map((item, index) => {
            const selected = index === activeIndex;
            const itemLabel = getItemLabel(item);
            return (
              <div
                key={getItemKey(item, index)}
                id={`${listboxId}-option-${index}`}
                role="option"
                aria-selected={selected}
                onMouseDown={(e) => e.preventDefault()}
                onMouseEnter={() => setActiveIndex(index)}
                onClick={() => commitSelection(item)}
                className={`flex min-h-11 cursor-pointer items-center px-4 py-2.5 text-sm transition-colors duration-[var(--ciq-duration-state)] ${
                  selected
                    ? "bg-surface-container font-semibold text-primary"
                    : "text-on-surface hover:bg-surface-low"
                }`}
              >
                {formatStat(itemLabel)}
              </div>
            );
          })}
      </div>
    </div>
  );
}

export default SearchCombobox;
