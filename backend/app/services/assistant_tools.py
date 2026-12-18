import re
import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    IntegrationUnavailableError,
    NotFoundError,
    ValidationError,
)
from app.models.content import ContentTask
from app.models.enums import (
    CampaignStatus,
    ContentStatus,
    ContentTaskStatus,
    ContentType,
    CreatorPlatform,
    CreatorStatus,
    DataOrigin,
    KnowledgeCategory,
    MarketingChannel,
    TaskPriority,
    UserRole,
)
from app.repositories import analytics_repo, campaign_repo, content_repo, content_task_repo
from app.schemas.assistant import AssistantCitation
from app.schemas.content import ContentRequestChangesRequest, ContentReviewDecisionRequest
from app.schemas.knowledge import KnowledgeSearchHit, KnowledgeSearchRequest
from app.services import (
    analytics_service,
    content_service,
    creator_service,
    knowledge_service,
    pinecone_service,
)
from app.services.tool_registry import (
    RegisteredTool,
    ToolExecutionContext,
    ToolMode,
    ToolRegistry,
    WriteActionPreview,
)


def sanitize_untrusted_text(text: str) -> str:
    """Strip delimiter spoofing tags from untrusted document excerpts and tool text."""
    cleaned = re.sub(r"</?retrieved_context>", "[context_tag]", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"</?conversation_history>", "[history_tag]", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"</?tool_result>", "[tool_tag]", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"</?brand_knowledge>", "[knowledge_tag]", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()


def trim_excerpt(text: str, max_chars: int = 360) -> str:
    collapsed = re.sub(r"\s+", " ", text).strip()
    if len(collapsed) <= max_chars:
        return collapsed
    return collapsed[: max_chars - 3].rstrip() + "..."


def build_citations_from_hits(hits: list[KnowledgeSearchHit]) -> list[AssistantCitation]:
    """Convert retrieved Pinecone hits into deduplicated structured citations."""
    deduped: dict[tuple[str, int | None], AssistantCitation] = {}
    for hit in sorted(hits, key=lambda item: item.score, reverse=True):
        key = (hit.document_id, hit.page_number)
        if key in deduped:
            continue
        deduped[key] = AssistantCitation(
            document_id=hit.document_id,
            document_name=hit.filename or hit.title,
            title=hit.title,
            category=hit.category,
            page_number=hit.page_number,
            chunk_id=hit.vector_id,
            chunk_index=hit.chunk_index,
            score=hit.score,
            excerpt=trim_excerpt(hit.chunk_text),
        )
    return list(deduped.values())


# ---------------------------------------------------------------------------
# Tool Input Schemas (all disallow unknown extra arguments)
# ---------------------------------------------------------------------------


class GetCampaignPerformanceArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    campaign_id: uuid.UUID | None = None
    date_from: date | None = None
    date_to: date | None = None
    status: CampaignStatus | None = None
    channel: MarketingChannel | None = None
    limit: int = Field(default=10, ge=1, le=25)


class ListCreatorsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    search: str | None = Field(default=None, max_length=120)
    platform: CreatorPlatform | None = None
    category: str | None = Field(default=None, max_length=120)
    status: CreatorStatus | None = None
    min_engagement: Decimal | None = Field(default=None, ge=0, le=100)
    page: int = Field(default=1, ge=1, le=100)
    page_size: int = Field(default=10, ge=1, le=25)


class GetPendingContentArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ContentStatus | None = ContentStatus.IN_REVIEW
    campaign_id: uuid.UUID | None = None
    page: int = Field(default=1, ge=1, le=100)
    page_size: int = Field(default=10, ge=1, le=25)


class SearchKnowledgeBaseArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=2, max_length=500)
    top_k: int = Field(default=5, ge=1, le=10)
    document_id: uuid.UUID | None = None
    category: KnowledgeCategory | None = None

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Search query must contain at least 2 characters.")
        return cleaned


class GenerateCampaignReportArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    campaign_id: uuid.UUID | None = None
    date_from: date | None = None
    date_to: date | None = None
    channel: MarketingChannel | None = None
    status: CampaignStatus | None = None


class CreateContentTaskArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=5, max_length=2000)
    content_type: ContentType = ContentType.SOCIAL_POST
    platform: str = Field(min_length=2, max_length=80)
    priority: TaskPriority = TaskPriority.MEDIUM
    campaign_id: uuid.UUID | None = None
    due_date: date | None = None

    @field_validator("title", "description", "platform")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned


class UpdateContentStatusArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content_id: uuid.UUID
    target_status: ContentStatus
    review_notes: str | None = Field(default=None, max_length=1000)

    @field_validator("review_notes")
    @classmethod
    def clean_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


# ---------------------------------------------------------------------------
# Read-only Tool Handlers
# ---------------------------------------------------------------------------


def _validate_date_bounds(date_from: date | None, date_to: date | None) -> None:
    if date_from is not None and date_to is not None and date_to < date_from:
        raise ValidationError("date_to must be on or after date_from.")


def _serialize_campaign_metric_entry(
    *,
    campaign_id: uuid.UUID,
    name: str,
    status: CampaignStatus,
    channel: MarketingChannel,
    budget: Decimal,
    campaign_spent: Decimal,
    tracked_spend: Decimal,
    impressions: int,
    clicks: int,
    conversions: int,
    revenue: Decimal,
    metric_records_count: int,
    date_filtered: bool,
) -> dict[str, Any]:
    has_metrics = metric_records_count > 0
    effective_spend = tracked_spend if (date_filtered or tracked_spend > 0) else campaign_spent
    ctr = round((clicks / impressions) * 100, 2) if (has_metrics and impressions > 0) else None
    roas = round(float(revenue / effective_spend), 2) if (has_metrics and effective_spend > 0) else None
    cpa = (
        str((effective_spend / Decimal(conversions)).quantize(Decimal("0.01")))
        if (has_metrics and conversions > 0)
        else None
    )
    return {
        "campaign_id": str(campaign_id),
        "name": name,
        "status": status.value,
        "channel": channel.value,
        "budget": str(budget),
        "recorded_campaign_spent": str(campaign_spent),
        "has_tracked_metrics": has_metrics,
        "metric_records_count": metric_records_count,
        "reach": None,
        "reach_tracking_available": False,
        "tracked_spend": str(tracked_spend) if has_metrics else None,
        "impressions": impressions if has_metrics else None,
        "clicks": clicks if has_metrics else None,
        "conversions": conversions if has_metrics else None,
        "revenue": str(revenue) if has_metrics else None,
        "ctr_percent": ctr,
        "roas": roas,
        "cpa": cpa,
    }


