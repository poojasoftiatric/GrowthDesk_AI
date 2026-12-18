from enum import StrEnum


class UserRole(StrEnum):
    ADMIN = "admin"
    MARKETING_TEAM = "marketing_team"


class DataOrigin(StrEnum):
    DEMO_SEED = "demo_seed"
    USER_CREATED = "user_created"


class AssetKind(StrEnum):
    DOCUMENT = "document"
    IMAGE = "image"
    VIDEO = "video"
    EXPORT_REPORT = "export_report"


class AssetUploadStatus(StrEnum):
    PENDING = "pending"
    UPLOADED = "uploaded"
    FAILED = "failed"
    DELETED = "deleted"


class CampaignObjective(StrEnum):
    BRAND_AWARENESS = "brand_awareness"
    LEAD_GEN = "lead_gen"
    PRODUCT_LAUNCH = "product_launch"
    RETENTION = "retention"


class CampaignStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"


class MarketingChannel(StrEnum):
    INSTAGRAM = "instagram"
    TIKTOK = "tiktok"
    YOUTUBE = "youtube"
    LINKEDIN = "linkedin"
    EMAIL = "email"
    MULTI_CHANNEL = "multi_channel"


class CreatorPlatform(StrEnum):
    INSTAGRAM = "instagram"
    TIKTOK = "tiktok"
    YOUTUBE = "youtube"
    LINKEDIN = "linkedin"


class CreatorStatus(StrEnum):
    PROSPECT = "prospect"
    OUTREACH = "outreach"
    ACTIVE = "active"
    PAUSED = "paused"


class DeliverableStatus(StrEnum):
    ASSIGNED = "assigned"
    BRIEFED = "briefed"
    IN_REVIEW = "in_review"
    PUBLISHED = "published"


class KnowledgeCategory(StrEnum):
    BRAND_GUIDELINES = "brand_guidelines"
    PRODUCT_DOCS = "product_docs"
    CAMPAIGN_BRIEF = "campaign_brief"
    COMPETITOR_INTEL = "competitor_intel"
    AUDIENCE_PERSONA = "audience_persona"


class KnowledgeSourceType(StrEnum):
    PDF = "pdf"
    DOCX = "docx"
    MARKDOWN = "markdown"
    TEXT = "text"


class KnowledgeDocStatus(StrEnum):
    PENDING_UPLOAD = "pending_upload"
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    READY_FOR_INDEXING = "ready_for_indexing"
    INDEXING = "indexing"
    INDEXED = "indexed"
    FAILED = "failed"


class ContentType(StrEnum):
    AD_COPY = "ad_copy"
    SOCIAL_POST = "social_post"
    EMAIL_SEQUENCE = "email_sequence"
    CREATOR_BRIEF = "creator_brief"
    LANDING_HERO = "landing_hero"


class ContentStatus(StrEnum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class ContentTaskStatus(StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    IN_REVIEW = "in_review"
    DONE = "done"
    CANCELLED = "cancelled"


class TaskPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class PendingActionStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    EXPIRED = "expired"
    FAILED = "failed"
