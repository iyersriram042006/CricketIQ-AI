import { MISSING_VALUE } from "./errors";

const TEAM_MONOGRAMS = {
  "Chennai Super Kings": "CSK",
  "Mumbai Indians": "MI",
  "Royal Challengers Bengaluru": "RCB",
  "Royal Challengers Bangalore": "RCB",
  "Kolkata Knight Riders": "KKR",
  "Rajasthan Royals": "RR",
  "Delhi Capitals": "DC",
  "Delhi Daredevils": "DD",
  "Punjab Kings": "PBKS",
  "Kings XI Punjab": "KXIP",
  "Sunrisers Hyderabad": "SRH",
  "Gujarat Titans": "GT",
  "Lucknow Super Giants": "LSG",
  "Deccan Chargers": "DEC",
  "Gujarat Lions": "GL",
  "Pune Warriors": "PW",
  "Pune Warriors India": "PWI",
  "Rising Pune Supergiant": "RPS",
  "Rising Pune Supergiants": "RPS",
  "Kochi Tuskers Kerala": "KTK",
};

const TEAM_ACCENT_VARS = {
  "Chennai Super Kings": "var(--ciq-team-csk)",
  "Mumbai Indians": "var(--ciq-team-mi)",
  "Royal Challengers Bengaluru": "var(--ciq-team-rcb)",
  "Royal Challengers Bangalore": "var(--ciq-team-rcb)",
  "Kolkata Knight Riders": "var(--ciq-team-kkr)",
  "Rajasthan Royals": "var(--ciq-team-rr)",
  "Delhi Capitals": "var(--ciq-team-dc)",
  "Delhi Daredevils": "var(--ciq-team-dc)",
  "Punjab Kings": "var(--ciq-team-pbks)",
  "Kings XI Punjab": "var(--ciq-team-pbks)",
  "Sunrisers Hyderabad": "var(--ciq-team-srh)",
  "Gujarat Titans": "var(--ciq-team-gt)",
  "Lucknow Super Giants": "var(--ciq-team-lsg)",
};

export function getInitials(name, maxChars = 2) {
  if (typeof name !== "string") return MISSING_VALUE;
  const cleaned = name.trim();
  if (!cleaned) return MISSING_VALUE;

  const words = cleaned.split(/\s+/).filter(Boolean);
  if (words.length >= 2) {
    return words
      .slice(0, maxChars)
      .map((word) => word[0]?.toUpperCase() ?? "")
      .join("");
  }

  return cleaned.slice(0, maxChars).toUpperCase();
}

export function getTeamMonogram(teamName) {
  if (typeof teamName !== "string") return MISSING_VALUE;
  const cleaned = teamName.trim();
  if (!cleaned) return MISSING_VALUE;

  return TEAM_MONOGRAMS[cleaned] ?? getInitials(cleaned, 2);
}

export function getTeamAccentVar(teamName) {
  if (typeof teamName !== "string") return null;
  return TEAM_ACCENT_VARS[teamName.trim()] ?? null;
}
