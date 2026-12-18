import type {
  ApiErrorPayload,
  AssetKind,
  AssetRead,
  AssetUploadStatus,
  AssistantPendingActionRead,
  AssistantSessionRead,
  AssistantToolDefinitionRead,
  CampaignAnalyticsResponse,
  CampaignCreatorCreatePayload,
  CampaignCreatorRead,
  CampaignCreatorUpdatePayload,
  CampaignDetailRead,
  CampaignRead,
  CampaignStatus,
  CapabilitiesResponse,
  ClientSession,
  ContentAnalyticsResponse,
  ContentDetailRead,
  ContentGeneratePayload,
  ContentRead,
  ContentRevisionRead,
  ContentStatus,
  ContentTaskRead,
  ContentType,
  ContentUpdatePayload,
  CreatorAnalyticsResponse,
  CreatorPlatform,
  CreatorRead,
  CreatorStatus,
  DashboardSummaryResponse,
  DataOrigin,
  HealthResponse,
  KnowledgeCategory,
  KnowledgeDocStatus,
  KnowledgeDocumentRead,
  MarketingChannel,
  PaginatedResponse,
  RegisterPayload,
} from "@/types/api";

export class ApiError extends Error {
  status: number;
  errorCode: string;
  setupHint: string | null;

  constructor(message: string, status: number, errorCode = "api_error", setupHint: string | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.errorCode = errorCode;
    this.setupHint = setupHint;
  }
}

type UnauthorizedHandler = () => void;
let unauthorizedHandler: UnauthorizedHandler | null = null;

export function registerUnauthorizedHandler(handler: UnauthorizedHandler | null) {
  unauthorizedHandler = handler;
}

export function buildQueryString(params?: Record<string, string | number | boolean | null | undefined>): string {
  if (!params) return "";
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") {
      search.set(key, String(value));
    }
  }
  const encoded = search.toString();
  return encoded ? `?${encoded}` : "";
}

export function parseApiErrorPayload(status: number, body: ApiErrorPayload | null): ApiError {
  const rawDetail = (body as { detail?: unknown } | null)?.detail;
  let detailMessage = "";
  if (typeof rawDetail === "string") {
    detailMessage = rawDetail;
  } else if (Array.isArray(rawDetail) && rawDetail.length > 0) {
    const first = rawDetail[0] as { msg?: unknown } | undefined;
    if (typeof first?.msg === "string") {
      detailMessage = first.msg.replace(/^Value error,\s*/i, "");
    }
  }
  const message =
    detailMessage ||
    (status === 503
      ? "Required backend or external integration is currently unavailable."
      : `Request failed with status ${status}.`);
  return new ApiError(message, status, body?.error_code ?? "api_error", body?.setup_hint ?? null);
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  workspaceId?: string;
  signal?: AbortSignal;
  skipUnauthorizedRedirect?: boolean;
}

async function requestJson<T>(url: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (options.workspaceId) {
    headers["X-Workspace-Id"] = options.workspaceId;
  }

  const res = await fetch(url, {
    method: options.method ?? "GET",
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    signal: options.signal,
    credentials: "same-origin",
  });

  if (res.status === 204) {
    return undefined as T;
  }

  const payload = (await res.json().catch(() => null)) as ApiErrorPayload | T | null;

  if (!res.ok) {
    if (res.status === 401 && !options.skipUnauthorizedRedirect && unauthorizedHandler) {
      unauthorizedHandler();
    }
    throw parseApiErrorPayload(res.status, (payload as ApiErrorPayload | null) ?? null);
  }

  return payload as T;
}

function proxyUrl(path: string, params?: Record<string, string | number | boolean | null | undefined>): string {
  const normalized = path.replace(/^\/+/, "");
  return `/api/proxy/${normalized}${buildQueryString(params)}`;
}

export const authApi = {
  login(email: string, password: string): Promise<ClientSession & { expiresInMinutes: number }> {
    return requestJson("/api/auth/login", {
      method: "POST",
      body: { email, password },
      skipUnauthorizedRedirect: true,
    });
  },
  register(payload: RegisterPayload): Promise<ClientSession & { expiresInMinutes: number }> {
    return requestJson("/api/auth/register", {
      method: "POST",
      body: payload,
      skipUnauthorizedRedirect: true,
    });
  },
  logout(): Promise<{ ok: boolean }> {
    return requestJson("/api/auth/logout", {
      method: "POST",
      skipUnauthorizedRedirect: true,
    });
  },
  getSession(signal?: AbortSignal): Promise<ClientSession> {
    return requestJson("/api/auth/session", { signal, skipUnauthorizedRedirect: true });
  },
  switchWorkspace(workspaceId: string): Promise<{ activeWorkspaceId: string }> {
    return requestJson("/api/auth/workspace", {
      method: "POST",
      body: { workspaceId },
    });
  },
  bootstrapDemo(): Promise<{ status: string; demo_mode: boolean }> {
    return requestJson(proxyUrl("auth/bootstrap-demo"), {
      method: "POST",
      skipUnauthorizedRedirect: true,
    });
  },
};

