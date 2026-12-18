import { cookies } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";

import {
  ACCESS_TOKEN_COOKIE,
  WORKSPACE_ID_COOKIE,
  buildCookieOptions,
  getBackendBaseUrl,
  isHttpsRequest,
} from "@/lib/auth/session";

const PUBLIC_BACKEND_PREFIXES = ["system/health", "system/capabilities", "auth/bootstrap-demo"];

function isSafePathSegments(segments: string[]): boolean {
  return (
    segments.length > 0 &&
    segments.every((seg) => seg.length > 0 && seg !== "." && seg !== ".." && !seg.includes("\\"))
  );
}

async function handleProxy(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path } = await context.params;
  if (!isSafePathSegments(path)) {
    return NextResponse.json({ detail: "Invalid API proxy path." }, { status: 400 });
  }

  const joinedPath = path.join("/");
  const isPublic = PUBLIC_BACKEND_PREFIXES.some((prefix) => joinedPath === prefix);
  const cookieStore = await cookies();
  const token = cookieStore.get(ACCESS_TOKEN_COOKIE)?.value;

  if (!token && !isPublic) {
    return NextResponse.json({ detail: "Authentication required." }, { status: 401 });
  }

  const headers = new Headers();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const workspaceHeader = request.headers.get("x-workspace-id") || cookieStore.get(WORKSPACE_ID_COOKIE)?.value;
  if (workspaceHeader) {
    headers.set("X-Workspace-Id", workspaceHeader);
  }

  const contentType = request.headers.get("content-type");
  if (contentType) {
    headers.set("Content-Type", contentType);
  }

  const targetUrl = `${getBackendBaseUrl()}/api/v1/${joinedPath}${request.nextUrl.search}`;
  const hasBody = !["GET", "HEAD"].includes(request.method.toUpperCase());
  const body = hasBody ? await request.text() : undefined;

  try {
    const upstream = await fetch(targetUrl, {
      method: request.method,
      headers,
      body: body && body.length > 0 ? body : undefined,
      signal: request.signal,
      cache: "no-store",
    });

    if (upstream.status === 204) {
      return new NextResponse(null, { status: 204 });
    }

    const upstreamText = await upstream.text();
    const upstreamContentType = upstream.headers.get("content-type") || "application/json";
    const response = new NextResponse(upstreamText, {
      status: upstream.status,
      headers: { "Content-Type": upstreamContentType },
    });

    if (upstream.status === 401 && !isPublic) {
      const secureCookie = isHttpsRequest(request);
      response.cookies.set(ACCESS_TOKEN_COOKIE, "", buildCookieOptions(0, secureCookie));
      response.cookies.set(WORKSPACE_ID_COOKIE, "", buildCookieOptions(0, secureCookie));
    }

    return response;
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") {
      return NextResponse.json({ detail: "Request aborted." }, { status: 499 });
    }
    return NextResponse.json(
      {
        detail: "FastAPI backend is unreachable.",
        setup_hint: "Start the backend server on http://localhost:8000 and verify PostgreSQL is running.",
      },
      { status: 503 },
    );
  }
}

export const GET = handleProxy;
export const POST = handleProxy;
export const PATCH = handleProxy;
export const PUT = handleProxy;
export const DELETE = handleProxy;
