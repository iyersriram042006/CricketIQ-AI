import { describe, expect, it } from "vitest";
import { parseTotalCount } from "../api";

describe("parseTotalCount", () => {
  it("reads valid non-negative integers from Headers-like and plain objects", () => {
    const headersObj = {
      get: (name) => (name === "x-total-count" ? "809" : null),
    };
    expect(parseTotalCount(headersObj)).toBe(809);
    expect(parseTotalCount({ "x-total-count": "1243" })).toBe(1243);
    expect(parseTotalCount({ "x-total-count": " 50 " })).toBe(50);
    expect(parseTotalCount({ "x-total-count": "0" })).toBe(0);
    expect(parseTotalCount({ "x-total-count": 0 })).toBe(0);
  });

  it("returns null for missing, empty, malformed, negative, or unsafe values", () => {
    expect(parseTotalCount(undefined)).toBeNull();
    expect(parseTotalCount({})).toBeNull();
    expect(parseTotalCount({ "x-total-count": "" })).toBeNull();
    expect(parseTotalCount({ "x-total-count": null })).toBeNull();
    expect(parseTotalCount({ "x-total-count": "-1" })).toBeNull();
    expect(parseTotalCount({ "x-total-count": "12.5" })).toBeNull();
    expect(parseTotalCount({ "x-total-count": "abc" })).toBeNull();
    expect(parseTotalCount({ "x-total-count": "9007199254740993" })).toBeNull();
  });
});
