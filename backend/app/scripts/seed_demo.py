import asyncio
import hashlib
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import AsyncSessionLocal
from app.core.logging import configure_logging, get_logger
from app.models.content import ContentRevision, GeneratedContent
from app.models.enums import (
    AssetKind,
    AssetUploadStatus,
    CampaignObjective,
    CampaignStatus,
    ContentStatus,
    ContentType,
    CreatorPlatform,
    CreatorStatus,
    DataOrigin,
    DeliverableStatus,
    KnowledgeCategory,
    KnowledgeDocStatus,
    KnowledgeSourceType,
    MarketingChannel,
)
from app.models.knowledge import KnowledgeDocument
from app.models.marketing import Campaign, CampaignCreator, CampaignMetric, Creator
from app.models.media import MediaAsset
from app.models.user import User, Workspace
from app.services.auth_service import bootstrap_demo_auth

logger = get_logger("seed_demo")


def demo_uuid(entity_type: str, slug: str) -> uuid.UUID:
    """Generate a deterministic UUIDv5 for idempotent demo seeding."""
    return uuid.uuid5(uuid.NAMESPACE_DNS, f"growthdesk.demo.{entity_type}.{slug}")


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_demo_records(
    *,
    workspace_id: uuid.UUID,
    admin_user_id: uuid.UUID,
    marketer_user_id: uuid.UUID,
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Construct interconnected demo entities tagged with data_origin='demo_seed'."""
    today = reference_date or datetime.now(UTC).date()
    now = datetime.now(UTC)

    # 1. Campaigns (mixture of active, completed, paused, draft; one draft has 0 metrics)
    camp_defs = [
        {
            "slug": "q4-product-launch-blitz",
            "name": "Q4 Product Launch Blitz",
            "objective": CampaignObjective.PRODUCT_LAUNCH,
            "status": CampaignStatus.ACTIVE,
            "channel": MarketingChannel.MULTI_CHANNEL,
            "budget": Decimal("25000.00"),
            "spent": Decimal("14250.00"),
            "target_audience": "B2B SaaS marketing directors and growth leads (50-500 employees)",
            "start_date": today - timedelta(days=35),
            "end_date": today + timedelta(days=25),
            "kpi_target": {"target_roas": 3.5, "target_conversions": 350},
            "metric_days": 30,
            "base_imp": 14500,
            "ctr": 0.032,
            "cvr": 0.048,
            "aov": Decimal("115.00"),
            "daily_spend": Decimal("475.00"),
        },
        {
            "slug": "creator-micro-influencer-sprint",
            "name": "Creator Micro-Influencer Sprint",
            "objective": CampaignObjective.BRAND_AWARENESS,
            "status": CampaignStatus.ACTIVE,
            "channel": MarketingChannel.TIKTOK,
            "budget": Decimal("12000.00"),
            "spent": Decimal("6900.00"),
            "target_audience": "Tech-savvy creators, founders, and solo operators",
            "start_date": today - timedelta(days=29),
            "end_date": today + timedelta(days=16),
            "kpi_target": {"target_impressions": 450000, "target_ctr_percent": 3.8},
            "metric_days": 30,
            "base_imp": 11200,
            "ctr": 0.038,
            "cvr": 0.035,
            "aov": Decimal("85.00"),
            "daily_spend": Decimal("230.00"),
        },
        {
            "slug": "linkedin-executive-abm",
            "name": "LinkedIn Executive ABM Push",
            "objective": CampaignObjective.LEAD_GEN,
            "status": CampaignStatus.ACTIVE,
            "channel": MarketingChannel.LINKEDIN,
            "budget": Decimal("18000.00"),
            "spent": Decimal("9600.00"),
            "target_audience": "VP Marketing, CMO, and RevOps leaders in North America",
            "start_date": today - timedelta(days=30),
            "end_date": today + timedelta(days=30),
            "kpi_target": {"target_cpa": 48.0, "target_leads": 220},
            "metric_days": 30,
            "base_imp": 6400,
            "ctr": 0.026,
            "cvr": 0.075,
            "aov": Decimal("240.00"),
            "daily_spend": Decimal("320.00"),
        },
        {
            "slug": "q3-summer-brand-awareness",
            "name": "Q3 Summer Brand Awareness",
            "objective": CampaignObjective.BRAND_AWARENESS,
            "status": CampaignStatus.COMPLETED,
            "channel": MarketingChannel.INSTAGRAM,
            "budget": Decimal("10000.00"),
            "spent": Decimal("9400.00"),
            "target_audience": "Digital agency teams and performance marketers",
            "start_date": today - timedelta(days=75),
            "end_date": today - timedelta(days=46),
            "kpi_target": {"target_roas": 2.8},
            "metric_days": 20,
            "metric_end_offset": 46,
            "base_imp": 9800,
            "ctr": 0.029,
            "cvr": 0.040,
            "aov": Decimal("110.00"),
            "daily_spend": Decimal("470.00"),
        },
        {
            "slug": "youtube-deep-dive-partnerships",
            "name": "YouTube Deep-Dive Partnerships",
            "objective": CampaignObjective.RETENTION,
            "status": CampaignStatus.PAUSED,
            "channel": MarketingChannel.YOUTUBE,
            "budget": Decimal("9000.00"),
            "spent": Decimal("4200.00"),
            "target_audience": "Existing trial users evaluating team workflow automation",
            "start_date": today - timedelta(days=25),
            "end_date": today + timedelta(days=20),
            "kpi_target": {"target_roas": 3.0},
            "metric_days": 14,
            "metric_end_offset": 5,
            "base_imp": 5200,
            "ctr": 0.031,
            "cvr": 0.055,
            "aov": Decimal("135.00"),
            "daily_spend": Decimal("300.00"),
        },
        {
            "slug": "holiday-retention-drip-preview",
            "name": "Holiday Retention Drip Preview",
            "objective": CampaignObjective.RETENTION,
            "status": CampaignStatus.DRAFT,
            "channel": MarketingChannel.EMAIL,
            "budget": Decimal("4500.00"),
            "spent": Decimal("0.00"),
            "target_audience": "Annual workspace admins eligible for expansion",
            "start_date": today + timedelta(days=5),
            "end_date": today + timedelta(days=35),
            "kpi_target": {"target_open_rate_percent": 42.0},
            "metric_days": 0,  # Intentionally empty metrics for mixed dataset verification
        },
    ]

    campaigns: list[Campaign] = []
    metrics_by_campaign: dict[uuid.UUID, list[CampaignMetric]] = {}
    camp_ids_by_slug: dict[str, uuid.UUID] = {}

    for c_def in camp_defs:
        cid = demo_uuid("campaign", str(c_def["slug"]))
        camp_ids_by_slug[str(c_def["slug"])] = cid
        campaigns.append(
            Campaign(
                id=cid,
                workspace_id=workspace_id,
                name=str(c_def["name"]),
                objective=c_def["objective"],
                status=c_def["status"],
                channel=c_def["channel"],
                budget=c_def["budget"],
                spent=c_def["spent"],
                target_audience=str(c_def["target_audience"]),
                start_date=c_def["start_date"],
                end_date=c_def["end_date"],
                kpi_target=dict(c_def["kpi_target"]),
                data_origin=DataOrigin.DEMO_SEED,
            )
        )

        days_count = int(c_def["metric_days"])
        end_offset = int(c_def.get("metric_end_offset", 0))
        camp_metrics: list[CampaignMetric] = []
        for idx in range(days_count):
            m_date = today - timedelta(days=end_offset + (days_count - 1 - idx))
            # Deterministic day-to-day wave without randomness
            wave = Decimal(str(0.85 + ((idx % 7) * 0.05)))
            imp = int(int(c_def["base_imp"]) * float(wave))
            clk = max(1, int(imp * float(c_def["ctr"])))
            conv = max(0, int(clk * float(c_def["cvr"])))
            day_spend = (c_def["daily_spend"] * wave).quantize(Decimal("0.01"))
            day_rev = (Decimal(conv) * c_def["aov"]).quantize(Decimal("0.01"))
            camp_metrics.append(
                CampaignMetric(
                    id=demo_uuid("metric", f"{c_def['slug']}.{m_date.isoformat()}"),
                    campaign_id=cid,
                    metric_date=m_date,
                    impressions=imp,
                    clicks=clk,
                    conversions=conv,
                    spend=day_spend,
                    revenue=day_rev,
                    data_origin=DataOrigin.DEMO_SEED,
                )
            )
        metrics_by_campaign[cid] = camp_metrics

    # 2. Creators across platforms, niches, and engagement rates
    creator_defs = [
        (
            "maya-lin",
            "Maya Lin",
            "@mayalin.growth",
            CreatorPlatform.TIKTOK,
            "AI & SaaS Tools",
            84500,
            Decimal("6.40"),
            Decimal("19.50"),
            CreatorStatus.ACTIVE,
            "maya.lin@demo-creators.ai",
            "Top performer for short-form product walkthroughs.",
        ),
        (
            "jordan-patel",
            "Jordan Patel",
            "@jordanpatel.tech",
            CreatorPlatform.YOUTUBE,
            "Workflow Automation",
            142000,
            Decimal("5.15"),
            Decimal("28.00"),
            CreatorStatus.ACTIVE,
            "jordan@demo-creators.ai",
            "Produces 8-minute deep-dive integrations.",
        ),
        (
            "elena-vance",
            "Elena Vance",
            "@elenavance.revops",
            CreatorPlatform.LINKEDIN,
            "B2B Marketing",
            58000,
            Decimal("4.85"),
            Decimal("31.00"),
            CreatorStatus.ACTIVE,
            "elena@demo-creators.ai",
            "Strong executive engagement among VP Marketing peers.",
        ),
        (
            "devon-brooks",
            "Devon Brooks",
            "@devoncreates",
            CreatorPlatform.INSTAGRAM,
            "Creator Economy",
            96000,
            Decimal("5.90"),
            Decimal("21.00"),
            CreatorStatus.ACTIVE,
            "devon@demo-creators.ai",
            "Specializes in Reels carousels and creator ops tips.",
        ),
        (
            "sofia-alvarez",
            "Sofia Alvarez",
            "@sofiadesignops",
            CreatorPlatform.INSTAGRAM,
            "Product Design",
            43000,
            Decimal("4.35"),
            Decimal("17.50"),
            CreatorStatus.OUTREACH,
            "sofia@demo-creators.ai",
            "Warm outreach for Q4 visual storytelling.",
        ),
        (
            "liam-oconnor",
            "Liam O'Connor",
            "@liambuilds",
            CreatorPlatform.YOUTUBE,
            "AI & SaaS Tools",
            67500,
            Decimal("3.95"),
            Decimal("25.00"),
            CreatorStatus.PAUSED,
            "liam@demo-creators.ai",
            "Paused between Q3 and Q1 sponsorship slots.",
        ),
        (
            "aria-chen",
            "Aria Chen",
            "@ariachen.gtm",
            CreatorPlatform.LINKEDIN,
            "B2B Marketing",
            31000,
            Decimal("7.10"),
            Decimal("26.50"),
            CreatorStatus.PROSPECT,
            "aria@demo-creators.ai",
            "High comment-to-impression ratio on GTM playbooks.",
        ),
        (
            "marcus-cole",
            "Marcus Cole",
            "@marcusclips",
            CreatorPlatform.TIKTOK,
            "Creator Economy",
            118000,
            Decimal("4.60"),
            Decimal("18.00"),
            CreatorStatus.ACTIVE,
            "marcus@demo-creators.ai",
            "Fast turnaround on UGC testimonial variations.",
        ),
    ]
    creators: list[Creator] = []
    creator_ids_by_slug: dict[str, uuid.UUID] = {}
    for slug, name, handle, plat, niche, followers, eng, cpm, st, email, notes in creator_defs:
        cr_id = demo_uuid("creator", slug)
        creator_ids_by_slug[slug] = cr_id
        creators.append(
            Creator(
                id=cr_id,
                workspace_id=workspace_id,
                name=name,
                handle=handle,
                platform=plat,
                niche=niche,
                followers_count=followers,
                engagement_rate=eng,
                avg_cpm=cpm,
                status=st,
                contact_email=email,
                notes=notes,
                data_origin=DataOrigin.DEMO_SEED,
            )
        )

    # 3. MediaAsset metadata (strictly metadata-only: upload_status='pending', no fake S3 objects)
    asset_defs = [
        (
            "brand-playbook-pdf",
            "q4-product-launch-blitz",
            "growthdesk-brand-playbook-2026.pdf",
            "application/pdf",
            245760,
            AssetKind.DOCUMENT,
            "demo/documents/growthdesk-brand-playbook-2026.pdf",
        ),
        (
            "product-spec-md",
            "q4-product-launch-blitz",
            "growthdesk-feature-matrix.md",
            "text/markdown",
            18432,
            AssetKind.DOCUMENT,
            "demo/documents/growthdesk-feature-matrix.md",
        ),
        (
            "persona-guide-txt",
            "linkedin-executive-abm",
            "b2b-cmo-audience-personas.txt",
            "text/plain",
            12288,
            AssetKind.DOCUMENT,
            "demo/documents/b2b-cmo-audience-personas.txt",
        ),
        (
            "launch-hero-png",
            "q4-product-launch-blitz",
            "q4-launch-hero-banner.png",
            "image/png",
            512000,
            AssetKind.IMAGE,
            "demo/images/q4-launch-hero-banner.png",
        ),
    ]
    assets: list[MediaAsset] = []
    asset_ids_by_slug: dict[str, uuid.UUID] = {}
    for slug, camp_slug, filename, mime, size_b, kind, s3_suffix in asset_defs:
        aid = demo_uuid("asset", slug)
        asset_ids_by_slug[slug] = aid
        assets.append(
            MediaAsset(
                id=aid,
                workspace_id=workspace_id,
                uploaded_by_user_id=admin_user_id,
                campaign_id=camp_ids_by_slug[camp_slug],
                s3_bucket="demo-metadata-only",
                s3_key=f"workspaces/{workspace_id}/{s3_suffix}",
                original_filename=filename,
                content_type=mime,
                size_bytes=size_b,
                asset_kind=kind,
                checksum_sha256=_sha256(f"{slug}:{filename}"),
                upload_status=AssetUploadStatus.PENDING,
                data_origin=DataOrigin.DEMO_SEED,
            )
        )

    # 4. Campaign-Creator assignments & deliverables
    assignment_defs = [
        (
            "a1",
            "q4-product-launch-blitz",
            "maya-lin",
            "2x TikTok Product Walkthroughs",
            Decimal("1800.00"),
            DeliverableStatus.PUBLISHED,
            today - timedelta(days=5),
            None,
        ),
        (
            "a2",
            "q4-product-launch-blitz",
            "devon-brooks",
            "3x Instagram Reels + Story Set",
            Decimal("2200.00"),
            DeliverableStatus.IN_REVIEW,
            today + timedelta(days=4),
            asset_ids_by_slug["launch-hero-png"],
        ),
        (
            "a3",
            "creator-micro-influencer-sprint",
            "marcus-cole",
            "4x UGC Testimonial Clips",
            Decimal("1600.00"),
            DeliverableStatus.BRIEFED,
            today + timedelta(days=7),
            None,
        ),
        (
            "a4",
            "linkedin-executive-abm",
            "elena-vance",
            "2x LinkedIn Thought-Leadership Posts",
            Decimal("2400.00"),
            DeliverableStatus.PUBLISHED,
            today - timedelta(days=3),
            None,
        ),
        (
            "a5",
            "q3-summer-brand-awareness",
            "devon-brooks",
            "Q3 Launch Reel Package",
            Decimal("1950.00"),
            DeliverableStatus.PUBLISHED,
            today - timedelta(days=50),
            None,
        ),
        (
            "a6",
            "youtube-deep-dive-partnerships",
            "jordan-patel",
            "1x 8-min Workflow Integration Video",
            Decimal("3200.00"),
            DeliverableStatus.ASSIGNED,
            today + timedelta(days=12),
            None,
        ),
    ]
    assignments: list[CampaignCreator] = []
    for slug, camp_slug, cr_slug, deliv, fee, st, due, a_id in assignment_defs:
        assignments.append(
            CampaignCreator(
                id=demo_uuid("assignment", slug),
                campaign_id=camp_ids_by_slug[camp_slug],
                creator_id=creator_ids_by_slug[cr_slug],
                deliverable_type=deliv,
                fee=fee,
                status=st,
                due_date=due,
                asset_id=a_id,
            )
        )

    # 5. Knowledge Documents (pending Pinecone indexing in Milestone 3)
    doc_defs = [
        (
            "brand-playbook",
            "brand-playbook-pdf",
            "GrowthDesk Brand Voice & Messaging Playbook",
            KnowledgeCategory.BRAND_GUIDELINES,
            KnowledgeSourceType.PDF,
        ),
        (
            "feature-matrix",
            "product-spec-md",
            "GrowthDesk AI Platform Feature Matrix",
            KnowledgeCategory.PRODUCT_DOCS,
            KnowledgeSourceType.MARKDOWN,
        ),
        (
            "cmo-personas",
            "persona-guide-txt",
            "Enterprise CMO & Marketing Ops Personas",
            KnowledgeCategory.AUDIENCE_PERSONA,
            KnowledgeSourceType.TEXT,
        ),
    ]
    knowledge_docs: list[KnowledgeDocument] = []
    doc_ids_by_slug: dict[str, uuid.UUID] = {}
    for slug, asset_slug, title, cat, src_type in doc_defs:
        did = demo_uuid("knowledge_doc", slug)
        doc_ids_by_slug[slug] = did
        knowledge_docs.append(
            KnowledgeDocument(
                id=did,
                workspace_id=workspace_id,
                asset_id=asset_ids_by_slug[asset_slug],
                created_by_user_id=admin_user_id,
                title=title,
                category=cat,
                source_type=src_type,
                content_hash=_sha256(f"knowledge:{slug}:{title}"),
                chunk_count=0,
                status=KnowledgeDocStatus.PROCESSING,
                error_message=None,
                data_origin=DataOrigin.DEMO_SEED,
            )
        )

    # 6. Generated Content across all 5 approval statuses + revision history
    content_defs = [
        {
            "slug": "q4-linkedin-ad-in-review",
            "camp_slug": "q4-product-launch-blitz",
            "asset_slug": "launch-hero-png",
            "type": ContentType.AD_COPY,
            "platform": "linkedin",
            "tone": "executive",
            "brief": "Promote Q4 automation release to VP Marketing buyers.",
            "body": "Stop stitching spreadsheets across 6 tools. GrowthDesk AI unifies campaign tracking, creator deliverables, and brand-grounded content workflows in one workspace.",
            "rag_docs": [str(doc_ids_by_slug["brand-playbook"])],
            "status": ContentStatus.IN_REVIEW,
            "review_notes": "Submitted for brand voice check before campaign kickoff.",
            "reviewed_by": None,
            "reviewed_at": None,
            "approved_at": None,
            "publish_target": None,
            "external_publish_id": None,
            "published_at": None,
        },
        {
            "slug": "tiktok-creator-brief-in-review",
            "camp_slug": "creator-micro-influencer-sprint",
            "asset_slug": None,
            "type": ContentType.CREATOR_BRIEF,
            "platform": "tiktok",
            "tone": "conversational",
            "brief": "30-second hook structure for micro-influencer UGC sprint.",
            "body": "Hook (0-3s): 'Here is how our marketing team cut campaign brief prep from 3 hours to 15 minutes.' Show dashboard overview, then highlight one concrete metric.",
            "rag_docs": [str(doc_ids_by_slug["feature-matrix"])],
            "status": ContentStatus.IN_REVIEW,
            "review_notes": "Awaiting creator manager sign-off on deliverable talking points.",
            "reviewed_by": None,
            "reviewed_at": None,
            "approved_at": None,
            "publish_target": None,
            "external_publish_id": None,
            "published_at": None,
        },
        {
            "slug": "abm-email-sequence-approved",
            "camp_slug": "linkedin-executive-abm",
            "asset_slug": None,
            "type": ContentType.EMAIL_SEQUENCE,
            "platform": "email",
            "tone": "consultative",
            "brief": "3-touch outbound sequence for B2B RevOps leaders.",
            "body": "Subject: Cutting campaign reporting overhead by 40%\n\nHi {{first_name}}, most marketing teams spend Monday mornings reconciling spreadsheets across creator agencies and ad channels...",
            "rag_docs": [str(doc_ids_by_slug["cmo-personas"]), str(doc_ids_by_slug["brand-playbook"])],
            "status": ContentStatus.APPROVED,
            "review_notes": "Approved by Admin for manual HubSpot sequence upload.",
            "reviewed_by": admin_user_id,
            "reviewed_at": now - timedelta(days=2),
            "approved_at": now - timedelta(days=2),
            "publish_target": None,
            "external_publish_id": None,
            "published_at": None,
        },
        {
            "slug": "q3-recap-social-published",
            "camp_slug": "q3-summer-brand-awareness",
            "asset_slug": None,
            "type": ContentType.SOCIAL_POST,
            "platform": "linkedin",
            "tone": "authoritative",
            "brief": "Share Q3 brand campaign benchmark takeaways.",
            "body": "What drove 3.1x blended ROAS in our Q3 creator sprint? Tighter creator briefs, faster review cycles, and unified attribution.",
            "rag_docs": [str(doc_ids_by_slug["brand-playbook"])],
            "status": ContentStatus.PUBLISHED,
            "review_notes": "Published historical demo benchmark post.",
            "reviewed_by": admin_user_id,
            "reviewed_at": now - timedelta(days=30),
            "approved_at": now - timedelta(days=30),
            "publish_target": "linkedin",
            "external_publish_id": "demo-seed-linkedin-2026-001",
            "published_at": now - timedelta(days=29),
        },
        {
            "slug": "holiday-landing-hero-draft",
            "camp_slug": "holiday-retention-drip-preview",
            "asset_slug": None,
            "type": ContentType.LANDING_HERO,
            "platform": "web",
            "tone": "clear",
            "brief": "Hero headline and subcopy for year-end expansion offer.",
            "body": "Headline: Scale your marketing ops without adding headcount.\nSubheadline: Centralize creator workflows, brand knowledge, and performance analytics.",
            "rag_docs": [],
            "status": ContentStatus.DRAFT,
            "review_notes": None,
            "reviewed_by": None,
            "reviewed_at": None,
            "approved_at": None,
            "publish_target": None,
            "external_publish_id": None,
            "published_at": None,
        },
        {
            "slug": "legacy-q2-ad-archived",
            "camp_slug": "q3-summer-brand-awareness",
            "asset_slug": None,
            "type": ContentType.AD_COPY,
            "platform": "instagram",
            "tone": "bold",
            "brief": "Superseded summer promo variant.",
            "body": "Upgrade your marketing workflow this summer with unified creator tracking.",
            "rag_docs": [],
            "status": ContentStatus.ARCHIVED,
            "review_notes": "Archived after Q3 creative refresh.",
            "reviewed_by": admin_user_id,
            "reviewed_at": now - timedelta(days=45),
            "approved_at": None,
            "publish_target": None,
            "external_publish_id": None,
            "published_at": None,
        },
    ]

    contents: list[GeneratedContent] = []
    revisions: list[ContentRevision] = []
    for c_item in content_defs:
        co_id = demo_uuid("content", str(c_item["slug"]))
        a_slug = c_item["asset_slug"]
        co = GeneratedContent(
            id=co_id,
            workspace_id=workspace_id,
            campaign_id=camp_ids_by_slug[str(c_item["camp_slug"])],
            asset_id=asset_ids_by_slug[str(a_slug)] if a_slug else None,
            created_by_user_id=marketer_user_id,
            content_type=c_item["type"],
            platform=str(c_item["platform"]),
            tone=str(c_item["tone"]),
            prompt_brief=str(c_item["brief"]),
            generated_body=str(c_item["body"]),
            used_rag_doc_ids=list(c_item["rag_docs"]),
            model_name="llama-3.3-70b-versatile",
            status=c_item["status"],
            review_notes=c_item["review_notes"],
            reviewed_by_user_id=c_item["reviewed_by"],
            reviewed_at=c_item["reviewed_at"],
            approved_at=c_item["approved_at"],
            publish_target=c_item["publish_target"],
            external_publish_id=c_item["external_publish_id"],
            published_at=c_item["published_at"],
            data_origin=DataOrigin.DEMO_SEED,
        )
        contents.append(co)

        if c_item["status"] != ContentStatus.DRAFT:
            revisions.append(
                ContentRevision(
                    id=demo_uuid("content_revision", str(c_item["slug"])),
                    content_id=co_id,
                    previous_status=ContentStatus.DRAFT,
                    new_status=c_item["status"],
                    body_snapshot=str(c_item["body"]),
                    changed_by_user_id=c_item["reviewed_by"] or marketer_user_id,
                    note=c_item["review_notes"],
                )
            )

    return {
        "campaigns": campaigns,
        "metrics_by_campaign": metrics_by_campaign,
        "creators": creators,
        "assets": assets,
        "assignments": assignments,
        "knowledge_docs": knowledge_docs,
        "contents": contents,
        "revisions": revisions,
    }


async def seed_demo_data(db: AsyncSession, settings: Settings) -> dict[str, Any]:
    """Idempotently bootstrap demo auth and populate realistic GrowthDesk demo records."""
    await bootstrap_demo_auth(db, settings)

    demo_ws = (await db.execute(select(Workspace).where(Workspace.slug == "growthdesk-demo"))).scalar_one()
    admin_user = (
        await db.execute(select(User).where(User.email == settings.DEMO_ADMIN_EMAIL.lower()))
    ).scalar_one()
    marketer_user = (
        await db.execute(select(User).where(User.email == settings.DEMO_MARKETER_EMAIL.lower()))
    ).scalar_one()

    bundle = build_demo_records(
        workspace_id=demo_ws.id,
        admin_user_id=admin_user.id,
        marketer_user_id=marketer_user.id,
    )

    inserted: dict[str, int] = {
        "campaigns": 0,
        "campaign_metrics": 0,
        "creators": 0,
        "media_assets": 0,
        "campaign_creators": 0,
        "knowledge_documents": 0,
        "generated_contents": 0,
        "content_revisions": 0,
    }

    # 1. Campaigns
    for camp in bundle["campaigns"]:
        exists = (await db.execute(select(Campaign.id).where(Campaign.id == camp.id))).scalar_one_or_none()
        if not exists:
            db.add(camp)
            inserted["campaigns"] += 1
    await db.flush()

    # 2. Campaign Metrics (skip campaign if it already has demo_seed metrics so counts stay stable across days)
    for camp_id, metric_list in bundle["metrics_by_campaign"].items():
        if not metric_list:
            continue
        existing_demo_count = int(
            (
                await db.execute(
                    select(func.count(CampaignMetric.id)).where(
                        CampaignMetric.campaign_id == camp_id,
                        CampaignMetric.data_origin == DataOrigin.DEMO_SEED,
                    )
                )
            ).scalar_one()
            or 0
        )
        if existing_demo_count > 0:
            continue
        for metric in metric_list:
            date_exists = (
                await db.execute(
                    select(CampaignMetric.id).where(
                        CampaignMetric.campaign_id == camp_id,
                        CampaignMetric.metric_date == metric.metric_date,
                    )
                )
            ).scalar_one_or_none()
            if not date_exists:
                db.add(metric)
                inserted["campaign_metrics"] += 1

    # 3. Creators (check both id and active handle in workspace to protect user_created records)
    for creator in bundle["creators"]:
        exists = (
            await db.execute(
                select(Creator.id).where(
                    (Creator.id == creator.id)
                    | (
                        (Creator.workspace_id == demo_ws.id)
                        & (Creator.handle == creator.handle)
                        & (Creator.deleted_at.is_(None))
                    )
                )
            )
        ).scalar_one_or_none()
        if not exists:
            db.add(creator)
            inserted["creators"] += 1
    await db.flush()

    # 4. MediaAssets (check id and s3_key)
    for asset in bundle["assets"]:
        exists = (
            await db.execute(
                select(MediaAsset.id).where((MediaAsset.id == asset.id) | (MediaAsset.s3_key == asset.s3_key))
            )
        ).scalar_one_or_none()
        if not exists:
            db.add(asset)
            inserted["media_assets"] += 1
    await db.flush()

    # 5. CampaignCreator assignments
    for assignment in bundle["assignments"]:
        exists = (
            await db.execute(select(CampaignCreator.id).where(CampaignCreator.id == assignment.id))
        ).scalar_one_or_none()
        if not exists:
            db.add(assignment)
            inserted["campaign_creators"] += 1

    # 6. KnowledgeDocuments
    for doc in bundle["knowledge_docs"]:
        exists = (
            await db.execute(select(KnowledgeDocument.id).where(KnowledgeDocument.id == doc.id))
        ).scalar_one_or_none()
        if not exists:
            db.add(doc)
            inserted["knowledge_documents"] += 1

    # 7. GeneratedContents & ContentRevisions
    for content in bundle["contents"]:
        exists = (
            await db.execute(select(GeneratedContent.id).where(GeneratedContent.id == content.id))
        ).scalar_one_or_none()
        if not exists:
            db.add(content)
            inserted["generated_contents"] += 1
    await db.flush()

    for rev in bundle["revisions"]:
        exists = (
            await db.execute(select(ContentRevision.id).where(ContentRevision.id == rev.id))
        ).scalar_one_or_none()
        if not exists:
            db.add(rev)
            inserted["content_revisions"] += 1

    await db.commit()
    logger.info("demo_seed_completed", extra={"workspace_id": str(demo_ws.id), "inserted": inserted})
    return {
        "workspace_id": str(demo_ws.id),
        "workspace_slug": demo_ws.slug,
        "inserted": inserted,
    }


async def collect_workspace_counts(db: AsyncSession, workspace_id: uuid.UUID) -> dict[str, int]:
    """Return current table counts for a workspace without exposing sensitive data."""
    camp_count = int(
        (
            await db.execute(
                select(func.count(Campaign.id)).where(
                    Campaign.workspace_id == workspace_id, Campaign.deleted_at.is_(None)
                )
            )
        ).scalar_one()
        or 0
    )
    metric_count = int(
        (
            await db.execute(
                select(func.count(CampaignMetric.id))
                .join(Campaign, Campaign.id == CampaignMetric.campaign_id)
                .where(Campaign.workspace_id == workspace_id)
            )
        ).scalar_one()
        or 0
    )
    creator_count = int(
        (
            await db.execute(
                select(func.count(Creator.id)).where(
                    Creator.workspace_id == workspace_id, Creator.deleted_at.is_(None)
                )
            )
        ).scalar_one()
        or 0
    )
    assignment_count = int(
        (
            await db.execute(
                select(func.count(CampaignCreator.id))
                .join(Campaign, Campaign.id == CampaignCreator.campaign_id)
                .where(Campaign.workspace_id == workspace_id)
            )
        ).scalar_one()
        or 0
    )
    asset_count = int(
        (
            await db.execute(select(func.count(MediaAsset.id)).where(MediaAsset.workspace_id == workspace_id))
        ).scalar_one()
        or 0
    )
    doc_count = int(
        (
            await db.execute(
                select(func.count(KnowledgeDocument.id)).where(KnowledgeDocument.workspace_id == workspace_id)
            )
        ).scalar_one()
        or 0
    )
    content_count = int(
        (
            await db.execute(
                select(func.count(GeneratedContent.id)).where(GeneratedContent.workspace_id == workspace_id)
            )
        ).scalar_one()
        or 0
    )
    revision_count = int(
        (
            await db.execute(
                select(func.count(ContentRevision.id))
                .join(GeneratedContent, GeneratedContent.id == ContentRevision.content_id)
                .where(GeneratedContent.workspace_id == workspace_id)
            )
        ).scalar_one()
        or 0
    )
    return {
        "campaigns": camp_count,
        "campaign_metrics": metric_count,
        "creators": creator_count,
        "campaign_creators": assignment_count,
        "media_assets": asset_count,
        "knowledge_documents": doc_count,
        "generated_contents": content_count,
        "content_revisions": revision_count,
    }


async def main() -> None:
    settings = get_settings()
    configure_logging(settings)
    async with AsyncSessionLocal() as db:
        result = await seed_demo_data(db, settings)
        ws_id = uuid.UUID(result["workspace_id"])
        totals = await collect_workspace_counts(db, ws_id)
        print(f"Demo seed complete for workspace '{result['workspace_slug']}' ({result['workspace_id']}).")
        print(f"Newly inserted rows: {result['inserted']}")
        print(f"Current workspace totals: {totals}")


if __name__ == "__main__":
    asyncio.run(main())