async def _handle_get_campaign_performance(ctx: ToolExecutionContext, parsed: BaseModel) -> dict[str, Any]:
    args = GetCampaignPerformanceArgs.model_validate(parsed)
    _validate_date_bounds(args.date_from, args.date_to)
    date_filtered = args.date_from is not None or args.date_to is not None

    if args.campaign_id is not None:
        campaign = await campaign_repo.get_campaign(ctx.db, ctx.workspace_id, args.campaign_id)
        if not campaign:
            raise NotFoundError(f"Campaign '{args.campaign_id}' was not found in this workspace.")
        agg_map = await campaign_repo.get_metrics_agg_by_campaign(
            ctx.db,
            ctx.workspace_id,
            [campaign.id],
            date_from=args.date_from,
            date_to=args.date_to,
        )
        counts_map = await analytics_repo.get_campaign_metric_counts(
            ctx.db,
            ctx.workspace_id,
            [campaign.id],
            date_from=args.date_from,
            date_to=args.date_to,
        )
        agg = agg_map.get(campaign.id, {})
        item = _serialize_campaign_metric_entry(
            campaign_id=campaign.id,
            name=campaign.name,
            status=campaign.status,
            channel=campaign.channel,
            budget=campaign.budget,
            campaign_spent=campaign.spent,
            tracked_spend=agg.get("tracked_spend", Decimal("0.00")),
            impressions=agg.get("impressions", 0),
            clicks=agg.get("clicks", 0),
            conversions=agg.get("conversions", 0),
            revenue=agg.get("revenue", Decimal("0.00")),
            metric_records_count=counts_map.get(campaign.id, 0),
            date_filtered=date_filtered,
        )
        return {
            "scope": "single_campaign",
            "date_from": args.date_from.isoformat() if args.date_from else None,
            "date_to": args.date_to.isoformat() if args.date_to else None,
            "campaigns": [item],
        }

    analytics = await analytics_service.get_campaign_analytics_service(
        ctx.db,
        ctx.workspace_id,
        ctx.user_id,
        date_from=args.date_from,
        date_to=args.date_to,
        status=args.status,
        channel=args.channel,
        page=1,
        page_size=args.limit,
    )
    campaign_ids = [c.campaign_id for c in analytics.campaigns]
    counts_map = await analytics_repo.get_campaign_metric_counts(
        ctx.db,
        ctx.workspace_id,
        campaign_ids,
        date_from=args.date_from,
        date_to=args.date_to,
    )
    items = [
        _serialize_campaign_metric_entry(
            campaign_id=c.campaign_id,
            name=c.name,
            status=c.status,
            channel=c.channel,
            budget=c.budget,
            campaign_spent=c.campaign_spent,
            tracked_spend=c.tracked_spend,
            impressions=c.impressions,
            clicks=c.clicks,
            conversions=c.conversions,
            revenue=c.revenue,
            metric_records_count=counts_map.get(c.campaign_id, 0),
            date_filtered=date_filtered,
        )
        for c in analytics.campaigns
    ]
    return {
        "scope": "workspace",
        "total_matching_campaigns": analytics.summary.total_campaigns,
        "date_from": args.date_from.isoformat() if args.date_from else None,
        "date_to": args.date_to.isoformat() if args.date_to else None,
        "summary": {
            "total_budget": str(analytics.summary.total_budget),
            "total_spend": str(analytics.summary.total_spend),
            "total_impressions": analytics.summary.total_impressions,
            "total_clicks": analytics.summary.total_clicks,
            "total_conversions": analytics.summary.total_conversions,
            "total_revenue": str(analytics.summary.total_revenue),
            "ctr_percent": analytics.summary.ctr_percent,
            "conversion_rate_percent": analytics.summary.conversion_rate_percent,
            "blended_roas": analytics.summary.blended_roas,
            "cpa": str(analytics.summary.cpa),
            "reach": None,
            "reach_tracking_available": False,
        },
        "campaigns": items,
    }


async def _handle_list_creators(ctx: ToolExecutionContext, parsed: BaseModel) -> dict[str, Any]:
    args = ListCreatorsArgs.model_validate(parsed)
    result = await creator_service.list_creators_service(
        ctx.db,
        ctx.workspace_id,
        platform=args.platform,
        status=args.status,
        niche=args.category,
        min_engagement=args.min_engagement,
        search=args.search,
        page=args.page,
        page_size=args.page_size,
    )
    return {
        "total": result.total,
        "page": result.page,
        "page_size": result.page_size,
        "creators": [
            {
                "id": str(c.id),
                "name": c.name,
                "handle": c.handle,
                "platform": c.platform.value,
                "category": c.niche,
                "status": c.status.value,
                "followers_count": c.followers_count,
                "engagement_rate": str(c.engagement_rate),
                "avg_cpm": str(c.avg_cpm),
                "active_assignments_count": c.active_assignments_count,
                "data_origin": c.data_origin.value,
            }
            for c in result.items
        ],
    }


