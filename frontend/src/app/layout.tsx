import * as React from "react";
import type { Metadata } from "next";
import { Toaster } from "sonner";

import { getServerSessionFromCookies } from "@/lib/auth/session";
import { AuthProvider } from "@/providers/auth-provider";
import { QueryProvider } from "@/providers/query-provider";
import type { ClientSession } from "@/types/api";
import "./globals.css";

export const metadata: Metadata = {
  title: "GrowthDesk — Organic Growth, From Idea to Impact.",
  description:
    "Creative marketing operations studio for organic video strategy, creator collaboration, brand-grounded content, and measurable growth.",
};

export default async function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const serverSession = await getServerSessionFromCookies();
  const initialSession: ClientSession | null = serverSession
    ? {
        user: serverSession.user,
        workspaces: serverSession.workspaces,
        activeWorkspaceId: serverSession.workspaceId,
      }
    : null;

  return (
    <html lang="en">
      <body className="min-h-screen bg-background text-foreground antialiased">
        <QueryProvider>
          <AuthProvider initialSession={initialSession}>
            {children}
            <Toaster position="bottom-right" richColors closeButton />
          </AuthProvider>
        </QueryProvider>
      </body>
    </html>
  );
}
