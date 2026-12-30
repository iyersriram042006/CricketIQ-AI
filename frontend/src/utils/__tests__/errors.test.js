import { describe, expect, it } from "vitest";
import {
  formatNumber,
  formatStat,
  getApiErrorMessage,
  getPlayerRowKey,
  isCanceledError,
  isObjectArray,
  isPlainObject,
} from "../errors";
import {
  createAxiosError,
  createCancelError,
  createNetworkError,
} from "../../test/fixtures";

describe("errors and formatting utilities", () => {
  describe("formatStat", () => {
    it("preserves numeric zero and finite values with optional suffix", () => {
      expect(formatStat(0)).toBe(0);
      expect(formatStat(0, "%")).toBe("0%");
      expect(formatStat(134.8)).toBe(134.8);
      expect(formatStat(16.75, "%")).toBe("16.75%");
      expect(formatStat("V Kohli")).toBe("V Kohli");
    });

    it("returns en-dash placeholder for null, undefined, empty string, and non-finite numbers", () => {
      expect(formatStat(null)).toBe("–");
      expect(formatStat(undefined)).toBe("–");
      expect(formatStat("")).toBe("–");
      expect(formatStat(NaN)).toBe("–");
      expect(formatStat(Infinity)).toBe("–");
      expect(formatStat(-Infinity)).toBe("–");
      expect(formatStat(null, "%")).toBe("–");
    });
  });

  describe("formatNumber", () => {
    it("formats finite numbers with locale separators and preserves zero", () => {
      expect(formatNumber(0)).toBe("0");
      expect(formatNumber(9336)).toBe("9,336");
      expect(formatNumber(295732)).toBe("295,732");
    });

    it("returns en-dash for non-numeric or non-finite values", () => {
      expect(formatNumber(null)).toBe("–");
      expect(formatNumber(undefined)).toBe("–");
      expect(formatNumber("9336")).toBe("–");
      expect(formatNumber(NaN)).toBe("–");
      expect(formatNumber(Infinity)).toBe("–");
    });
  });

  describe("getApiErrorMessage and isCanceledError", () => {
    it("maps HTTP statuses and network failures to user-facing messages", () => {
      expect(getApiErrorMessage(createNetworkError(), "Player")).toBe(
        "Connection error. Please check your network and try again.",
      );
      expect(getApiErrorMessage(createAxiosError(404), "Player")).toBe(
        "Player not found.",
      );
      expect(getApiErrorMessage(createAxiosError(422), "Player")).toBe(
        "Invalid request. Please check your input and try again.",
      );
      expect(getApiErrorMessage(createAxiosError(503), "Player")).toBe(
        "Service temporarily unavailable. Please try again shortly.",
      );
      expect(getApiErrorMessage(createAxiosError(500), "Player")).toBe(
        "Unable to load data. Please try again.",
      );
      expect(getApiErrorMessage(createAxiosError(502), "Player")).toBe(
        "Unable to load data. Please try again.",
      );
      expect(getApiErrorMessage(createAxiosError(400), "Player")).toBe(
        "Unable to load data. Please try again.",
      );
    });

    it("detects canceled errors reliably without matching normal errors", () => {
      expect(isCanceledError(createCancelError())).toBe(true);
      expect(isCanceledError({ name: "CanceledError" })).toBe(true);
      expect(isCanceledError({ code: "ERR_CANCELED" })).toBe(true);
      expect(isCanceledError(new Error("boom"))).toBe(false);
      expect(isCanceledError(null)).toBe(false);
    });
  });

  describe("payload shape guards", () => {
    it("validates plain objects and arrays of plain objects", () => {
      expect(isPlainObject({ a: 1 })).toBe(true);
      expect(isPlainObject(null)).toBe(false);
      expect(isPlainObject([])).toBe(false);
      expect(isPlainObject("bad")).toBe(false);

      expect(isObjectArray([])).toBe(true);
      expect(isObjectArray([{ a: 1 }])).toBe(true);
      expect(isObjectArray([null])).toBe(false);
      expect(isObjectArray([undefined])).toBe(false);
      expect(isObjectArray(["bad"])).toBe(false);
      expect(isObjectArray([123])).toBe(false);
      expect(isObjectArray([[]])).toBe(false);
      expect(isObjectArray("not-an-array")).toBe(false);
    });
  });

  describe("getPlayerRowKey", () => {
    it("namespaces actual IDs separately from fallback keys to avoid collisions", () => {
      const realKey = getPlayerRowKey("fallback:V Kohli:0", "V Kohli", 1);
      const fallbackKey = getPlayerRowKey(null, "V Kohli", 0);

      expect(realKey).toBe("id:fallback:V Kohli:0");
      expect(fallbackKey).toBe("fallback:V Kohli:0");
      expect(realKey).not.toBe(fallbackKey);

      expect(getPlayerRowKey(0, "NumericZero", 0)).toBe("id:0");
      expect(getPlayerRowKey("", undefined, 2)).toBe("fallback:unknown:2");
    });
  });
});