async def _handle_get_pending_content(ctx: ToolExecutionContext, parsed: BaseModel) -> dict[str, Any]:
    args = GetPendingContentArgs.model_validate(parsed)
    if args.campaign_id is not None:
        campaign = await campaign_repo.get_campaign(ctx.db, ctx.workspace_id, args.campaign_id)
        if not campaign:
            raise NotFoundError(f"Campaign '{args.campaign_id}' was not found in this workspace.")

    result = await content_service.list_contents_service(
        ctx.db,
        ctx.workspace_id,
        status=args.status,
        campaign_id=args.campaign_id,
        page=args.page,
        page_size=args.page_size,
    )
    return {
        "total": result.total,
        "page": result.page,
        "page_size": result.page_size,
        "status_filter": args.status.value if args.status else None,
        "items": [
            {
                "id": str(item.id),
                "content_type": item.content_type.value,
                "platform": item.platform,
                "tone": item.tone,
                "status": item.status.value,
                "campaign_id": str(item.campaign_id) if item.campaign_id else None,
                "created_by_user_id": str(item.created_by_user_id) if item.created_by_user_id else None,
                "review_notes": item.review_notes,
                "body_preview": trim_excerpt(item.generated_body, max_chars=240),
                "used_rag_doc_ids": item.used_rag_doc_ids,
                "updated_at": item.updated_at.isoformat(),
            }
            for item in result.items
        ],
    }


async def _handle_search_knowledge_base(ctx: ToolExecutionContext, parsed: BaseModel) -> dict[str, Any]:
    args = SearchKnowledgeBaseArgs.model_validate(parsed)
    try:
        pinecone_service.ensure_pinecone_configured(ctx.settings)
    except IntegrationUnavailableError as exc:
        return {
            "available": False,
            "error": exc.message,
            "results": [],
        }

    effective_top_k = min(args.top_k, ctx.settings.MAX_SEARCH_TOP_K)
    search_res = await knowledge_service.search_knowledge_service(
        db=ctx.db,
        settings=ctx.settings,
        workspace_id=ctx.workspace_id,
        workspace_namespace=ctx.workspace_namespace,
        user_id=ctx.user_id,
        payload=KnowledgeSearchRequest(
            query=args.query,
            top_k=effective_top_k,
            document_id=args.document_id,
            category=args.category,
        ),
    )
    relevant_hits = [
        hit for hit in search_res.results if hit.score >= ctx.settings.ASSISTANT_MIN_RELEVANCE_SCORE
    ]
    new_citations = build_citations_from_hits(relevant_hits)

    seen_keys = {(c.document_id, c.page_number, c.chunk_id) for c in ctx.collected_citations}
    for cit in new_citations:
        key = (cit.document_id, cit.page_number, cit.chunk_id)
        if key not in seen_keys:
            seen_keys.add(key)
            ctx.collected_citations.append(cit)

    return {
        "available": True,
        "query": args.query,
        "matched_chunks_count": len(relevant_hits),
        "excerpts": [
            {
                "document_id": hit.document_id,
                "document_name": sanitize_untrusted_text(hit.filename or hit.title),
                "category": hit.category,
                "page_number": hit.page_number,
                "chunk_id": hit.vector_id,
                "score": round(hit.score, 4),
                "text": sanitize_untrusted_text(trim_excerpt(hit.chunk_text, max_chars=700)),
            }
            for hit in relevant_hits
        ],
    }


