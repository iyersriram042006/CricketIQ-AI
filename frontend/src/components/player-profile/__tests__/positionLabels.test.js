import { describe, expect, it } from "vitest";
import { positionBasisLabel } from "../positionLabels";

describe("batting position attribution labels", () => {
  it.each([
    ["opening_striker", "Opening striker"],
    ["opening_non_striker", "Opening non-striker"],
    ["first_seen_batter", "First seen batting"],
    ["first_seen_non_striker", "First seen as non-striker"],
    ["dismissed_only", "Recorded by dismissal only"],
    ["ambiguous_simultaneous", "Simultaneous first appearance"],
  ])("renders %s as %s", (value, label) => {
    expect(positionBasisLabel(value)).toBe(label);
  });
  it("does not expose unknown technical codes", () => {
    expect(positionBasisLabel("unknown_basis")).toBe("Unspecified attribution");
  });
});
