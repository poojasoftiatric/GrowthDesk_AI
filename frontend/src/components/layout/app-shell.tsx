"use client";

import * as React from "react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { X } from "lucide-react";

import { ConfirmDialog } from "@/components/common/confirm-dialog";
import { Header } from "@/components/layout/header";
import { Sidebar } from "@/components/layout/sidebar";
import { useAuth } from "@/providers/auth-provider";

export function AppShell({ children }: { children: React.ReactNode }) {
  const { logout } = useAuth();
  const [collapsed, setCollapsed] = React.useState(false);
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const [logoutOpen, setLogoutOpen] = React.useState(false);
  const [isLoggingOut, setIsLoggingOut] = React.useState(false);

  const handleConfirmLogout = async () => {
    setIsLoggingOut(true);
    try {
      await logout();
    } finally {
      setIsLoggingOut(false);
      setLogoutOpen(false);
    }
  };

  return (
    <div className="flex min-h-screen bg-background lg:h-screen lg:overflow-hidden">
      {/* Desktop sidebar (lg+) */}
      <div className="hidden lg:flex lg:shrink-0">
        <Sidebar
          collapsed={collapsed}
          onToggleCollapse={() => setCollapsed((prev) => !prev)}
          onRequestLogout={() => setLogoutOpen(true)}
        />
      </div>

      {/* Mobile & tablet navigation drawer (< lg) */}
      <DialogPrimitive.Root open={mobileOpen} onOpenChange={setMobileOpen}>
        <DialogPrimitive.Portal>
          <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-[#1c1917]/40 lg:hidden" />
          <DialogPrimitive.Content
            aria-label="Mobile navigation"
            className="fixed inset-y-0 left-0 z-50 flex w-68 flex-col bg-[#f4f0e8] shadow-xl focus:outline-none lg:hidden"
          >
            <DialogPrimitive.Title className="sr-only">Navigation menu</DialogPrimitive.Title>
            <div className="relative h-full">
              <Sidebar
                collapsed={false}
                onToggleCollapse={() => setMobileOpen(false)}
                onRequestLogout={() => {
                  setMobileOpen(false);
                  setLogoutOpen(true);
                }}
                onNavigate={() => setMobileOpen(false)}
              />
              <DialogPrimitive.Close
                aria-label="Close navigation menu"
                className="absolute top-3.5 right-3 rounded-md p-1 text-muted-foreground hover:bg-[#e8e2d5] hover:text-foreground"
              >
                <X className="h-4 w-4" />
              </DialogPrimitive.Close>
            </div>
          </DialogPrimitive.Content>
        </DialogPrimitive.Portal>
      </DialogPrimitive.Root>

      {/* Main content region */}
      <div className="flex min-w-0 flex-1 flex-col lg:overflow-hidden">
        <Header
          onOpenMobileMenu={() => setMobileOpen(true)}
          onRequestLogout={() => setLogoutOpen(true)}
        />
        <main className="flex-1 px-4 py-5 sm:px-6 lg:overflow-y-auto lg:px-8 lg:py-6">
          <div className="mx-auto max-w-7xl space-y-6 lg:space-y-7">{children}</div>
        </main>
      </div>

      <ConfirmDialog
        open={logoutOpen}
        onOpenChange={setLogoutOpen}
        title="Sign out of GrowthDesk?"
        description="Your current session will end on this browser. You can sign back in anytime."
        confirmLabel="Sign out"
        variant="destructive"
        isPending={isLoggingOut}
        onConfirm={() => void handleConfirmLogout()}
      />
    </div>
  );
}