async def _handle_generate_campaign_report(ctx: ToolExecutionContext, parsed: BaseModel) -> dict[str, Any]:
    args = GenerateCampaignReportArgs.model_validate(parsed)
    _validate_date_bounds(args.date_from, args.date_to)
    date_filtered = args.date_from is not None or args.date_to is not None

    if args.campaign_id is not None:
        campaign = await campaign_repo.get_campaign(ctx.db, ctx.workspace_id, args.campaign_id)
        if not campaign:
            raise NotFoundError(f"Campaign '{args.campaign_id}' was not found in this workspace.")

        agg_map = await campaign_repo.get_metrics_agg_by_campaign(
            ctx.db,
            ctx.workspace_id,
            [campaign.id],
            date_from=args.date_from,
            date_to=args.date_to,
        )
        counts_map = await analytics_repo.get_campaign_metric_counts(
            ctx.db,
            ctx.workspace_id,
            [campaign.id],
            date_from=args.date_from,
            date_to=args.date_to,
        )
        assignments = await campaign_repo.list_campaign_assignments(ctx.db, ctx.workspace_id, campaign.id)
        metric_count = counts_map.get(campaign.id, 0)
        agg = agg_map.get(campaign.id, {})
        entry = _serialize_campaign_metric_entry(
            campaign_id=campaign.id,
            name=campaign.name,
            status=campaign.status,
            channel=campaign.channel,
            budget=campaign.budget,
            campaign_spent=campaign.spent,
            tracked_spend=agg.get("tracked_spend", Decimal("0.00")),
            impressions=agg.get("impressions", 0),
            clicks=agg.get("clicks", 0),
            conversions=agg.get("conversions", 0),
            revenue=agg.get("revenue", Decimal("0.00")),
            metric_records_count=metric_count,
            date_filtered=date_filtered,
        )
        available_metrics = (
            ["impressions", "clicks", "conversions", "tracked_spend", "revenue", "ctr_percent", "roas", "cpa"]
            if metric_count > 0
            else []
        )
        unavailable_metrics = (
            ["reach"]
            if metric_count > 0
            else ["reach", "impressions", "clicks", "conversions", "tracked_spend", "revenue"]
        )
        return {
            "report_scope": "single_campaign",
            "campaign": entry,
            "objective": campaign.objective.value,
            "target_audience": campaign.target_audience,
            "start_date": campaign.start_date.isoformat(),
            "end_date": campaign.end_date.isoformat(),
            "kpi_target": campaign.kpi_target,
            "assigned_creators_count": len(assignments),
            "deliverables": [
                {
                    "creator_name": creator.name,
                    "handle": creator.handle,
                    "deliverable_type": assignment.deliverable_type,
                    "status": assignment.status.value,
                    "due_date": assignment.due_date.isoformat(),
                    "fee": str(assignment.fee),
                }
                for assignment, creator in assignments
            ],
            "available_metrics": available_metrics,
            "unavailable_metrics": unavailable_metrics,
            "metrics_status_note": (
                "Metrics reflect actual tracked records; reach is not tracked in campaign_metrics."
                if metric_count > 0
                else "No daily CampaignMetric records exist for this campaign in the selected window; performance metrics are unavailable rather than zero."
            ),
        }

    analytics = await analytics_service.get_campaign_analytics_service(
        ctx.db,
        ctx.workspace_id,
        ctx.user_id,
        date_from=args.date_from,
        date_to=args.date_to,
        status=args.status,
        channel=args.channel,
        page=1,
        page_size=25,
    )
    campaign_ids = [c.campaign_id for c in analytics.campaigns]
    counts_map = await analytics_repo.get_campaign_metric_counts(
        ctx.db,
        ctx.workspace_id,
        campaign_ids,
        date_from=args.date_from,
        date_to=args.date_to,
    )
    total_metric_rows = sum(counts_map.values())
    return {
        "report_scope": "workspace_summary",
        "date_from": args.date_from.isoformat() if args.date_from else None,
        "date_to": args.date_to.isoformat() if args.date_to else None,
        "total_campaigns": analytics.summary.total_campaigns,
        "campaigns_with_tracked_metrics": sum(1 for cid in campaign_ids if counts_map.get(cid, 0) > 0),
        "campaigns_without_tracked_metrics": sum(1 for cid in campaign_ids if counts_map.get(cid, 0) == 0),
        "totals": {
            "total_budget": str(analytics.summary.total_budget),
            "recorded_or_tracked_spend": str(analytics.summary.total_spend),
            "impressions": analytics.summary.total_impressions if total_metric_rows > 0 else None,
            "clicks": analytics.summary.total_clicks if total_metric_rows > 0 else None,
            "conversions": analytics.summary.total_conversions if total_metric_rows > 0 else None,
            "revenue": str(analytics.summary.total_revenue) if total_metric_rows > 0 else None,
            "ctr_percent": analytics.summary.ctr_percent if total_metric_rows > 0 else None,
            "blended_roas": analytics.summary.blended_roas if total_metric_rows > 0 else None,
            "reach": None,
        },
        "channel_breakdown": [
            {
                "channel": ch.channel.value,
                "campaigns_count": ch.campaigns_count,
                "spend": str(ch.spend),
                "impressions": ch.impressions,
                "clicks": ch.clicks,
                "conversions": ch.conversions,
                "revenue": str(ch.revenue),
                "ctr_percent": ch.ctr_percent,
                "roas": ch.roas,
            }
            for ch in analytics.channel_breakdown
        ],
        "campaigns": [
            _serialize_campaign_metric_entry(
                campaign_id=c.campaign_id,
                name=c.name,
                status=c.status,
                channel=c.channel,
                budget=c.budget,
                campaign_spent=c.campaign_spent,
                tracked_spend=c.tracked_spend,
                impressions=c.impressions,
                clicks=c.clicks,
                conversions=c.conversions,
                revenue=c.revenue,
                metric_records_count=counts_map.get(c.campaign_id, 0),
                date_filtered=date_filtered,
            )
            for c in analytics.campaigns
        ],
        "unavailable_metrics": ["reach"]
        if total_metric_rows > 0
        else ["reach", "impressions", "clicks", "conversions", "revenue"],
    }


