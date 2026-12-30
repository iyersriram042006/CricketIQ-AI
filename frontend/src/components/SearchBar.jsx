import SearchInput from "./ui/SearchInput";

function SearchBar({ value, onChange, placeholder, maxLength, onClear, ariaLabel }) {
  return (
    <SearchInput
      value={value}
      onChange={onChange}
      onClear={onClear}
      placeholder={placeholder}
      maxLength={maxLength}
      ariaLabel={ariaLabel}
    />
  );
}

export default SearchBar;
