function ResponsiveTable({
  label = null,
  bordered = true,
  className = "",
  children,
}) {
  const regionProps = label
    ? { role: "region", "aria-label": label, tabIndex: 0 }
    : {};

  return (
    <div
      {...regionProps}
      className={`w-full min-w-0 max-w-full overflow-x-auto ${
        bordered ? "rounded-lg border border-border-subtle" : ""
      } ${className}`}
    >
      {children}
    </div>
  );
}

export default ResponsiveTable;
