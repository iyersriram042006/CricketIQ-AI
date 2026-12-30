import axios from "axios";

const api = axios.create({
  baseURL:
    import.meta.env.VITE_API_URL ||
    "http://127.0.0.1:8000",
});

export function parseTotalCount(headers) {
  const raw =
    typeof headers?.get === "function"
      ? headers.get("x-total-count")
      : headers?.["x-total-count"];

  if (raw === undefined || raw === null || raw === "") {
    return null;
  }

  const normalized = String(raw).trim();
  if (!/^\d+$/.test(normalized)) {
    return null;
  }

  const parsed = Number(normalized);
  return Number.isSafeInteger(parsed) ? parsed : null;
}

export default api;