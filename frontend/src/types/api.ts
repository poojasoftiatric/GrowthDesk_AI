export type UserRole = "admin" | "marketing_team";
export type DataOrigin = "demo_seed" | "user_created";
export type IntegrationState = "connected" | "configured" | "not_configured" | "unavailable";

export type CampaignObjective = "brand_awareness" | "lead_gen" | "product_launch" | "retention";
export type CampaignStatus = "draft" | "active" | "paused" | "completed";
export type MarketingChannel =
  | "instagram"
  | "tiktok"
  | "youtube"
  | "linkedin"
  | "email"
  | "multi_channel";

export type CreatorPlatform = "instagram" | "tiktok" | "youtube" | "linkedin";
export type CreatorStatus = "prospect" | "outreach" | "active" | "paused";
export type DeliverableStatus = "assigned" | "briefed" | "in_review" | "published";
export type AssetKind = "document" | "image" | "video" | "export_report";
export type AssetUploadStatus = "pending" | "uploaded" | "failed";

export type KnowledgeCategory =
  | "brand_guidelines"
  | "product_docs"
  | "campaign_brief"
  | "competitor_intel"
  | "audience_persona";
export type KnowledgeSourceType = "pdf" | "docx" | "markdown" | "text";
export type KnowledgeDocStatus =
  | "pending_upload"
  | "uploaded"
  | "processing"
  | "ready_for_indexing"
  | "indexing"
  | "indexed"
  | "failed";

export type ContentType = "ad_copy" | "social_post" | "email_sequence" | "creator_brief" | "landing_hero";
export type ContentStatus = "draft" | "in_review" | "approved" | "published" | "archived";
export type ContentTaskStatus = "todo" | "in_progress" | "in_review" | "done" | "cancelled";
export type TaskPriority = "low" | "medium" | "high" | "urgent";
export type PendingActionStatus = "pending" | "confirmed" | "rejected" | "expired" | "failed";

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ApiErrorPayload {
  detail?: string;
  error_code?: string;
  setup_hint?: string;
}

