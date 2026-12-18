import { NextResponse, type NextRequest } from "next/server";

import {
  ACCESS_TOKEN_COOKIE,
  WORKSPACE_ID_COOKIE,
  buildCookieOptions,
  isHttpsRequest,
} from "@/lib/auth/session";

export async function POST(request: NextRequest) {
  const secureCookie = isHttpsRequest(request);
  const response = NextResponse.json({ ok: true });
  response.cookies.set(ACCESS_TOKEN_COOKIE, "", buildCookieOptions(0, secureCookie));
  response.cookies.set(WORKSPACE_ID_COOKIE, "", buildCookieOptions(0, secureCookie));
  return response;
}
