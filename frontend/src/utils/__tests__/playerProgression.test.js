import { describe, expect, it } from "vitest";
import { buildCareerProgression } from "../playerProgression";

describe("buildCareerProgression", () => {
  it("computes dense chronological indexing and cumulative totals while preserving zero-run innings", () => {
    const input = [
      { match_id: 1, season: "2008", runs: 1 },
      { match_id: 2, season: "2008", runs: 0 },
      { match_id: 3, season: "2008", runs: 23 },
    ];

    expect(buildCareerProgression(input)).toEqual([
      { match: 1, season: "2008", runs: 1 },
      { match: 2, season: "2008", runs: 1 },
      { match: 3, season: "2008", runs: 24 },
    ]);
  });

  it("skips null and invalid run entries without leaving gaps in match index", () => {
    const input = [
      { match_id: 1, season: "2008", runs: 10 },
      { match_id: 2, season: "2008", runs: null },
      { match_id: 3, season: "2009", runs: undefined },
      { match_id: 4, season: "2009", runs: NaN },
      { match_id: 5, season: "2009", runs: Infinity },
      { match_id: 6, season: "2009", runs: "15" },
      { match_id: 7, season: "2010", runs: 25 },
    ];

    expect(buildCareerProgression(input)).toEqual([
      { match: 1, season: "2008", runs: 10 },
      { match: 2, season: "2010", runs: 35 },
    ]);
  });

  it("returns an empty array for empty or non-array inputs", () => {
    expect(buildCareerProgression([])).toEqual([]);
    expect(buildCareerProgression(null)).toEqual([]);
    expect(buildCareerProgression(undefined)).toEqual([]);
    expect(buildCareerProgression({})).toEqual([]);
  });
});
