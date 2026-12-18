import { redirect } from "next/navigation";

import { getServerSessionFromCookies } from "@/lib/auth/session";

export default async function HomePage() {
  const session = await getServerSessionFromCookies();
  if (session) {
    redirect("/dashboard");
  }
  redirect("/login");
}