# ---------------------------------------------------------------------------
# Write Tool Preview & Execution Handlers (Always gated by HITL Confirmation)
# ---------------------------------------------------------------------------


async def _preview_create_content_task(ctx: ToolExecutionContext, parsed: BaseModel) -> WriteActionPreview:
    args = CreateContentTaskArgs.model_validate(parsed)
    campaign_note = ""
    if args.campaign_id is not None:
        campaign = await campaign_repo.get_campaign(ctx.db, ctx.workspace_id, args.campaign_id)
        if not campaign:
            raise NotFoundError(f"Campaign '{args.campaign_id}' was not found in this workspace.")
        campaign_note = f" linked to campaign '{campaign.name}'"

    due_note = f" (due {args.due_date.isoformat()})" if args.due_date else ""
    summary = (
        f"Create {args.priority.value}-priority {args.content_type.value} content task "
        f"'{args.title}' for {args.platform}{campaign_note}{due_note}."
    )
    return WriteActionPreview(
        impact_summary=summary,
        validated_args=args.model_dump(mode="json"),
    )


async def _execute_create_content_task(ctx: ToolExecutionContext, parsed: BaseModel) -> dict[str, Any]:
    args = CreateContentTaskArgs.model_validate(parsed)
    if args.campaign_id is not None:
        campaign = await campaign_repo.get_campaign(ctx.db, ctx.workspace_id, args.campaign_id)
        if not campaign:
            raise NotFoundError(f"Campaign '{args.campaign_id}' was not found in this workspace.")

    task = ContentTask(
        id=uuid.uuid4(),
        workspace_id=ctx.workspace_id,
        campaign_id=args.campaign_id,
        created_by_user_id=ctx.user_id,
        assigned_to_user_id=ctx.user_id,
        title=args.title,
        description=args.description,
        content_type=args.content_type,
        platform=args.platform,
        priority=args.priority,
        status=ContentTaskStatus.TODO,
        due_date=args.due_date,
        data_origin=DataOrigin.USER_CREATED,
    )
    created = await content_task_repo.create_content_task(ctx.db, task, commit=ctx.commit_writes)
    return {
        "task_id": str(created.id),
        "title": created.title,
        "content_type": created.content_type.value,
        "platform": created.platform,
        "priority": created.priority.value,
        "status": created.status.value,
        "campaign_id": str(created.campaign_id) if created.campaign_id else None,
        "due_date": created.due_date.isoformat() if created.due_date else None,
    }


