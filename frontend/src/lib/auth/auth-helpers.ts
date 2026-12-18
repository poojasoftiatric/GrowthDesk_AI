export interface BackendErrorDetailItem {
  msg?: string;
}

export interface BackendErrorPayload {
  detail?: string | BackendErrorDetailItem[];
  error_code?: string;
  setup_hint?: string;
}

export function buildCookieOptions(maxAgeSeconds?: number, secure = false) {
  return {
    httpOnly: true,
    sameSite: "lax" as const,
    secure,
    path: "/",
    ...(typeof maxAgeSeconds === "number" ? { maxAge: maxAgeSeconds } : {}),
  };
}

export function extractBackendErrorMessage(
  data: BackendErrorPayload | null,
  fallback: string,
): { detail: string; error_code?: string; setup_hint?: string } {
  if (!data) {
    return { detail: fallback };
  }
  let detail = fallback;
  if (typeof data.detail === "string" && data.detail.trim().length > 0) {
    detail = data.detail;
  } else if (Array.isArray(data.detail) && data.detail.length > 0) {
    const rawMsg = data.detail[0]?.msg ?? fallback;
    detail = rawMsg.replace(/^Value error,\s*/i, "");
  }
  return {
    detail,
    ...(data.error_code ? { error_code: data.error_code } : {}),
    ...(data.setup_hint ? { setup_hint: data.setup_hint } : {}),
  };
}

