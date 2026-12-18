import { cookies } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";
import { z } from "zod";

import {
  ACCESS_TOKEN_COOKIE,
  WORKSPACE_ID_COOKIE,
  buildCookieOptions,
  getBackendBaseUrl,
  isHttpsRequest,
} from "@/lib/auth/session";
import type { WorkspaceRead } from "@/types/api";

const workspaceSwitchSchema = z.object({
  workspaceId: z.string().uuid("Invalid workspace identifier."),
});

export async function POST(request: NextRequest) {
  const cookieStore = await cookies();
  const token = cookieStore.get(ACCESS_TOKEN_COOKIE)?.value;
  if (!token) {
    return NextResponse.json({ detail: "Not authenticated." }, { status: 401 });
  }

  const rawBody = await request.json().catch(() => null);
  const parsed = workspaceSwitchSchema.safeParse(rawBody);
  if (!parsed.success) {
    return NextResponse.json(
      { detail: parsed.error.issues[0]?.message ?? "Invalid workspace selection." },
      { status: 422 },
    );
  }

  try {
    const res = await fetch(`${getBackendBaseUrl()}/api/v1/workspaces`, {
      method: "GET",
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    if (!res.ok) {
      return NextResponse.json({ detail: "Unable to validate workspace membership." }, { status: res.status });
    }
    const workspaces = (await res.json()) as WorkspaceRead[];
    const target = workspaces.find((ws) => ws.id === parsed.data.workspaceId);
    if (!target) {
      return NextResponse.json(
        { detail: "You do not have membership in the selected workspace." },
        { status: 403 },
      );
    }

    const secureCookie = isHttpsRequest(request);
    const response = NextResponse.json({ activeWorkspaceId: target.id, workspace: target });
    response.cookies.set(WORKSPACE_ID_COOKIE, target.id, buildCookieOptions(480 * 60, secureCookie));
    return response;
  } catch {
    return NextResponse.json(
      { detail: "Unable to reach backend while switching workspace." },
      { status: 503 },
    );
  }
}
