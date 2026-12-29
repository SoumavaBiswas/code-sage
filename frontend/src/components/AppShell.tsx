"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BookOpen,
  Bookmark,
  FolderGit2,
  GraduationCap,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Plus,
  Settings,
  Sparkles,
  Sun,
  X,
} from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { useTheme } from "@/components/ThemeProvider";
import { Badge, Button } from "@/components/ui/primitives";
import { cn, difficultyBadgeVariant } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/projects", label: "My Projects", icon: FolderGit2 },
  { href: "/learning-paths", label: "Learning Paths", icon: GraduationCap },
  { href: "/glossary", label: "Glossary", icon: BookOpen },
  { href: "/bookmarks", label: "Bookmarks", icon: Bookmark },
  { href: "/history", label: "Learning History", icon: History },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      {/* Sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-60 flex-col border-r border-border bg-card/80 backdrop-blur-md transition-transform lg:static lg:translate-x-0",
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        )}
      >
        <div className="flex h-14 items-center justify-between border-b border-border px-4">
          <Link href="/" className="flex items-center gap-2.5 font-semibold tracking-tight">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-primary-foreground shadow-sm">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <span className="text-base font-bold">CodeSage</span>
              <span className="block text-[10px] font-medium uppercase tracking-wider text-muted-foreground">
                AI Codebase Tutor
              </span>
            </div>
          </Link>
          <button
            className="rounded-md p-1 text-muted-foreground hover:bg-secondary lg:hidden"
            onClick={() => setMobileOpen(false)}
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="p-3">
          <Button
            className="w-full justify-start"
            size="sm"
            onClick={() => {
              setMobileOpen(false);
              router.push("/projects/new");
            }}
          >
            <Plus className="h-4 w-4" />
            Connect Codebase
          </Button>
        </div>

        <nav className="flex-1 space-y-1 px-2.5 py-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/"
                ? pathname === "/"
                : pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={cn(
                  "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                  active
                    ? "bg-primary/12 text-primary"
                    : "text-muted-foreground hover:bg-secondary/70 hover:text-foreground"
                )}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-border p-3 space-y-2.5">
          {user && (
            <div className="flex items-center justify-between rounded-lg bg-secondary/60 px-2.5 py-2">
              <div className="min-w-0">
                <p className="truncate text-xs font-semibold">{user.full_name || user.username}</p>
                <p className="truncate text-[11px] text-muted-foreground">{user.email}</p>
              </div>
              <Badge className={cn("capitalize text-[10px]", difficultyBadgeVariant(user.default_difficulty))}>
                {user.default_difficulty}
              </Badge>
            </div>
          )}
          <div className="flex items-center justify-between gap-2">
            <Button variant="ghost" size="xs" onClick={toggleTheme} className="flex-1 justify-start">
              {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
              {theme === "dark" ? "Light Mode" : "Dark Mode"}
            </Button>
            {user && (
              <Button
                variant="ghost"
                size="xs"
                onClick={() => {
                  logout();
                  router.push("/auth");
                }}
                title="Sign out"
              >
                <LogOut className="h-3.5 w-3.5" />
              </Button>
            )}
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-12 items-center justify-between border-b border-border bg-background/85 px-4 backdrop-blur lg:hidden">
          <button
            className="rounded-md p-1.5 text-muted-foreground hover:bg-secondary"
            onClick={() => setMobileOpen(true)}
          >
            <Menu className="h-5 w-5" />
          </button>
          <span className="font-semibold text-sm">CodeSage</span>
          <button
            className="rounded-md p-1.5 text-muted-foreground hover:bg-secondary"
            onClick={toggleTheme}
          >
            {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </header>

        <main className="flex-1 min-w-0">{children}</main>
      </div>
    </div>
  );
}
