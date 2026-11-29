import {
  BookOpen,
  CandlestickChart,
  LayoutDashboard,
  Radar,
  Settings,
  ShieldCheck,
  Wallet,
  Zap,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
  description: string;
}

export interface NavGroup {
  title: string;
  items: NavItem[];
}

export const navGroups: NavGroup[] = [
  {
    title: "Research",
    items: [
      { href: "/", label: "Overview", icon: LayoutDashboard, description: "Account and market snapshot" },
      { href: "/scanner", label: "Scanner", icon: Radar, description: "Automatic market scanning" },
      { href: "/analysis", label: "AI Analysis", icon: CandlestickChart, description: "Chart and AI breakdown" },
      { href: "/signals", label: "Signals", icon: Zap, description: "Active and historical setups" },
    ],
  },
  {
    title: "Execution",
    items: [
      { href: "/paper", label: "Paper Trading", icon: Wallet, description: "Simulated positions and fills" },
      { href: "/risk", label: "Risk", icon: ShieldCheck, description: "Limits and position sizing" },
      { href: "/journal", label: "Journal", icon: BookOpen, description: "Trade notes and review" },
    ],
  },
  {
    title: "System",
    items: [
      { href: "/settings", label: "Settings", icon: Settings, description: "Account, data and AI" },
    ],
  },
];

export function isActivePath(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}
