import { useState } from "react";
import { getTeamAccentVar, getTeamMonogram } from "../../utils/identity";
import { getTeamLogo } from "../../utils/teamLogos";
import { formatStat } from "../../utils/errors";

const SIZES = {
  xs: { box: "h-6 w-6", text: "text-[10px]", px: 24, pad: "p-[1px]" },
  sm: { box: "h-8 w-8", text: "text-[11px]", px: 32, pad: "p-0.5" },
  md: { box: "h-10 w-10", text: "text-xs", px: 40, pad: "p-0.5" },
  lg: { box: "h-14 w-14", text: "text-sm", px: 56, pad: "p-1" },
  xl: { box: "h-20 w-20", text: "text-base", px: 80, pad: "p-1.5" },
};

function TeamBadge({
  teamName,
  size = "md",
  showName = false,
  loading = "eager",
  className = "",
  nameClassName = "",
}) {
  const logoSrc = getTeamLogo(teamName);
  const [failedSrc, setFailedSrc] = useState(null);
  const showLogo = Boolean(logoSrc) && failedSrc !== logoSrc;
  const monogram = getTeamMonogram(teamName);
  const accentVar = getTeamAccentVar(teamName);
  const sizeConfig = SIZES[size] ?? SIZES.md;
  const label = formatStat(teamName);

  const emblem = showLogo ? (
    <span
      aria-hidden={showName ? "true" : undefined}
      className={`inline-flex shrink-0 items-center justify-center overflow-hidden rounded-md border border-border-subtle bg-white ${sizeConfig.box} ${sizeConfig.pad}`}
    >
      <img
        src={logoSrc}
        alt={showName ? "" : label}
        width={sizeConfig.px}
        height={sizeConfig.px}
        loading={loading}
        decoding="async"
        onError={() => setFailedSrc(logoSrc)}
        className="h-full w-full object-contain"
      />
    </span>
  ) : (
    <span
      role={showName ? undefined : "img"}
      aria-label={showName ? undefined : typeof teamName === "string" && teamName.trim() ? teamName : "Unknown team"}
      aria-hidden={showName ? "true" : undefined}
      className={`inline-flex shrink-0 select-none items-center justify-center rounded-md border border-border-subtle bg-surface-container font-mono font-bold text-on-surface ${sizeConfig.box} ${sizeConfig.text}`}
      style={accentVar ? { borderBottomColor: accentVar, borderBottomWidth: "2px" } : undefined}
    >
      {monogram}
    </span>
  );

  if (!showName) {
    return emblem;
  }

  return (
    <span className={`inline-flex min-w-0 items-center gap-2.5 ${className}`}>
      {emblem}
      <span className={`truncate font-medium text-on-surface ${nameClassName}`}>
        {label}
      </span>
    </span>
  );
}

export default TeamBadge;
