import {
  BarChart3,
  GitCompareArrows,
  LayoutDashboard,
  Shield,
  Trophy,
  Users,
} from "lucide-react";

export const PRIMARY_NAV_ITEMS = [
  { label: "Dashboard", to: "/", end: true, icon: LayoutDashboard },
  { label: "Players", to: "/players", end: false, icon: Users },
  { label: "Teams", to: "/teams", end: false, icon: Shield },
  { label: "Matches", to: "/matches", end: false, icon: Trophy },
  { label: "Analytics", to: "/analytics", end: true, icon: BarChart3 },
];

export const COMPARE_NAV_ITEMS = [
  {
    label: "Player Comparison",
    description: "Head-to-head batting stats",
    to: "/compare",
    icon: Users,
  },
  {
    label: "Team Comparison",
    description: "Franchise head-to-head record",
    to: "/team-comparison",
    icon: Shield,
  },
];

export const ALL_NAV_ITEMS = [
  ...PRIMARY_NAV_ITEMS,
  ...COMPARE_NAV_ITEMS.map(({ label, to, icon }) => ({
    label,
    to,
    end: true,
    icon,
    group: "Compare",
  })),
];

export const COMPARE_ICON = GitCompareArrows;

export function isCompareRouteActive(pathname) {
  return COMPARE_NAV_ITEMS.some(
    (item) => pathname === item.to || pathname.startsWith(`${item.to}/`),
  );
}
