import { cookies } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";

import {
  ACCESS_TOKEN_COOKIE,
  WORKSPACE_ID_COOKIE,
  buildCookieOptions,
  getBackendBaseUrl,
  isHttpsRequest,
  resolveDefaultWorkspaceId,
} from "@/lib/auth/session";
import type { UserRead, WorkspaceRead } from "@/types/api";

export async function GET(request: NextRequest) {
  const secureCookie = isHttpsRequest(request);
  const cookieStore = await cookies();
  const token = cookieStore.get(ACCESS_TOKEN_COOKIE)?.value;
  if (!token) {
    return NextResponse.json({ detail: "Not authenticated." }, { status: 401 });
  }

  try {
    const res = await fetch(`${getBackendBaseUrl()}/api/v1/auth/me`, {
      method: "GET",
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });

    if (res.status === 401) {
      const response = NextResponse.json({ detail: "Session expired." }, { status: 401 });
      response.cookies.set(ACCESS_TOKEN_COOKIE, "", buildCookieOptions(0, secureCookie));
      response.cookies.set(WORKSPACE_ID_COOKIE, "", buildCookieOptions(0, secureCookie));
      return response;
    }

    if (!res.ok) {
      const errBody = await res.json().catch(() => ({ detail: "Failed to verify session." }));
      return NextResponse.json(errBody, { status: res.status });
    }

    const data = (await res.json()) as { user: UserRead; workspaces: WorkspaceRead[] };
    const storedWs = cookieStore.get(WORKSPACE_ID_COOKIE)?.value;
    const activeWorkspaceId = resolveDefaultWorkspaceId(data.workspaces, storedWs);

    const response = NextResponse.json({
      user: data.user,
      workspaces: data.workspaces,
      activeWorkspaceId,
    });
    if (activeWorkspaceId && activeWorkspaceId !== storedWs) {
      response.cookies.set(
        WORKSPACE_ID_COOKIE,
        activeWorkspaceId,
        buildCookieOptions(480 * 60, secureCookie),
      );
    }
    return response;
  } catch {
    return NextResponse.json(
      {
        detail: "Backend service unreachable while checking session.",
        setup_hint: "Start the FastAPI backend on http://localhost:8000.",
      },
      { status: 503 },
    );
  }
}