export const systemApi = {
  getCapabilities(probeExternal = false, signal?: AbortSignal): Promise<CapabilitiesResponse> {
    return requestJson(proxyUrl("system/capabilities", { probe_external: probeExternal }), { signal });
  },
  getHealth(probeExternal = true, signal?: AbortSignal): Promise<HealthResponse> {
    return requestJson(proxyUrl("system/health", { probe_external: probeExternal }), { signal });
  },
};

export const dashboardApi = {
  getSummary(
    workspaceId: string,
    params?: { data_origin?: DataOrigin; days?: number },
    signal?: AbortSignal,
  ): Promise<DashboardSummaryResponse> {
    return requestJson(proxyUrl("dashboard/summary", params), { workspaceId, signal });
  },
  getCampaignAnalytics(
    workspaceId: string,
    params?: {
      status?: CampaignStatus;
      channel?: MarketingChannel;
      data_origin?: DataOrigin;
      page?: number;
      page_size?: number;
    },
    signal?: AbortSignal,
  ): Promise<CampaignAnalyticsResponse> {
    return requestJson(proxyUrl("analytics/campaigns", params), { workspaceId, signal });
  },
  getContentAnalytics(
    workspaceId: string,
    params?: { data_origin?: DataOrigin },
    signal?: AbortSignal,
  ): Promise<ContentAnalyticsResponse> {
    return requestJson(proxyUrl("analytics/content", params), { workspaceId, signal });
  },
  getCreatorAnalytics(
    workspaceId: string,
    params?: { platform?: CreatorPlatform; status?: CreatorStatus; data_origin?: DataOrigin },
    signal?: AbortSignal,
  ): Promise<CreatorAnalyticsResponse> {
    return requestJson(proxyUrl("analytics/creators", params), { workspaceId, signal });
  },
};

export const campaignsApi = {
  list(
    workspaceId: string,
    params?: {
      status?: CampaignStatus;
      channel?: MarketingChannel;
      data_origin?: DataOrigin;
      search?: string;
      page?: number;
      page_size?: number;
    },
    signal?: AbortSignal,
  ): Promise<PaginatedResponse<CampaignRead>> {
    return requestJson(proxyUrl("campaigns", params), { workspaceId, signal });
  },
  getDetail(workspaceId: string, campaignId: string, signal?: AbortSignal): Promise<CampaignDetailRead> {
    return requestJson(proxyUrl(`campaigns/${campaignId}`), { workspaceId, signal });
  },
  assignCreator(
    workspaceId: string,
    campaignId: string,
    payload: CampaignCreatorCreatePayload,
  ): Promise<CampaignCreatorRead> {
    return requestJson(proxyUrl(`campaigns/${campaignId}/creators`), {
      method: "POST",
      body: payload,
      workspaceId,
    });
  },
  updateAssignment(
    workspaceId: string,
    campaignId: string,
    assignmentId: string,
    payload: CampaignCreatorUpdatePayload,
  ): Promise<CampaignCreatorRead> {
    return requestJson(proxyUrl(`campaigns/${campaignId}/creators/${assignmentId}`), {
      method: "PATCH",
      body: payload,
      workspaceId,
    });
  },
};

export const assetsApi = {
  list(
    workspaceId: string,
    params?: {
      asset_kind?: AssetKind;
      upload_status?: AssetUploadStatus;
      campaign_id?: string;
      data_origin?: DataOrigin;
      page?: number;
      page_size?: number;
    },
    signal?: AbortSignal,
  ): Promise<PaginatedResponse<AssetRead>> {
    return requestJson(proxyUrl("assets", params), { workspaceId, signal });
  },
};

export const creatorsApi = {
  list(
    workspaceId: string,
    params?: {
      platform?: CreatorPlatform;
      status?: CreatorStatus;
      niche?: string;
      search?: string;
      page?: number;
      page_size?: number;
    },
    signal?: AbortSignal,
  ): Promise<PaginatedResponse<CreatorRead>> {
    return requestJson(proxyUrl("creators", params), { workspaceId, signal });
  },
};