export interface UserRead {
  id: string;
  email: string;
  full_name: string;
  first_name?: string | null;
  last_name?: string | null;
  mobile_number?: string | null;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface RegisterPayload {
  first_name: string;
  last_name: string;
  email: string;
  mobile_number: string;
  password: string;
  confirm_password: string;
}

export interface WorkspaceRead {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  pinecone_namespace: string;
  is_demo: boolean;
  member_role: UserRole;
}

export interface ClientSession {
  user: UserRead;
  workspaces: WorkspaceRead[];
  activeWorkspaceId: string;
}

export interface IntegrationStatus {
  name: string;
  configured: boolean;
  status: IntegrationState;
  message: string;
  setup_hint: string | null;
  latency_ms: number | null;
  details: Record<string, string | number | boolean | null>;
}

export interface ExternalPublishingCapability {
  connected: boolean;
  message: string;
}

export interface CapabilitiesResponse {
  app_name: string;
  environment: string;
  demo_mode_active: boolean;
  integrations: Record<string, IntegrationStatus>;
  external_publishing: Record<string, ExternalPublishingCapability>;
  features: Record<string, boolean>;
}

export interface HealthResponse {
  app_name: string;
  environment: string;
  overall_status: "healthy" | "degraded";
  integrations: Record<string, IntegrationStatus>;
}

export interface DailyPerformancePoint {
  metric_date: string;
  impressions: number;
  clicks: number;
  conversions: number;
  spend: string | number;
  revenue: string | number;
}

export interface DataOriginBreakdown {
  demo_seed_campaigns: number;
  user_created_campaigns: number;
  demo_seed_creators: number;
  user_created_creators: number;
}

export interface DashboardSummaryResponse {
  workspace_id: string;
  data_origin_filter: DataOrigin | null;
  total_campaigns: number;
  active_campaigns: number;
  completed_campaigns: number;
  total_creators: number;
  total_uploaded_media_assets: number;
  pending_content_approvals: number;
  indexed_knowledge_documents: number;
  total_campaign_budget: string | number;
  total_campaign_spend: string | number;
  total_campaign_revenue: string | number;
  total_campaign_reach: number | null;
  reach_tracking_available: boolean;
  total_campaign_impressions: number;
  total_campaign_clicks: number;
  total_campaign_conversions: number;
  average_engagement_rate: number;
  blended_roas: number;
  ctr_percent: number;
  daily_performance: DailyPerformancePoint[];
  data_origin_breakdown: DataOriginBreakdown;
}

export interface CampaignMetricsSummary {
  impressions: number;
  clicks: number;
  conversions: number;
  tracked_spend: string | number;
  revenue: string | number;
  roas: number;
  ctr_percent: number;
}

export interface CampaignRead {
  id: string;
  workspace_id: string;
  name: string;
  objective: CampaignObjective;
  status: CampaignStatus;
  channel: MarketingChannel;
  budget: string | number;
  spent: string | number;
  target_audience: string;
  start_date: string;
  end_date: string;
  kpi_target: Record<string, unknown>;
  data_origin: DataOrigin;
  assigned_creators_count: number;
  metrics_summary: CampaignMetricsSummary;
  created_at: string;
  updated_at: string;
}

export interface CampaignCreatorRead {
  id: string;
  campaign_id: string;
  creator_id: string;
  creator_name: string;
  creator_handle: string;
  creator_platform: string;
  deliverable_type: string;
  fee: string | number;
  status: DeliverableStatus;
  due_date: string;
  asset_id: string | null;
  created_at: string;
}

export interface CampaignCreatorCreatePayload {
  creator_id: string;
  deliverable_type: string;
  fee: number;
  due_date: string;
  asset_id?: string | null;
}

export interface CampaignCreatorUpdatePayload {
  deliverable_type?: string;
  fee?: number;
  status?: DeliverableStatus;
  due_date?: string;
  asset_id?: string | null;
}

export interface CampaignDetailRead extends CampaignRead {
  creator_assignments: CampaignCreatorRead[];
}

export interface AssetRead {
  id: string;
  workspace_id: string;
  uploaded_by_user_id: string | null;
  campaign_id: string | null;
  s3_key: string;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  asset_kind: AssetKind;
  checksum_sha256: string | null;
  upload_status: AssetUploadStatus;
  data_origin: DataOrigin;
  created_at: string;
  updated_at: string;
}

export interface CampaignAnalyticsSummary {
  total_campaigns: number;
  total_budget: string | number;
  total_spend: string | number;
  total_reach: number | null;
  reach_tracking_available: boolean;
  total_impressions: number;
  total_clicks: number;
  total_conversions: number;
  total_revenue: string | number;
  ctr_percent: number;
  conversion_rate_percent: number;
  blended_roas: number;
  cpa: string | number;
}

export interface ChannelAnalyticsItem {
  channel: MarketingChannel;
  campaigns_count: number;
  spend: string | number;
  impressions: number;
  clicks: number;
  conversions: number;
  revenue: string | number;
  ctr_percent: number;
  roas: number;
}

export interface CampaignAnalyticsItem {
  campaign_id: string;
  name: string;
  objective: CampaignObjective;
  status: CampaignStatus;
  channel: MarketingChannel;
  data_origin: DataOrigin;
  start_date: string;
  end_date: string;
  budget: string | number;
  campaign_spent: string | number;
  tracked_spend: string | number;
  reach: number | null;
  impressions: number;
  clicks: number;
  conversions: number;
  revenue: string | number;
  ctr_percent: number;
  conversion_rate_percent: number;
  roas: number;
  cpa: string | number;
}

export interface CampaignAnalyticsResponse {
  workspace_id: string;
  date_from: string | null;
  date_to: string | null;
  summary: CampaignAnalyticsSummary;
  channel_breakdown: ChannelAnalyticsItem[];
  campaigns: PaginatedResponse<CampaignAnalyticsItem>;
}

export interface ContentAnalyticsResponse {
  workspace_id: string;
  total_contents: number;
  status_counts: {
    draft: number;
    in_review: number;
    approved: number;
    published: number;
    archived: number;
  };
  by_content_type: Array<{ content_type: ContentType; count: number }>;
  by_platform: Array<{ platform: string; count: number }>;
  rag_grounded_count: number;
  performance_metrics_available: boolean;
  performance_metrics_note: string;
}

export interface CreatorAnalyticsResponse {
  workspace_id: string;
  total_creators: number;
  active_creators: number;
  total_followers: number;
  average_engagement_rate: number;
  average_cpm: string | number;
  platform_distribution: Array<{
    platform: CreatorPlatform;
    creators_count: number;
    active_count: number;
    total_followers: number;
    average_engagement_rate: number;
  }>;
  niche_distribution: Array<{
    niche: string;
    creators_count: number;
    total_followers: number;
    average_engagement_rate: number;
  }>;
  creator_summaries: Array<{
    creator_id: string;
    name: string;
    handle: string;
    platform: CreatorPlatform;
    niche: string;
    status: CreatorStatus;
    data_origin: DataOrigin;
    followers_count: number;
    engagement_rate: number;
    avg_cpm: string | number;
    total_assignments: number;
    published_deliverables: number;
    total_fees: string | number;
  }>;
}

export interface CreatorRead {
  id: string;
  workspace_id: string;
  name: string;
  handle: string;
  platform: CreatorPlatform;
  niche: string;
  followers_count: number;
  engagement_rate: string | number;
  avg_cpm: string | number;
  status: CreatorStatus;
  contact_email: string;
  notes: string | null;
  data_origin: DataOrigin;
  active_assignments_count: number;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeDocumentRead {
  id: string;
  workspace_id: string;
  asset_id: string | null;
  created_by_user_id: string | null;
  title: string;
  original_filename: string;
  file_size_bytes: number;
  category: KnowledgeCategory;
  source_type: KnowledgeSourceType;
  content_hash: string;
  chunk_count: number;
  page_count: number | null;
  extracted_char_count: number;
  status: KnowledgeDocStatus;
  extraction_error_code: string | null;
  error_message: string | null;
  processed_at: string | null;
  data_origin: DataOrigin;
  created_at: string;
  updated_at: string;
}

export interface ContentSourceRef {
  document_id: string;
  document_name: string;
  title: string;
  category: string;
  page_number: number | null;
  chunk_id: string | null;
  score: number | null;
  excerpt: string | null;
}

export interface ContentRead {
  id: string;
  workspace_id: string;
  campaign_id: string | null;
  asset_id: string | null;
  created_by_user_id: string | null;
  content_type: ContentType;
  platform: string;
  tone: string;
  prompt_brief: string;
  generated_body: string;
  used_rag_doc_ids: string[];
  rag_sources: ContentSourceRef[];
  model_name: string;
  status: ContentStatus;
  review_notes: string | null;
  reviewed_by_user_id: string | null;
  reviewed_at: string | null;
  approved_at: string | null;
  publish_target: string | null;
  external_publish_id: string | null;
  published_at: string | null;
  data_origin: DataOrigin;
  created_at: string;
  updated_at: string;
}

export interface ContentRevisionRead {
  id: string;
  content_id: string;
  previous_status: ContentStatus;
  new_status: ContentStatus;
  body_snapshot: string;
  changed_by_user_id: string | null;
  note: string | null;
  created_at: string;
}

export interface ContentDetailRead extends ContentRead {
  revisions: ContentRevisionRead[];
}

export interface ContentGeneratePayload {
  content_type: ContentType;
  platform: string;
  tone: string;
  prompt_brief: string;
  campaign_id?: string | null;
  asset_id?: string | null;
  use_brand_knowledge?: boolean;
  knowledge_category?: KnowledgeCategory | null;
  top_k?: number;
}

export interface ContentUpdatePayload {
  generated_body?: string;
  platform?: string;
  tone?: string;
  campaign_id?: string | null;
  asset_id?: string | null;
  edit_note?: string | null;
}

export interface ContentTaskRead {
  id: string;
  workspace_id: string;
  campaign_id: string | null;
  created_by_user_id: string | null;
  assigned_to_user_id: string | null;
  title: string;
  description: string;
  content_type: ContentType;
  platform: string;
  priority: TaskPriority;
  status: ContentTaskStatus;
  due_date: string | null;
  data_origin: DataOrigin;
  created_at: string;
  updated_at: string;
}

export interface AssistantCitation {
  document_id: string;
  document_name: string;
  title: string;
  category: string;
  page_number: number | null;
  chunk_id: string;
  chunk_index: number;
  score: number;
  excerpt: string;
}

export interface AssistantPendingActionRead {
  id: string;
  workspace_id: string;
  session_id: string;
  message_id: string | null;
  requested_by_user_id: string | null;
  tool_name: string;
  arguments: Record<string, unknown>;
  impact_summary: string;
  status: PendingActionStatus;
  execution_result: Record<string, unknown> | null;
  expires_at: string;
  resolved_at: string | null;
  created_at: string;
}

export interface AssistantSessionRead {
  id: string;
  workspace_id: string;
  user_id: string | null;
  title: string;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface AssistantMessageRead {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  tool_calls: Array<Record<string, unknown>>;
  citations: AssistantCitation[];
  created_at: string;
}

export interface AssistantToolDefinitionRead {
  name: string;
  description: string;
  mode: string;
  required_role: UserRole;
  permitted_for_current_user: boolean;
  requires_confirmation: boolean;
  parameters_schema: Record<string, unknown>;
}
