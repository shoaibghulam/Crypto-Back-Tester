// Sidebar route configuration (docs/03 §2). Icons are emoji placeholders to
// avoid an icon-lib dependency in the scaffold; swap for an icon set later.

export interface NavItem {
  label: string;
  href: string;
  icon: string;
  adminOnly?: boolean;
}

export const navItems: NavItem[] = [
  { label: "Dashboard", href: "/dashboard", icon: "▚" },
  { label: "Strategies", href: "/strategies", icon: "◆" },
  { label: "Backtests", href: "/backtests", icon: "▶" },
  { label: "Charts", href: "/charts", icon: "▤" },
  { label: "Reports", href: "/reports", icon: "▦" },
  { label: "Settings", href: "/settings", icon: "⚙" },
  { label: "Billing", href: "/billing", icon: "◈" },
  { label: "Admin", href: "/admin", icon: "★", adminOnly: true },
];
