import * as React from "react";
import { redirect } from "next/navigation";

import { AppShell } from "@/components/layout/app-shell";
import { getServerSessionFromCookies } from "@/lib/auth/session";

export default async function DashboardLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const session = await getServerSessionFromCookies();
  if (!session) {
    redirect("/login");
  }

  return <AppShell>{children}</AppShell>;
}
