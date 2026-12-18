import { cookies } from "next/headers";

import { buildCookieOptions } from "@/lib/auth/auth-helpers";
import type { UserRead, WorkspaceRead } from "@/types/api";

export { buildCookieOptions };

export const ACCESS_TOKEN_COOKIE = "gd_access_token";
export const WORKSPACE_ID_COOKIE = "gd_workspace_id";

export function getBackendBaseUrl(): string {
  const configured = process.env.BACKEND_API_URL?.trim();
  return (configured && configured.length > 0 ? configured : "http://127.0.0.1:8000").replace(
    /\/+$/,
    "",
  );
}

export function isHttpsRequest(request?: {
  headers: { get(name: string): string | null };
  nextUrl?: { protocol: string };
}): boolean {
  if (!request) return false;
  const forwardedProto = request.headers.get("x-forwarded-proto");
  if (forwardedProto) {
    return forwardedProto.split(",")[0]?.trim().toLowerCase() === "https";
  }
  return request.nextUrl?.protocol === "https:";
}

export function resolveDefaultWorkspaceId(
  workspaces: WorkspaceRead[],
  preferredWorkspaceId?: string | null,
): string {
  if (preferredWorkspaceId) {
    const match = workspaces.find((ws) => ws.id === preferredWorkspaceId);
    if (match) return match.id;
  }
  const demoWs = workspaces.find((ws) => ws.is_demo);
  if (demoWs) return demoWs.id;
  return workspaces[0]?.id ?? "";
}

export async function getServerSessionFromCookies(): Promise<{
  token: string;
  workspaceId: string;
  user: UserRead;
  workspaces: WorkspaceRead[];
} | null> {
  const cookieStore = await cookies();
  const token = cookieStore.get(ACCESS_TOKEN_COOKIE)?.value;
  if (!token) {
    return null;
  }

  try {
    const res = await fetch(`${getBackendBaseUrl()}/api/v1/auth/me`, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${token}`,
      },
      cache: "no-store",
    });
    if (!res.ok) {
      return null;
    }
    const data = (await res.json()) as { user: UserRead; workspaces: WorkspaceRead[] };
    const storedWs = cookieStore.get(WORKSPACE_ID_COOKIE)?.value;
    const activeWs = resolveDefaultWorkspaceId(data.workspaces, storedWs);
    return {
      token,
      workspaceId: activeWs,
      user: data.user,
      workspaces: data.workspaces,
    };
  } catch {
    return null;
  }
}
