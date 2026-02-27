"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BarChart3,
  BookOpen,
  Home,
  LineChart,
  Settings,
  Shield,
  ShoppingCart,
  Activity,
  Briefcase,
} from "lucide-react";
import { cn } from "@/lib/utils";

const navItems = [
  {
    title: "概要",
    href: "/",
    icon: Home,
  },
  {
    title: "ポートフォリオ",
    href: "/portfolio",
    icon: Briefcase,
  },
  {
    title: "戦略",
    href: "/strategies",
    icon: LineChart,
  },
  {
    title: "注文",
    href: "/orders",
    icon: ShoppingCart,
  },
  {
    title: "マーケット",
    href: "/market",
    icon: BarChart3,
  },
  {
    title: "バックテスト",
    href: "/backtest",
    icon: BookOpen,
  },
  {
    title: "リスク管理",
    href: "/risk",
    icon: Shield,
  },
  {
    title: "設定",
    href: "/settings",
    icon: Settings,
  },
  {
    title: "システム監視",
    href: "/system",
    icon: Activity,
  },
];

export function Sidebar() {
  const pathname = usePathname() ?? "";

  return (
    <aside className="flex h-full w-64 flex-col border-r bg-sidebar">
      {/* ロゴ/タイトル エリア */}
      <div className="flex h-16 items-center border-b px-6">
        <Link href="/" className="flex items-center gap-2 font-semibold">
          <BarChart3 className="h-6 w-6 text-primary" />
          <span className="text-sm font-bold text-sidebar-foreground">
            Crypto Trading
          </span>
        </Link>
      </div>

      {/* ナビゲーション */}
      <nav className="flex-1 overflow-y-auto py-4" aria-label="メインナビゲーション">
        <ul className="space-y-1 px-3">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive =
              item.href === "/"
                ? pathname === "/"
                : pathname.startsWith(item.href);

            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  className={cn(
                    "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                    isActive
                      ? "bg-sidebar-accent text-sidebar-accent-foreground"
                      : "text-sidebar-foreground hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
                  )}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  {item.title}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      {/* フッターエリア */}
      <div className="border-t p-4">
        <p className="text-xs text-sidebar-foreground/60">
          Crypto Auto-Trading v0.1.0
        </p>
      </div>
    </aside>
  );
}
