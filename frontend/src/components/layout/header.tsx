"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronRight, Clapperboard, LogOut, Menu, Settings } from "lucide-react";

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
import { resolveNavMeta } from "@/components/navigation/nav-items";
import { humanizeEnum } from "@/lib/utils/format";
import { useAuth } from "@/providers/auth-provider";

interface HeaderProps {
  onOpenMobileMenu: () => void;
  onRequestLogout: () => void;
}

export function Header({ onOpenMobileMenu, onRequestLogout }: HeaderProps) {
  const pathname = usePathname();
  const navMeta = resolveNavMeta(pathname);
  const { session, activeWorkspace } = useAuth();
  const isContentPage = pathname === "/content" || pathname.startsWith("/content/");

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-border bg-[#faf8f4]/95 px-4 backdrop-blur-[2px] sm:px-6">
      <div className="flex min-w-0 items-center gap-3">
        <Button
          type="button"
          variant="ghost"
          size="icon"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="lg:hidden"
        >
          <Menu className="h-5 w-5" />
        </Button>

        <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 text-sm">
          <Link
            href="/dashboard"
            className="hidden max-w-[180px] truncate text-muted-foreground transition-colors hover:text-foreground sm:inline lg:max-w-[240px]"
          >
            {activeWorkspace?.name ?? "Workspace"}
          </Link>
          <ChevronRight className="hidden h-3.5 w-3.5 shrink-0 text-[#a39a8e] sm:inline" aria-hidden="true" />
          <span className="truncate font-medium text-foreground">{navMeta.label}</span>
        </nav>
      </div>

      <div className="flex shrink-0 items-center gap-2.5">
        {!isContentPage ? (
          <Button asChild variant="outline" size="sm" className="hidden md:inline-flex">
            <Link href="/content">
              <Clapperboard className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
              Content Studio
            </Link>
          </Button>
        ) : null}

        {session ? (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                type="button"
                variant="outline"
                size="sm"
                aria-label="Open account menu"
                className="gap-2 bg-card"
              >
                <span className="max-w-[140px] truncate text-xs font-medium text-foreground">
                  {session.user.full_name}
                </span>
                <Badge variant="neutral" className="hidden px-1.5 py-0 text-[10px] sm:inline-flex">
                  {humanizeEnum(activeWorkspace?.member_role ?? session.user.role)}
                </Badge>
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-56">
              <DropdownMenuLabel>
                <p className="text-xs font-semibold text-foreground">{session.user.full_name}</p>
                <p className="text-[11px] font-normal text-muted-foreground">{session.user.email}</p>
              </DropdownMenuLabel>
              <DropdownMenuSeparator />
              <DropdownMenuItem asChild>
                <Link href="/settings">
                  <Settings className="h-3.5 w-3.5 text-muted-foreground" />
                  Workspace & Services
                </Link>
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem
                onSelect={onRequestLogout}
                className="text-[#991b1b] focus:bg-[#fdf2f1] focus:text-[#7f1d1d]"
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign out
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        ) : null}
      </div>
    </header>
  );
}
