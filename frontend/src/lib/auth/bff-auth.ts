import { NextResponse, type NextRequest } from "next/server";

import {
  extractBackendErrorMessage,
  type BackendErrorPayload,
} from "@/lib/auth/auth-helpers";
import {
  ACCESS_TOKEN_COOKIE,
  WORKSPACE_ID_COOKIE,
  buildCookieOptions,
  getBackendBaseUrl,
  isHttpsRequest,
  resolveDefaultWorkspaceId,
} from "@/lib/auth/session";
import type { UserRead, WorkspaceRead } from "@/types/api";

interface BackendTokenResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
  user: UserRead;
  workspaces: WorkspaceRead[];
}

export async function handleAuthCookieProxy({
  request,
  backendPath,
  payload,
  fallbackErrorMessage,
}: {
  request: NextRequest;
  backendPath: "/api/v1/auth/login" | "/api/v1/auth/register";
  payload: unknown;
  fallbackErrorMessage: string;
}) {
  try {
    const clientForwardedFor = request.headers.get("x-forwarded-for");
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (clientForwardedFor) {
      headers["X-Forwarded-For"] = clientForwardedFor;
    }

    const backendRes = await fetch(`${getBackendBaseUrl()}${backendPath}`, {
      method: "POST",
      headers,
      body: JSON.stringify(payload),
      cache: "no-store",
    });

    const data = (await backendRes.json().catch(() => null)) as
      | BackendTokenResponse
      | BackendErrorPayload
      | null;

    if (!backendRes.ok || !data || !("access_token" in data)) {
      const normalized = extractBackendErrorMessage(
        data as BackendErrorPayload | null,
        fallbackErrorMessage,
      );
      return NextResponse.json(normalized, { status: backendRes.status || 401 });
    }

    const activeWorkspaceId = resolveDefaultWorkspaceId(data.workspaces);
    const maxAgeSeconds = Math.max(60, (data.expires_in_minutes || 480) * 60);

    const response = NextResponse.json(
      {
        user: data.user,
        workspaces: data.workspaces,
        activeWorkspaceId,
        expiresInMinutes: data.expires_in_minutes,
      },
      { status: backendRes.status },
    );

    const secureCookie = isHttpsRequest(request);
    response.cookies.set(
      ACCESS_TOKEN_COOKIE,
      data.access_token,
      buildCookieOptions(maxAgeSeconds, secureCookie),
    );
    if (activeWorkspaceId) {
      response.cookies.set(
        WORKSPACE_ID_COOKIE,
        activeWorkspaceId,
        buildCookieOptions(maxAgeSeconds, secureCookie),
      );
    }
    return response;
  } catch {
    return NextResponse.json(
      {
        detail: "Unable to reach the FastAPI backend authentication service.",
        setup_hint: "Ensure FastAPI is running on port 8000 and BACKEND_API_URL is reachable.",
      },
      { status: 503 },
    );
  }
}