def _validate_content_status_transition_request(
    *,
    content_status: ContentStatus,
    created_by_user_id: uuid.UUID | None,
    target_status: ContentStatus,
    review_notes: str | None,
    member_role: UserRole,
    user_id: uuid.UUID,
) -> None:
    if target_status == ContentStatus.PUBLISHED:
        raise ValidationError(
            "Direct transition to 'published' is not supported via assistant tools; "
            "publishing requires an Admin and a connected external publishing integration."
        )

    if target_status == ContentStatus.IN_REVIEW:
        if content_status != ContentStatus.DRAFT:
            raise ConflictError(
                f"Only 'draft' content can be submitted for review (current status: '{content_status.value}')."
            )
    elif target_status == ContentStatus.APPROVED:
        if member_role != UserRole.ADMIN:
            raise AuthorizationError("Workspace Admin role is required to approve content.")
        if content_status != ContentStatus.IN_REVIEW:
            raise ConflictError(
                f"Only 'in_review' content can be approved (current status: '{content_status.value}')."
            )
    elif target_status == ContentStatus.DRAFT:
        if member_role != UserRole.ADMIN:
            raise AuthorizationError("Workspace Admin role is required to request changes on content.")
        if content_status != ContentStatus.IN_REVIEW:
            raise ConflictError(
                f"Changes can only be requested on 'in_review' content (current status: '{content_status.value}')."
            )
        if not review_notes or len(review_notes.strip()) < 3:
            raise ValidationError("review_notes (>= 3 chars) are required when returning content to 'draft'.")
    elif target_status == ContentStatus.ARCHIVED:
        if content_status == ContentStatus.ARCHIVED:
            raise ConflictError("Content is already archived.")
        if member_role != UserRole.ADMIN and (
            content_status != ContentStatus.DRAFT or created_by_user_id != user_id
        ):
            raise AuthorizationError(
                "Only a Workspace Admin can archive reviewed, approved, or other users' content."
            )
    else:
        raise ValidationError(f"Unsupported target_status '{target_status.value}'.")


async def _preview_update_content_status(ctx: ToolExecutionContext, parsed: BaseModel) -> WriteActionPreview:
    args = UpdateContentStatusArgs.model_validate(parsed)
    content = await content_repo.get_content(ctx.db, ctx.workspace_id, args.content_id)
    if not content:
        raise NotFoundError(f"Content '{args.content_id}' was not found in this workspace.")

    _validate_content_status_transition_request(
        content_status=content.status,
        created_by_user_id=content.created_by_user_id,
        target_status=args.target_status,
        review_notes=args.review_notes,
        member_role=ctx.member_role,
        user_id=ctx.user_id,
    )

    notes_clause = f" with note '{args.review_notes}'" if args.review_notes else ""
    summary = (
        f"Transition {content.content_type.value} content '{content.id}' ({content.platform}) "
        f"status from '{content.status.value}' to '{args.target_status.value}'{notes_clause}."
    )
    return WriteActionPreview(
        impact_summary=summary,
        validated_args=args.model_dump(mode="json"),
    )


async def _execute_update_content_status(ctx: ToolExecutionContext, parsed: BaseModel) -> dict[str, Any]:
    args = UpdateContentStatusArgs.model_validate(parsed)
    # Re-validate target_status & notes, then delegate to Stage 3D FOR UPDATE workflow
    if args.target_status == ContentStatus.IN_REVIEW:
        updated = await content_service.submit_for_review_service(
            ctx.db,
            workspace_id=ctx.workspace_id,
            user_id=ctx.user_id,
            content_id=args.content_id,
            commit=ctx.commit_writes,
        )
    elif args.target_status == ContentStatus.APPROVED:
        if ctx.member_role != UserRole.ADMIN:
            raise AuthorizationError("Workspace Admin role is required to approve content.")
        updated = await content_service.approve_content_service(
            ctx.db,
            workspace_id=ctx.workspace_id,
            reviewer_id=ctx.user_id,
            content_id=args.content_id,
            payload=ContentReviewDecisionRequest(review_notes=args.review_notes),
            commit=ctx.commit_writes,
        )
    elif args.target_status == ContentStatus.DRAFT:
        if ctx.member_role != UserRole.ADMIN:
            raise AuthorizationError("Workspace Admin role is required to request changes on content.")
        if not args.review_notes or len(args.review_notes.strip()) < 3:
            raise ValidationError("review_notes (>= 3 chars) are required when returning content to 'draft'.")
        updated = await content_service.request_changes_service(
            ctx.db,
            workspace_id=ctx.workspace_id,
            reviewer_id=ctx.user_id,
            content_id=args.content_id,
            payload=ContentRequestChangesRequest(review_notes=args.review_notes),
            commit=ctx.commit_writes,
        )
    elif args.target_status == ContentStatus.ARCHIVED:
        updated = await content_service.archive_content_service(
            ctx.db,
            workspace_id=ctx.workspace_id,
            user_id=ctx.user_id,
            member_role=ctx.member_role,
            content_id=args.content_id,
            commit=ctx.commit_writes,
        )
    else:
        raise ValidationError(
            "Direct transition to 'published' is not supported via assistant tools; "
            "publishing requires a connected external integration."
        )

    return {
        "content_id": str(updated.id),
        "content_type": updated.content_type.value,
        "platform": updated.platform,
        "status": updated.status.value,
        "review_notes": updated.review_notes,
        "reviewed_by_user_id": str(updated.reviewed_by_user_id) if updated.reviewed_by_user_id else None,
        "approved_at": updated.approved_at.isoformat() if updated.approved_at else None,
    }


