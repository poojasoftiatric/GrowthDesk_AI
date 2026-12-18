import { NextResponse, type NextRequest } from "next/server";

import { handleAuthCookieProxy } from "@/lib/auth/bff-auth";
import { loginSchema } from "@/lib/validations/auth";

export async function POST(request: NextRequest) {
  let rawBody: unknown;
  try {
    rawBody = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid JSON login payload." }, { status: 400 });
  }

  const parsed = loginSchema.safeParse(rawBody);
  if (!parsed.success) {
    return NextResponse.json(
      { detail: parsed.error.issues[0]?.message ?? "Invalid login credentials." },
      { status: 422 },
    );
  }

  return handleAuthCookieProxy({
    request,
    backendPath: "/api/v1/auth/login",
    payload: parsed.data,
    fallbackErrorMessage: "Authentication failed.",
  });
}
