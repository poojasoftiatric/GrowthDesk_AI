"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Check, ChevronsUpDown, LogOut, PanelLeftClose, PanelLeftOpen } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { NAV_SECTIONS } from "@/components/navigation/nav-items";
import { cn } from "@/lib/utils/cn";
import { humanizeEnum } from "@/lib/utils/format";
import { useAuth } from "@/providers/auth-provider";

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  onRequestLogout: () => void;
  onNavigate?: () => void;
}

export function BrandMark({ inverse = false }: { inverse?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <div
        className={cn(
          "flex h-7 w-7 shrink-0 items-center justify-center rounded-md border text-xs font-semibold tracking-tight",
          inverse
            ? "border-[#faf8f4]/25 bg-[#faf8f4]/10 text-[#faf8f4]"
            : "border-[#143426] bg-primary text-primary-foreground",
        )}
      >
        G
      </div>
      <div className="flex flex-col leading-none">
        <span
          className={cn(
            "font-editorial text-[15px] font-medium tracking-tight",
            inverse ? "text-[#faf8f4]" : "text-foreground",
          )}
        >
          GrowthDesk
        </span>
        <span
          className={cn(
            "mt-0.5 text-[10px] font-medium tracking-[0.11em] uppercase",
            inverse ? "text-[#d5dfd8]" : "text-muted-foreground",
          )}
        >
          Organic Studio
        </span>
      </div>
    </div>
  );
}

export function Sidebar({
  collapsed,
  onToggleCollapse,
  onRequestLogout,
  onNavigate,
}: SidebarProps) {
  const pathname = usePathname();
  const { session, activeWorkspace, switchWorkspace } = useAuth();
  const [switchingId, setSwitchingId] = React.useState<string | null>(null);

  const handleWorkspaceChange = async (workspaceId: string) => {
    setSwitchingId(workspaceId);
    try {
      await switchWorkspace(workspaceId);
      onNavigate?.();
    } finally {
      setSwitchingId(null);
    }
  };

  const initials = React.useMemo(() => {
    const name = session?.user.full_name?.trim() || "U";
    return name
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part.charAt(0).toUpperCase())
      .join("");
  }, [session?.user.full_name]);

  return (
    <aside
      aria-label="Primary sidebar navigation"
      className={cn(
        "flex h-full flex-col border-r border-border bg-[#f4f0e8] transition-[width] duration-150",
        collapsed ? "w-16" : "w-64",
      )}
    >
      {/* Top brand + collapse control */}
      <div
        className={cn(
          "flex h-14 items-center border-b border-border px-3.5",
          collapsed ? "justify-center" : "justify-between",
        )}
      >
        {!collapsed ? <BrandMark /> : null}
        <Button
          type="button"
          variant="ghost"
          size="icon"
          onClick={onToggleCollapse}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="h-8 w-8 text-muted-foreground hover:bg-[#e8e2d5]"
        >
          {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
        </Button>
      </div>

      {/* Workspace selector */}
      {!collapsed && session ? (
        <div className="border-b border-border p-3">
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <button
                type="button"
                aria-label="Select workspace"
                className="flex w-full items-center justify-between rounded-md border border-border bg-card px-2.5 py-2 text-left transition-colors hover:bg-[#fcfaf5] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <span className="truncate text-xs font-semibold text-foreground">
                      {activeWorkspace?.name ?? "Select Workspace"}
                    </span>
                    {activeWorkspace?.is_demo ? (
                      <Badge variant="outline" className="px-1.5 py-0 text-[10px]">
                        Demo
                      </Badge>
                    ) : null}
                  </div>
                  <p className="mt-0.5 truncate text-[11px] text-muted-foreground">
                    {humanizeEnum(activeWorkspace?.member_role)}
                  </p>
                </div>
                <ChevronsUpDown className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
              </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" className="w-58">
              <DropdownMenuLabel>Workspaces</DropdownMenuLabel>
              <DropdownMenuSeparator />
              {session.workspaces.map((ws) => {
                const isActive = ws.id === activeWorkspace?.id;
                return (
                  <DropdownMenuItem
                    key={ws.id}
                    disabled={switchingId !== null}
                    onSelect={() => void handleWorkspaceChange(ws.id)}
                    className="flex items-center justify-between"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-xs font-medium text-foreground">{ws.name}</p>
                      <p className="text-[11px] text-muted-foreground">
                        {ws.is_demo ? "Demo workspace" : "Team workspace"} ·{" "}
                        {humanizeEnum(ws.member_role)}
                      </p>
                    </div>
                    {isActive ? <Check className="h-3.5 w-3.5 shrink-0 text-primary" /> : null}
                  </DropdownMenuItem>
                );
              })}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      ) : null}

      {/* Grouped studio navigation */}
      <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4" aria-label="Module navigation">
        {NAV_SECTIONS.map((section) => (
          <div key={section.id} className="space-y-1">
            {!collapsed ? (
              <p className="px-2.5 pb-1 text-[10px] font-semibold tracking-[0.12em] text-[#837a6e] uppercase">
                {section.label}
              </p>
            ) : null}
            {section.items.map((item) => {
              const isActive = pathname === item.href || pathname.startsWith(`${item.href}/`);
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={onNavigate}
                  title={collapsed ? item.label : undefined}
                  aria-current={isActive ? "page" : undefined}
                  className={cn(
                    "group flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    isActive
                      ? "bg-[#e7efe8] font-medium text-[#143426] shadow-[inset_2px_0_0_#1b4332]"
                      : "text-[#4f4840] hover:bg-[#ebe5d9] hover:text-foreground",
                    collapsed && "justify-center px-2 shadow-none",
                  )}
                >
                  <Icon
                    className={cn(
                      "h-4 w-4 shrink-0",
                      isActive ? "text-primary" : "text-[#756c61] group-hover:text-foreground",
                    )}
                    aria-hidden="true"
                  />
                  {!collapsed ? <span className="truncate">{item.label}</span> : null}
                </Link>
              );
            })}
          </div>
        ))}
      </nav>

      {/* Bottom user profile area */}
      {session ? (
        <div className="border-t border-border p-3">
          <div
            className={cn(
              "flex items-center gap-2.5 rounded-md px-1.5 py-1",
              collapsed && "justify-center px-0",
            )}
          >
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-border bg-card text-xs font-semibold text-foreground">
              {initials}
            </div>
            {!collapsed ? (
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-medium text-foreground">
                  {session.user.full_name}
                </p>
                <p className="truncate text-[11px] text-muted-foreground">{session.user.email}</p>
              </div>
            ) : null}
            {!collapsed ? (
              <Button
                type="button"
                variant="ghost"
                size="icon"
                aria-label="Sign out"
                onClick={onRequestLogout}
                className="h-7 w-7 shrink-0 text-muted-foreground hover:bg-[#e8e2d5] hover:text-[#991b1b]"
              >
                <LogOut className="h-3.5 w-3.5" />
              </Button>
            ) : null}
          </div>
        </div>
      ) : null}
    </aside>
  );
}