def build_assistant_tool_registry() -> ToolRegistry:
    """Create and populate the canonical assistant tool allowlist registry."""
    registry = ToolRegistry()

    registry.register(
        RegisteredTool(
            name="get_campaign_performance",
            description=(
                "Retrieve actual campaign performance metrics (budget, spend, impressions, clicks, "
                "conversions, revenue, CTR, ROAS, CPA) for the active workspace or a specific campaign."
            ),
            mode=ToolMode.READ,
            required_role=UserRole.MARKETING_TEAM,
            args_schema=GetCampaignPerformanceArgs,
            handler=_handle_get_campaign_performance,
        )
    )
    registry.register(
        RegisteredTool(
            name="list_creators",
            description=(
                "List marketing creators in the active workspace with optional search, platform, "
                "category/niche, status, minimum engagement rate, and pagination filters."
            ),
            mode=ToolMode.READ,
            required_role=UserRole.MARKETING_TEAM,
            args_schema=ListCreatorsArgs,
            handler=_handle_list_creators,
        )
    )
    registry.register(
        RegisteredTool(
            name="get_pending_content",
            description=(
                "Retrieve marketing content items in the active workspace, defaulting to 'in_review' "
                "items awaiting editorial approval or filtered by status and campaign."
            ),
            mode=ToolMode.READ,
            required_role=UserRole.MARKETING_TEAM,
            args_schema=GetPendingContentArgs,
            handler=_handle_get_pending_content,
        )
    )
    registry.register(
        RegisteredTool(
            name="search_knowledge_base",
            description=(
                "Search the active workspace's indexed Knowledge Hub documents (brand guidelines, SOPs, "
                "product docs, audience research, campaign briefs) and return source-cited excerpts."
            ),
            mode=ToolMode.READ,
            required_role=UserRole.MARKETING_TEAM,
            args_schema=SearchKnowledgeBaseArgs,
            handler=_handle_search_knowledge_base,
        )
    )
    registry.register(
        RegisteredTool(
            name="generate_campaign_report",
            description=(
                "Compile a factual marketing performance report from tracked campaign metrics and creator "
                "deliverables, explicitly distinguishing missing metrics from zero values."
            ),
            mode=ToolMode.READ,
            required_role=UserRole.MARKETING_TEAM,
            args_schema=GenerateCampaignReportArgs,
            handler=_handle_generate_campaign_report,
        )
    )
    registry.register(
        RegisteredTool(
            name="create_content_task",
            description=(
                "Propose creating a new marketing content task in the active workspace. Write action: "
                "creates a pending confirmation request and never writes before user approval."
            ),
            mode=ToolMode.WRITE,
            required_role=UserRole.MARKETING_TEAM,
            args_schema=CreateContentTaskArgs,
            preview_handler=_preview_create_content_task,
            handler=_execute_create_content_task,
        )
    )
    registry.register(
        RegisteredTool(
            name="update_content_status",
            description=(
                "Propose transitioning a content item through the approval workflow ('in_review', "
                "'approved', back to 'draft' with notes, or 'archived'). Write action requiring user confirmation."
            ),
            mode=ToolMode.WRITE,
            required_role=UserRole.MARKETING_TEAM,
            args_schema=UpdateContentStatusArgs,
            preview_handler=_preview_update_content_status,
            handler=_execute_update_content_status,
        )
    )
    return registry


ASSISTANT_TOOL_REGISTRY = build_assistant_tool_registry()
