"use client";

import * as React from "react";
import { usePathname, useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { authApi, registerUnauthorizedHandler } from "@/lib/api/client";
import type { ClientSession, WorkspaceRead } from "@/types/api";

interface AuthContextValue {
  session: ClientSession | null;
  activeWorkspace: WorkspaceRead | null;
  isLoading: boolean;
  refreshSession: () => Promise<void>;
  setSessionData: (next: ClientSession) => void;
  switchWorkspace: (workspaceId: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = React.createContext<AuthContextValue | null>(null);

export function AuthProvider({
  initialSession,
  children,
}: {
  initialSession: ClientSession | null;
  children: React.ReactNode;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const queryClient = useQueryClient();
  const [session, setSession] = React.useState<ClientSession | null>(initialSession);
  const [isLoading, setIsLoading] = React.useState(false);

  const handleUnauthorized = React.useCallback(() => {
    setSession(null);
    queryClient.clear();
    if (pathname !== "/login" && pathname !== "/signup") {
      toast.error("Your session expired. Please sign in again.");
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    }
  }, [pathname, queryClient, router]);

  React.useEffect(() => {
    registerUnauthorizedHandler(handleUnauthorized);
    return () => registerUnauthorizedHandler(null);
  }, [handleUnauthorized]);

  const refreshSession = React.useCallback(async () => {
    setIsLoading(true);
    try {
      const next = await authApi.getSession();
      setSession(next);
    } catch {
      setSession(null);
    } finally {
      setIsLoading(false);
    }
  }, []);

  const setSessionData = React.useCallback((next: ClientSession) => {
    setSession(next);
  }, []);

  const switchWorkspace = React.useCallback(
    async (workspaceId: string) => {
      if (!session || workspaceId === session.activeWorkspaceId) return;
      const result = await authApi.switchWorkspace(workspaceId);
      setSession((prev) =>
        prev ? { ...prev, activeWorkspaceId: result.activeWorkspaceId } : prev,
      );
      await queryClient.invalidateQueries();
      const target = session.workspaces.find((ws) => ws.id === result.activeWorkspaceId);
      toast.success(`Switched workspace to ${target?.name ?? "selected workspace"}.`);
      router.refresh();
    },
    [queryClient, router, session],
  );

  const logout = React.useCallback(async () => {
    try {
      await authApi.logout();
    } finally {
      setSession(null);
      queryClient.clear();
      router.replace("/login");
      router.refresh();
    }
  }, [queryClient, router]);

  const activeWorkspace = React.useMemo(() => {
    if (!session) return null;
    return (
      session.workspaces.find((ws) => ws.id === session.activeWorkspaceId) ??
      session.workspaces[0] ??
      null
    );
  }, [session]);

  const value = React.useMemo<AuthContextValue>(
    () => ({
      session,
      activeWorkspace,
      isLoading,
      refreshSession,
      setSessionData,
      switchWorkspace,
      logout,
    }),
    [activeWorkspace, isLoading, logout, refreshSession, session, setSessionData, switchWorkspace],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = React.useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider.");
  }
  return ctx;
}