export const knowledgeApi = {
  listDocuments(
    workspaceId: string,
    params?: {
      status?: KnowledgeDocStatus;
      category?: KnowledgeCategory;
      filename?: string;
      data_origin?: DataOrigin;
      page?: number;
      page_size?: number;
    },
    signal?: AbortSignal,
  ): Promise<PaginatedResponse<KnowledgeDocumentRead>> {
    return requestJson(proxyUrl("knowledge/documents", params), { workspaceId, signal });
  },
};

export const contentApi = {
  list(
    workspaceId: string,
    params?: {
      status?: ContentStatus;
      content_type?: ContentType;
      campaign_id?: string;
      platform?: string;
      data_origin?: DataOrigin;
      search?: string;
      page?: number;
      page_size?: number;
    },
    signal?: AbortSignal,
  ): Promise<PaginatedResponse<ContentRead>> {
    return requestJson(proxyUrl("content", params), { workspaceId, signal });
  },
  getDetail(workspaceId: string, contentId: string, signal?: AbortSignal): Promise<ContentDetailRead> {
    return requestJson(proxyUrl(`content/${contentId}`), { workspaceId, signal });
  },
  listRevisions(
    workspaceId: string,
    contentId: string,
    signal?: AbortSignal,
  ): Promise<ContentRevisionRead[]> {
    return requestJson(proxyUrl(`content/${contentId}/revisions`), { workspaceId, signal });
  },
  generate(workspaceId: string, payload: ContentGeneratePayload): Promise<ContentRead> {
    return requestJson(proxyUrl("content/generate"), {
      method: "POST",
      body: payload,
      workspaceId,
    });
  },
  update(workspaceId: string, contentId: string, payload: ContentUpdatePayload): Promise<ContentRead> {
    return requestJson(proxyUrl(`content/${contentId}`), {
      method: "PATCH",
      body: payload,
      workspaceId,
    });
  },
  submitReview(workspaceId: string, contentId: string): Promise<ContentRead> {
    return requestJson(proxyUrl(`content/${contentId}/submit-review`), {
      method: "POST",
      workspaceId,
    });
  },
  approve(workspaceId: string, contentId: string, reviewNotes?: string): Promise<ContentRead> {
    return requestJson(proxyUrl(`content/${contentId}/approve`), {
      method: "POST",
      body: reviewNotes ? { review_notes: reviewNotes } : {},
      workspaceId,
    });
  },
  requestChanges(workspaceId: string, contentId: string, reviewNotes: string): Promise<ContentRead> {
    return requestJson(proxyUrl(`content/${contentId}/request-changes`), {
      method: "POST",
      body: { review_notes: reviewNotes },
      workspaceId,
    });
  },
  archive(workspaceId: string, contentId: string): Promise<ContentRead> {
    return requestJson(proxyUrl(`content/${contentId}/archive`), {
      method: "POST",
      workspaceId,
    });
  },
  publish(workspaceId: string, contentId: string, publishTarget: string): Promise<ContentRead> {
    return requestJson(proxyUrl(`content/${contentId}/publish`), {
      method: "POST",
      body: { publish_target: publishTarget },
      workspaceId,
    });
  },
  delete(workspaceId: string, contentId: string): Promise<void> {
    return requestJson(proxyUrl(`content/${contentId}`), {
      method: "DELETE",
      workspaceId,
    });
  },
  listTasks(
    workspaceId: string,
    params?: { page?: number; page_size?: number },
    signal?: AbortSignal,
  ): Promise<PaginatedResponse<ContentTaskRead>> {
    return requestJson(proxyUrl("content/tasks", params), { workspaceId, signal });
  },
};

export const assistantApi = {
  listTools(workspaceId: string, signal?: AbortSignal): Promise<AssistantToolDefinitionRead[]> {
    return requestJson(proxyUrl("assistant/tools"), { workspaceId, signal });
  },
  listSessions(
    workspaceId: string,
    params?: { page?: number; page_size?: number },
    signal?: AbortSignal,
  ): Promise<PaginatedResponse<AssistantSessionRead>> {
    return requestJson(proxyUrl("assistant/sessions", params), { workspaceId, signal });
  },
  listPendingActions(
    workspaceId: string,
    params?: { status?: string; page?: number; page_size?: number },
    signal?: AbortSignal,
  ): Promise<PaginatedResponse<AssistantPendingActionRead>> {
    return requestJson(proxyUrl("assistant/actions/pending", params), { workspaceId, signal });
  },
};
