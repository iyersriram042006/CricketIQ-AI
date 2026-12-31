import { MISSING_VALUE } from "./errors";

const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];

const NON_DISMISSAL_KINDS = new Set(["retired hurt", "retired not out"]);

export function formatMatchDate(value) {
  if (typeof value !== "string") return MISSING_VALUE;
  const trimmed = value.trim();
  if (!trimmed) return MISSING_VALUE;

  const isoMatch = /^(\d{4})-(\d{2})-(\d{2})$/.exec(trimmed);
  if (!isoMatch) return trimmed;

  const year = isoMatch[1];
  const monthIdx = Number(isoMatch[2]) - 1;
  const day = Number(isoMatch[3]);
  const monthName = MONTHS[monthIdx];
  if (!monthName || day < 1 || day > 31) return trimmed;

  return `${day} ${monthName} ${year}`;
}

export function formatToss(tossWinner, tossDecision) {
  const winner =
    typeof tossWinner === "string" && tossWinner.trim().length > 0
      ? tossWinner.trim()
      : null;
  const decision =
    typeof tossDecision === "string" && tossDecision.trim().length > 0
      ? tossDecision.trim()
      : null;

  if (winner && decision) return `${winner} (${decision})`;
  if (winner) return winner;
  if (decision) return `${MISSING_VALUE} (${decision})`;
  return MISSING_VALUE;
}

export function isNonDismissalKind(kind) {
  return (
    typeof kind === "string" &&
    NON_DISMISSAL_KINDS.has(kind.trim().toLowerCase())
  );
}

export function hasStablePlayerId(playerId) {
  return (
    playerId !== null &&
    playerId !== undefined &&
    String(playerId).trim().length > 0
  );
}
