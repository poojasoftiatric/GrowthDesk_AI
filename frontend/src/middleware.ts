import { NextResponse, type NextRequest } from "next/server";

import { ACCESS_TOKEN_COOKIE } from "@/lib/auth/session";

const PROTECTED_PREFIXES = [
  "/dashboard",
  "/campaigns",
  "/creators",
  "/knowledge",
  "/content",
  "/pipeline",
  "/analytics",
  "/assistant",
  "/settings",
];

export function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const isProtected = PROTECTED_PREFIXES.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`),
  );

  if (!isProtected) {
    return NextResponse.next();
  }

  const token = request.cookies.get(ACCESS_TOKEN_COOKIE)?.value;
  if (!token) {
    const loginUrl = new URL("/login", request.url);
    loginUrl.searchParams.set("next", pathname);
    return NextResponse.redirect(loginUrl);
  }

  return NextResponse.next();
}

export const config = {
  matcher: [
    "/dashboard/:path*",
    "/campaigns/:path*",
    "/creators/:path*",
    "/knowledge/:path*",
    "/content/:path*",
    "/pipeline/:path*",
    "/analytics/:path*",
    "/assistant/:path*",
    "/settings/:path*",
  ],
};
