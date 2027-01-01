const BASIS_LABELS = {
  opening_striker: "Opening striker",
  opening_non_striker: "Opening non-striker",
  first_seen_batter: "First seen batting",
  first_seen_non_striker: "First seen as non-striker",
  dismissed_only: "Recorded by dismissal only",
  ambiguous_simultaneous: "Simultaneous first appearance",
};

export function positionBasisLabel(value) {
  return BASIS_LABELS[value] ?? "Unspecified attribution";
}
