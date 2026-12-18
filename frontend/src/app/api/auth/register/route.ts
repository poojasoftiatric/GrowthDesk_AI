import { NextResponse, type NextRequest } from "next/server";

import { handleAuthCookieProxy } from "@/lib/auth/bff-auth";
import { normalizeClientMobileNumber, registerSchema } from "@/lib/validations/auth";

export async function POST(request: NextRequest) {
  let rawBody: unknown;
  try {
    rawBody = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid JSON registration payload." }, { status: 400 });
  }

  const parsed = registerSchema.safeParse(rawBody);
  if (!parsed.success) {
    return NextResponse.json(
      { detail: parsed.error.issues[0]?.message ?? "Invalid registration details." },
      { status: 422 },
    );
  }

  const normalizedMobile = normalizeClientMobileNumber(parsed.data.mobile_number);
  if (!normalizedMobile) {
    return NextResponse.json(
      {
        detail:
          "Include a country code starting with '+' and 8 to 15 digits (e.g. +1 415 555 0192).",
      },
      { status: 422 },
    );
  }

  return handleAuthCookieProxy({
    request,
    backendPath: "/api/v1/auth/register",
    payload: {
      ...parsed.data,
      mobile_number: normalizedMobile,
    },
    fallbackErrorMessage: "Unable to create account.",
  });
}

