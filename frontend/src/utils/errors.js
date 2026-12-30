import axios from "axios";

export function isCanceledError(err) {
  return (
    axios.isCancel(err) ||
    err?.code === "ERR_CANCELED" ||
    err?.name === "CanceledError"
  );
}

export function getApiErrorMessage(err, resourceLabel = "Resource") {
  if (!err?.response) {
    return "Connection error. Please check your network and try again.";
  }

  const { status } = err.response;

  if (status === 404) {
    return `${resourceLabel} not found.`;
  }
  if (status === 422) {
    return "Invalid request. Please check your input and try again.";
  }
  if (status === 503) {
    return "Service temporarily unavailable. Please try again shortly.";
  }
  if (status >= 500) {
    return "Unable to load data. Please try again.";
  }

  return "Unable to load data. Please try again.";
}

export const MISSING_VALUE = "–";

export function formatStat(value, suffix = "") {
  if (
    value === null ||
    value === undefined ||
    value === "" ||
    (typeof value === "number" && !Number.isFinite(value))
  ) {
    return MISSING_VALUE;
  }

  return suffix ? `${value}${suffix}` : value;
}

export function formatNumber(value) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return MISSING_VALUE;
  }

  return value.toLocaleString("en-US");
}

export function isPlainObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

export function isObjectArray(value) {
  return Array.isArray(value) && value.every(isPlainObject);
}

export function getPlayerRowKey(playerId, fallbackName, index) {
  if (playerId !== null && playerId !== undefined && playerId !== "") {
    return `id:${String(playerId)}`;
  }

  return `fallback:${fallbackName ?? "unknown"}:${index}`;
}
