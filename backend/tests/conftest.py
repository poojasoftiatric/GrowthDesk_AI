import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.assistant import AssistantMessage, AssistantPendingAction, AssistantSession
from app.models.content import ContentRevision, ContentTask, GeneratedContent
from app.models.enums import (
    AssetKind,
    AssetUploadStatus,
    CampaignObjective,
    CampaignStatus,
    ContentStatus,
    ContentTaskStatus,
    ContentType,
    CreatorPlatform,
    CreatorStatus,
    DataOrigin,
    DeliverableStatus,
    KnowledgeCategory,
    KnowledgeDocStatus,
    MarketingChannel,
    MessageRole,
    PendingActionStatus,
    UserRole,
)
from app.models.knowledge import KnowledgeDocument, KnowledgeDocumentText
from app.models.marketing import Campaign, CampaignCreator, Creator
from app.models.media import MediaAsset
from app.models.user import User, Workspace, WorkspaceMember


@dataclass
class InMemoryStore:
    users: dict[uuid.UUID, User] = field(default_factory=dict)
    workspaces: dict[uuid.UUID, Workspace] = field(default_factory=dict)
    memberships: list[WorkspaceMember] = field(default_factory=list)
    campaigns: dict[uuid.UUID, Campaign] = field(default_factory=dict)
    creators: dict[uuid.UUID, Creator] = field(default_factory=dict)
    assignments: dict[uuid.UUID, CampaignCreator] = field(default_factory=dict)
    metrics: list[dict[str, Any]] = field(default_factory=list)
    assets: dict[uuid.UUID, MediaAsset] = field(default_factory=dict)
    contents: dict[uuid.UUID, GeneratedContent] = field(default_factory=dict)
    content_revisions: dict[uuid.UUID, list[ContentRevision]] = field(default_factory=dict)
    content_tasks: dict[uuid.UUID, ContentTask] = field(default_factory=dict)
    knowledge_docs: dict[uuid.UUID, KnowledgeDocument] = field(default_factory=dict)
    knowledge_texts: dict[uuid.UUID, KnowledgeDocumentText] = field(default_factory=dict)
    assistant_sessions: dict[uuid.UUID, AssistantSession] = field(default_factory=dict)
    assistant_messages: dict[uuid.UUID, AssistantMessage] = field(default_factory=dict)
    assistant_pending_actions: dict[uuid.UUID, AssistantPendingAction] = field(default_factory=dict)
    action_locks: dict[uuid.UUID, asyncio.Lock] = field(default_factory=dict)


class DummyAsyncSession:
    """Minimal session stub supporting simulated row locks for dependency-overridden API tests."""

    def __init__(self) -> None:
        self._held_locks: list[asyncio.Lock] = []

    async def acquire_lock(self, lock: asyncio.Lock) -> None:
        if lock not in self._held_locks:
            await lock.acquire()
            self._held_locks.append(lock)

    def _release_locks(self) -> None:
        while self._held_locks:
            lock = self._held_locks.pop()
            if lock.locked():
                lock.release()

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        self._release_locks()

    async def rollback(self) -> None:
        self._release_locks()

    async def refresh(self, obj: Any) -> None:
        return None

    async def close(self) -> None:
        self._release_locks()


@pytest.fixture
def demo_store() -> InMemoryStore:
    store = InMemoryStore()
    now = datetime.now(UTC)

    admin_id = uuid.uuid4()
    marketer_id = uuid.uuid4()
    ws_demo_id = uuid.uuid4()
    ws_other_id = uuid.uuid4()

    store.users[admin_id] = User(
        id=admin_id,
        email="admin@growthdesk.ai",
        full_name="Alex Admin",
        hashed_password=hash_password("AdminDemo!2026"),
        role=UserRole.ADMIN,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    store.users[marketer_id] = User(
        id=marketer_id,
        email="marketer@growthdesk.ai",
        full_name="Maya Marketer",
        hashed_password=hash_password("MarketerDemo!2026"),
        role=UserRole.MARKETING_TEAM,
        is_active=True,
        created_at=now,
        updated_at=now,
    )

    store.workspaces[ws_demo_id] = Workspace(
        id=ws_demo_id,
        name="Demo Workspace",
        slug="demo-ws",
        description="Primary demo workspace",
        pinecone_namespace="ws_demo",
        is_demo=True,
        created_at=now,
        updated_at=now,
    )
    store.workspaces[ws_other_id] = Workspace(
        id=ws_other_id,
        name="Executive Workspace",
        slug="exec-ws",
        description="Isolated admin workspace",
        pinecone_namespace="ws_exec",
        is_demo=False,
        created_at=now,
        updated_at=now,
    )

    store.memberships.extend(
        [
            WorkspaceMember(id=uuid.uuid4(), workspace_id=ws_demo_id, user_id=admin_id, role=UserRole.ADMIN),
            WorkspaceMember(id=uuid.uuid4(), workspace_id=ws_other_id, user_id=admin_id, role=UserRole.ADMIN),
            WorkspaceMember(
                id=uuid.uuid4(),
                workspace_id=ws_demo_id,
                user_id=marketer_id,
                role=UserRole.MARKETING_TEAM,
            ),
        ]
    )

    # Seed one asset in other workspace to verify cross-workspace asset checks
    other_asset_id = uuid.uuid4()
    store.assets[other_asset_id] = MediaAsset(
        id=other_asset_id,
        workspace_id=ws_other_id,
        uploaded_by_user_id=admin_id,
        s3_bucket="demo-bucket",
        s3_key=f"workspaces/{ws_other_id}/video/sample.mp4",
        original_filename="sample.mp4",
        content_type="video/mp4",
        size_bytes=1024,
        asset_kind=AssetKind.VIDEO,
        upload_status=AssetUploadStatus.UPLOADED,
        data_origin=DataOrigin.USER_CREATED,
        created_at=now,
        updated_at=now,
    )

    # Seed one creator in other workspace to verify cross-workspace isolation
    other_creator_id = uuid.uuid4()
    store.creators[other_creator_id] = Creator(
        id=other_creator_id,
        workspace_id=ws_other_id,
        name="Secret Exec Creator",
        handle="@exec_creator",
        platform=CreatorPlatform.LINKEDIN,
        niche="Enterprise AI",
        followers_count=85000,
        engagement_rate=Decimal("5.20"),
        avg_cpm=Decimal("32.00"),
        status=CreatorStatus.ACTIVE,
        contact_email="exec@creator.io",
        data_origin=DataOrigin.USER_CREATED,
        created_at=now,
        updated_at=now,
    )

    # Seed one completed campaign with historical metrics in demo workspace
    hist_camp_id = uuid.uuid4()
    store.campaigns[hist_camp_id] = Campaign(
        id=hist_camp_id,
        workspace_id=ws_demo_id,
        name="Q3 Historical Campaign",
        objective=CampaignObjective.PRODUCT_LAUNCH,
        status=CampaignStatus.COMPLETED,
        channel=MarketingChannel.INSTAGRAM,
        budget=Decimal("5000.00"),
        spent=Decimal("4200.00"),
        target_audience="Growth marketers",
        start_date=date(2026, 7, 1),
        end_date=date(2026, 9, 30),
        kpi_target={"target_roas": 3.0},
        data_origin=DataOrigin.DEMO_SEED,
        created_at=now,
        updated_at=now,
    )
    store.metrics.append(
        {
            "campaign_id": hist_camp_id,
            "metric_date": date(2026, 9, 15),
            "impressions": 120000,
            "clicks": 3600,
            "conversions": 180,
            "spend": Decimal("4200.00"),
            "revenue": Decimal("14700.00"),
        }
    )

    return store


@pytest.fixture
def stage2a_client(monkeypatch: pytest.MonkeyPatch, demo_store: InMemoryStore):
    """Provide an AsyncClient wired to real auth/deps/services with an in-memory store."""
    from app.api import deps
    from app.repositories import (
        analytics_repo,
        asset_repo,
        assistant_repo,
        campaign_repo,
        content_repo,
        content_task_repo,
        creator_repo,
        knowledge_document_repo,
    )
    from app.services import auth_service

    cfg = Settings(JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-chars-long")
    app.dependency_overrides[get_settings] = lambda: cfg

    async def fake_get_user_by_id(_db: Any, user_id: uuid.UUID) -> User | None:
        return demo_store.users.get(user_id)

    async def fake_list_workspace_members(_db: Any, workspace_id: uuid.UUID) -> list[Any]:
        from app.schemas.auth import WorkspaceMemberRead

        members = [m for m in demo_store.memberships if m.workspace_id == workspace_id]
        out = []
        for m in members:
            u = demo_store.users.get(m.user_id)
            if u:
                out.append(
                    WorkspaceMemberRead(
                        user_id=u.id,
                        full_name=u.full_name,
                        first_name=u.first_name,
                        last_name=u.last_name,
                        role=m.role,
                        is_active=u.is_active,
                        joined_at=m.created_at,
                    )
                )
        return out

    async def fake_get_workspace_member(
        _db: Any, workspace_id: uuid.UUID, user_id: uuid.UUID
    ) -> WorkspaceMember | None:
        return next(
            (m for m in demo_store.memberships if m.workspace_id == workspace_id and m.user_id == user_id),
            None,
        )

    monkeypatch.setattr(auth_service, "get_user_by_id", fake_get_user_by_id)
    monkeypatch.setattr(auth_service, "list_workspace_members", fake_list_workspace_members)
    monkeypatch.setattr(auth_service, "get_workspace_member", fake_get_workspace_member)
    monkeypatch.setattr(deps, "get_user_by_id", fake_get_user_by_id)

    async def fake_require_workspace_access(
        x_workspace_id: uuid.UUID,
        current_user: User,
        db: Any,
    ) -> deps.WorkspaceContext:
        ws = demo_store.workspaces.get(x_workspace_id)
        if not ws:
            from app.core.exceptions import NotFoundError

            raise NotFoundError(f"Workspace '{x_workspace_id}' does not exist.")
        membership = next(
            (m for m in demo_store.memberships if m.workspace_id == ws.id and m.user_id == current_user.id),
            None,
        )
        if not membership:
            from app.core.exceptions import AuthorizationError

            raise AuthorizationError(
                "Workspace access denied: your account is not a member of this workspace."
            )
        return deps.WorkspaceContext(user=current_user, workspace=ws, member_role=membership.role)

    # Patch SQLAlchemy queries inside deps.require_workspace_access via a lightweight session proxy
    class StoreQuerySession(DummyAsyncSession):
        async def execute(self, stmt: Any) -> Any:
            sql_text = str(stmt)
            params = stmt.compile().params
            values = list(params.values())

            class _Result:
                def __init__(self, row: Any) -> None:
                    self._row = row

                def scalar_one_or_none(self) -> Any:
                    return self._row

            if "FROM workspaces" in sql_text:
                ws_id = values[0]
                return _Result(demo_store.workspaces.get(ws_id))
            if "FROM workspace_members" in sql_text:
                ws_id, uid = values[0], values[1]
                member = next(
                    (m for m in demo_store.memberships if m.workspace_id == ws_id and m.user_id == uid),
                    None,
                )
                return _Result(member)
            return _Result(None)

    async def fake_get_db():
        session = StoreQuerySession()
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

    app.dependency_overrides[get_db] = fake_get_db

    # Patch campaign_repo
    async def fake_list_campaigns(
        _db: Any,
        workspace_id: uuid.UUID,
        *,
        status: CampaignStatus | None = None,
        channel: MarketingChannel | None = None,
        objective: CampaignObjective | None = None,
        data_origin: DataOrigin | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Campaign], int]:
        rows = [
            c
            for c in demo_store.campaigns.values()
            if c.workspace_id == workspace_id and c.deleted_at is None
        ]
        if status is not None:
            rows = [c for c in rows if c.status == status]
        if channel is not None:
            rows = [c for c in rows if c.channel == channel]
        if objective is not None:
            rows = [c for c in rows if c.objective == objective]
        if data_origin is not None:
            rows = [c for c in rows if c.data_origin == data_origin]
        if search:
            q = search.strip().lower()
            rows = [c for c in rows if q in c.name.lower() or q in c.target_audience.lower()]
        total = len(rows)
        offset = (page - 1) * page_size
        return rows[offset : offset + page_size], total

    async def fake_get_campaign(_db: Any, workspace_id: uuid.UUID, campaign_id: uuid.UUID) -> Campaign | None:
        c = demo_store.campaigns.get(campaign_id)
        if not c or c.workspace_id != workspace_id or c.deleted_at is not None:
            return None
        return c

    async def fake_create_campaign(_db: Any, campaign: Campaign) -> Campaign:
        now = datetime.now(UTC)
        campaign.id = campaign.id or uuid.uuid4()
        campaign.created_at = now
        campaign.updated_at = now
        demo_store.campaigns[campaign.id] = campaign
        return campaign

    async def fake_save_campaign(_db: Any, campaign: Campaign) -> Campaign:
        campaign.updated_at = datetime.now(UTC)
        demo_store.campaigns[campaign.id] = campaign
        return campaign

    async def fake_soft_delete_campaign(_db: Any, campaign: Campaign) -> None:
        campaign.deleted_at = datetime.now(UTC)

    async def fake_get_metrics_agg(
        _db: Any,
        workspace_id: uuid.UUID,
        campaign_ids: list[uuid.UUID],
        *,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict[uuid.UUID, dict[str, Any]]:
        out: dict[uuid.UUID, dict[str, Any]] = {}
        for cid in campaign_ids:
            camp = demo_store.campaigns.get(cid)
            if not camp or camp.workspace_id != workspace_id:
                continue
            rows = [m for m in demo_store.metrics if m["campaign_id"] == cid]
            if date_from is not None:
                rows = [r for r in rows if r["metric_date"] >= date_from]
            if date_to is not None:
                rows = [r for r in rows if r["metric_date"] <= date_to]
            if rows:
                out[cid] = {
                    "impressions": sum(r["impressions"] for r in rows),
                    "clicks": sum(r["clicks"] for r in rows),
                    "conversions": sum(r["conversions"] for r in rows),
                    "tracked_spend": sum((r["spend"] for r in rows), Decimal("0.00")),
                    "revenue": sum((r["revenue"] for r in rows), Decimal("0.00")),
                }
        return out

    async def fake_get_assignment_counts(
        _db: Any, workspace_id: uuid.UUID, campaign_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, int]:
        counts: dict[uuid.UUID, int] = {}
        for a in demo_store.assignments.values():
            camp = demo_store.campaigns.get(a.campaign_id)
            if camp and camp.workspace_id == workspace_id and a.campaign_id in campaign_ids:
                counts[a.campaign_id] = counts.get(a.campaign_id, 0) + 1
        return counts

    async def fake_list_assignments(
        _db: Any, workspace_id: uuid.UUID, campaign_id: uuid.UUID
    ) -> list[tuple[CampaignCreator, Creator]]:
        camp = demo_store.campaigns.get(campaign_id)
        if not camp or camp.workspace_id != workspace_id or camp.deleted_at is not None:
            return []
        result = []
        for a in demo_store.assignments.values():
            if a.campaign_id == campaign_id:
                creator = demo_store.creators.get(a.creator_id)
                if creator and creator.workspace_id == workspace_id:
                    result.append((a, creator))
        return result

    async def fake_get_assignment(
        _db: Any, workspace_id: uuid.UUID, campaign_id: uuid.UUID, assignment_id: uuid.UUID
    ) -> tuple[CampaignCreator, Creator] | None:
        a = demo_store.assignments.get(assignment_id)
        if not a or a.campaign_id != campaign_id:
            return None
        camp = demo_store.campaigns.get(campaign_id)
        creator = demo_store.creators.get(a.creator_id)
        if not camp or camp.workspace_id != workspace_id or camp.deleted_at is not None:
            return None
        if not creator or creator.workspace_id != workspace_id:
            return None
        return a, creator

    async def fake_create_assignment(_db: Any, assignment: CampaignCreator) -> CampaignCreator:
        assignment.id = assignment.id or uuid.uuid4()
        assignment.created_at = datetime.now(UTC)
        demo_store.assignments[assignment.id] = assignment
        return assignment

    async def fake_save_assignment(_db: Any, assignment: CampaignCreator) -> CampaignCreator:
        demo_store.assignments[assignment.id] = assignment
        return assignment

    async def fake_delete_assignment(_db: Any, assignment: CampaignCreator) -> None:
        demo_store.assignments.pop(assignment.id, None)

    async def fake_get_workspace_asset(
        _db: Any, workspace_id: uuid.UUID, asset_id: uuid.UUID
    ) -> MediaAsset | None:
        asset = demo_store.assets.get(asset_id)
        if (
            not asset
            or asset.workspace_id != workspace_id
            or asset.upload_status == AssetUploadStatus.DELETED
        ):
            return None
        return asset

    monkeypatch.setattr(campaign_repo, "list_campaigns", fake_list_campaigns)
    monkeypatch.setattr(campaign_repo, "get_campaign", fake_get_campaign)
    monkeypatch.setattr(campaign_repo, "create_campaign", fake_create_campaign)
    monkeypatch.setattr(campaign_repo, "save_campaign", fake_save_campaign)
    monkeypatch.setattr(campaign_repo, "soft_delete_campaign", fake_soft_delete_campaign)
    monkeypatch.setattr(campaign_repo, "get_metrics_agg_by_campaign", fake_get_metrics_agg)
    monkeypatch.setattr(campaign_repo, "get_assignment_counts_by_campaign", fake_get_assignment_counts)
    monkeypatch.setattr(campaign_repo, "list_campaign_assignments", fake_list_assignments)
    monkeypatch.setattr(campaign_repo, "get_campaign_assignment", fake_get_assignment)
    monkeypatch.setattr(campaign_repo, "create_campaign_assignment", fake_create_assignment)
    monkeypatch.setattr(campaign_repo, "save_campaign_assignment", fake_save_assignment)
    monkeypatch.setattr(campaign_repo, "delete_campaign_assignment", fake_delete_assignment)
    monkeypatch.setattr(campaign_repo, "get_workspace_asset", fake_get_workspace_asset)

    # Patch creator_repo
    async def fake_list_creators(
        _db: Any,
        workspace_id: uuid.UUID,
        *,
        platform: CreatorPlatform | None = None,
        status: CreatorStatus | None = None,
        niche: str | None = None,
        data_origin: DataOrigin | None = None,
        min_engagement: Decimal | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Creator], int]:
        rows = [
            c for c in demo_store.creators.values() if c.workspace_id == workspace_id and c.deleted_at is None
        ]
        if platform is not None:
            rows = [c for c in rows if c.platform == platform]
        if status is not None:
            rows = [c for c in rows if c.status == status]
        if niche:
            rows = [c for c in rows if niche.lower() in c.niche.lower()]
        if data_origin is not None:
            rows = [c for c in rows if c.data_origin == data_origin]
        if min_engagement is not None:
            rows = [c for c in rows if c.engagement_rate >= min_engagement]
        if search:
            q = search.strip().lower()
            rows = [c for c in rows if q in c.name.lower() or q in c.handle.lower() or q in c.niche.lower()]
        total = len(rows)
        offset = (page - 1) * page_size
        return rows[offset : offset + page_size], total

    async def fake_get_creator(_db: Any, workspace_id: uuid.UUID, creator_id: uuid.UUID) -> Creator | None:
        c = demo_store.creators.get(creator_id)
        if not c or c.workspace_id != workspace_id or c.deleted_at is not None:
            return None
        return c

    async def fake_get_creator_by_handle(_db: Any, workspace_id: uuid.UUID, handle: str) -> Creator | None:
        return next(
            (
                c
                for c in demo_store.creators.values()
                if c.workspace_id == workspace_id and c.handle == handle and c.deleted_at is None
            ),
            None,
        )

    async def fake_create_creator(_db: Any, creator: Creator) -> Creator:
        now = datetime.now(UTC)
        creator.id = creator.id or uuid.uuid4()
        creator.created_at = now
        creator.updated_at = now
        demo_store.creators[creator.id] = creator
        return creator

    async def fake_save_creator(_db: Any, creator: Creator) -> Creator:
        creator.updated_at = datetime.now(UTC)
        demo_store.creators[creator.id] = creator
        return creator

    async def fake_soft_delete_creator(_db: Any, creator: Creator) -> None:
        creator.deleted_at = datetime.now(UTC)

    async def fake_active_assignment_counts(
        _db: Any, workspace_id: uuid.UUID, creator_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, int]:
        counts: dict[uuid.UUID, int] = {}
        active_statuses = {
            DeliverableStatus.ASSIGNED,
            DeliverableStatus.BRIEFED,
            DeliverableStatus.IN_REVIEW,
        }
        for a in demo_store.assignments.values():
            camp = demo_store.campaigns.get(a.campaign_id)
            if (
                camp
                and camp.workspace_id == workspace_id
                and camp.deleted_at is None
                and a.creator_id in creator_ids
                and a.status in active_statuses
            ):
                counts[a.creator_id] = counts.get(a.creator_id, 0) + 1
        return counts

    async def fake_list_creator_assignments(
        _db: Any, workspace_id: uuid.UUID, creator_id: uuid.UUID
    ) -> list[tuple[CampaignCreator, Campaign]]:
        result = []
        for a in demo_store.assignments.values():
            if a.creator_id == creator_id:
                camp = demo_store.campaigns.get(a.campaign_id)
                if camp and camp.workspace_id == workspace_id and camp.deleted_at is None:
                    result.append((a, camp))
        return result

    monkeypatch.setattr(creator_repo, "list_creators", fake_list_creators)
    monkeypatch.setattr(creator_repo, "get_creator", fake_get_creator)
    monkeypatch.setattr(creator_repo, "get_creator_by_handle", fake_get_creator_by_handle)
    monkeypatch.setattr(creator_repo, "create_creator", fake_create_creator)
    monkeypatch.setattr(creator_repo, "save_creator", fake_save_creator)
    monkeypatch.setattr(creator_repo, "soft_delete_creator", fake_soft_delete_creator)
    monkeypatch.setattr(creator_repo, "get_active_assignment_counts", fake_active_assignment_counts)
    monkeypatch.setattr(creator_repo, "list_creator_assignments", fake_list_creator_assignments)

    # Patch asset_repo
    async def fake_list_assets(
        _db: Any,
        workspace_id: uuid.UUID,
        *,
        asset_kind: AssetKind | None = None,
        upload_status: AssetUploadStatus | None = None,
        campaign_id: uuid.UUID | None = None,
        data_origin: DataOrigin | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[MediaAsset], int]:
        rows = [
            a
            for a in demo_store.assets.values()
            if a.workspace_id == workspace_id and a.upload_status != AssetUploadStatus.DELETED
        ]
        if asset_kind is not None:
            rows = [a for a in rows if a.asset_kind == asset_kind]
        if upload_status is not None:
            rows = [a for a in rows if a.upload_status == upload_status]
        if campaign_id is not None:
            rows = [a for a in rows if a.campaign_id == campaign_id]
        if data_origin is not None:
            rows = [a for a in rows if a.data_origin == data_origin]
        total = len(rows)
        offset = (page - 1) * page_size
        return rows[offset : offset + page_size], total

    async def fake_get_asset(_db: Any, workspace_id: uuid.UUID, asset_id: uuid.UUID) -> MediaAsset | None:
        asset = demo_store.assets.get(asset_id)
        if (
            not asset
            or asset.workspace_id != workspace_id
            or asset.upload_status == AssetUploadStatus.DELETED
        ):
            return None
        return asset

    async def fake_create_asset(_db: Any, asset: MediaAsset) -> MediaAsset:
        now = datetime.now(UTC)
        asset.id = asset.id or uuid.uuid4()
        asset.created_at = now
        asset.updated_at = now
        demo_store.assets[asset.id] = asset
        return asset

    async def fake_save_asset(_db: Any, asset: MediaAsset) -> MediaAsset:
        asset.updated_at = datetime.now(UTC)
        demo_store.assets[asset.id] = asset
        return asset

    monkeypatch.setattr(asset_repo, "list_assets", fake_list_assets)
    monkeypatch.setattr(asset_repo, "get_asset", fake_get_asset)
    monkeypatch.setattr(asset_repo, "create_asset", fake_create_asset)
    monkeypatch.setattr(asset_repo, "save_asset", fake_save_asset)

    # Patch analytics_repo
    async def fake_get_dashboard_aggregates(
        _db: Any,
        workspace_id: uuid.UUID,
        *,
        data_origin: DataOrigin | None = None,
        days: int = 30,
    ) -> dict[str, Any]:
        all_camps = [
            c
            for c in demo_store.campaigns.values()
            if c.workspace_id == workspace_id and c.deleted_at is None
        ]
        camps = [c for c in all_camps if data_origin is None or c.data_origin == data_origin]
        camp_ids = {c.id for c in camps}
        metrics = [m for m in demo_store.metrics if m["campaign_id"] in camp_ids]
        cutoff = datetime.now(UTC).date() - timedelta(days=days - 1)
        daily_map: dict[date, dict[str, Any]] = {}
        for m in metrics:
            m_date = m["metric_date"]
            if m_date >= cutoff:
                bucket = daily_map.setdefault(
                    m_date,
                    {
                        "metric_date": m_date,
                        "impressions": 0,
                        "clicks": 0,
                        "conversions": 0,
                        "spend": Decimal("0.00"),
                        "revenue": Decimal("0.00"),
                    },
                )
                bucket["impressions"] += m["impressions"]
                bucket["clicks"] += m["clicks"]
                bucket["conversions"] += m["conversions"]
                bucket["spend"] += m["spend"]
                bucket["revenue"] += m["revenue"]

        all_creators = [
            cr
            for cr in demo_store.creators.values()
            if cr.workspace_id == workspace_id and cr.deleted_at is None
        ]
        creators = [cr for cr in all_creators if data_origin is None or cr.data_origin == data_origin]
        avg_eng = (
            round(sum(float(cr.engagement_rate) for cr in creators) / len(creators), 2) if creators else 0.0
        )

        uploaded_assets = [
            a
            for a in demo_store.assets.values()
            if a.workspace_id == workspace_id
            and a.upload_status == AssetUploadStatus.UPLOADED
            and (data_origin is None or a.data_origin == data_origin)
        ]
        pending_contents = [
            co
            for co in demo_store.contents.values()
            if co.workspace_id == workspace_id
            and co.status == ContentStatus.IN_REVIEW
            and (data_origin is None or co.data_origin == data_origin)
        ]
        indexed_docs = [
            d
            for d in demo_store.knowledge_docs.values()
            if d.workspace_id == workspace_id
            and d.status == KnowledgeDocStatus.INDEXED
            and (data_origin is None or d.data_origin == data_origin)
        ]

        tracked_spend = sum((m["spend"] for m in metrics), Decimal("0.00"))
        camp_spent = sum((c.spent for c in camps), Decimal("0.00"))
        return {
            "total_campaigns": len(camps),
            "active_campaigns": sum(1 for c in camps if c.status == CampaignStatus.ACTIVE),
            "completed_campaigns": sum(1 for c in camps if c.status == CampaignStatus.COMPLETED),
            "total_creators": len(creators),
            "total_uploaded_media_assets": len(uploaded_assets),
            "pending_content_approvals": len(pending_contents),
            "indexed_knowledge_documents": len(indexed_docs),
            "total_campaign_budget": sum((c.budget for c in camps), Decimal("0.00")),
            "total_campaign_spend": tracked_spend if tracked_spend > 0 else camp_spent,
            "total_campaign_revenue": sum((m["revenue"] for m in metrics), Decimal("0.00")),
            "total_campaign_impressions": sum(m["impressions"] for m in metrics),
            "total_campaign_clicks": sum(m["clicks"] for m in metrics),
            "total_campaign_conversions": sum(m["conversions"] for m in metrics),
            "average_engagement_rate": avg_eng,
            "daily_performance": [daily_map[d] for d in sorted(daily_map)],
            "data_origin_breakdown": {
                "demo_seed_campaigns": sum(1 for c in all_camps if c.data_origin == DataOrigin.DEMO_SEED),
                "user_created_campaigns": sum(
                    1 for c in all_camps if c.data_origin == DataOrigin.USER_CREATED
                ),
                "demo_seed_creators": sum(1 for cr in all_creators if cr.data_origin == DataOrigin.DEMO_SEED),
                "user_created_creators": sum(
                    1 for cr in all_creators if cr.data_origin == DataOrigin.USER_CREATED
                ),
            },
        }

    async def fake_get_campaign_analytics(
        _db: Any,
        workspace_id: uuid.UUID,
        *,
        date_from: date | None = None,
        date_to: date | None = None,
        status: CampaignStatus | None = None,
        channel: MarketingChannel | None = None,
        data_origin: DataOrigin | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        camps = [
            c
            for c in demo_store.campaigns.values()
            if c.workspace_id == workspace_id and c.deleted_at is None
        ]
        if status is not None:
            camps = [c for c in camps if c.status == status]
        if channel is not None:
            camps = [c for c in camps if c.channel == channel]
        if data_origin is not None:
            camps = [c for c in camps if c.data_origin == data_origin]

        def _metrics_for(cid: uuid.UUID) -> list[dict[str, Any]]:
            rows = [m for m in demo_store.metrics if m["campaign_id"] == cid]
            if date_from is not None:
                rows = [m for m in rows if m["metric_date"] >= date_from]
            if date_to is not None:
                rows = [m for m in rows if m["metric_date"] <= date_to]
            return rows

        tot_imp = tot_clk = tot_conv = 0
        tot_tracked_spend = tot_rev = Decimal("0.00")
        channel_map: dict[MarketingChannel, dict[str, Any]] = {}
        per_camp_rows = []
        for c in sorted(camps, key=lambda item: item.created_at, reverse=True):
            c_metrics = _metrics_for(c.id)
            c_imp = sum(m["impressions"] for m in c_metrics)
            c_clk = sum(m["clicks"] for m in c_metrics)
            c_conv = sum(m["conversions"] for m in c_metrics)
            c_spend = sum((m["spend"] for m in c_metrics), Decimal("0.00"))
            c_rev = sum((m["revenue"] for m in c_metrics), Decimal("0.00"))

            tot_imp += c_imp
            tot_clk += c_clk
            tot_conv += c_conv
            tot_tracked_spend += c_spend
            tot_rev += c_rev

            ch_bucket = channel_map.setdefault(
                c.channel,
                {
                    "channel": c.channel,
                    "campaigns_count": 0,
                    "spend": Decimal("0.00"),
                    "impressions": 0,
                    "clicks": 0,
                    "conversions": 0,
                    "revenue": Decimal("0.00"),
                },
            )
            ch_bucket["campaigns_count"] += 1
            ch_bucket["spend"] += c_spend
            ch_bucket["impressions"] += c_imp
            ch_bucket["clicks"] += c_clk
            ch_bucket["conversions"] += c_conv
            ch_bucket["revenue"] += c_rev

            per_camp_rows.append(
                {
                    "campaign": c,
                    "impressions": c_imp,
                    "clicks": c_clk,
                    "conversions": c_conv,
                    "tracked_spend": c_spend,
                    "revenue": c_rev,
                }
            )

        tot_camp_spent = sum((c.spent for c in camps), Decimal("0.00"))
        effective_spend = (
            tot_tracked_spend if (date_from or date_to or tot_tracked_spend > 0) else tot_camp_spent
        )
        offset = (page - 1) * page_size
        return {
            "total_campaigns": len(camps),
            "total_budget": sum((c.budget for c in camps), Decimal("0.00")),
            "total_spend": effective_spend,
            "total_impressions": tot_imp,
            "total_clicks": tot_clk,
            "total_conversions": tot_conv,
            "total_revenue": tot_rev,
            "channel_breakdown": [channel_map[k] for k in sorted(channel_map, key=lambda x: x.value)],
            "campaign_rows": per_camp_rows[offset : offset + page_size],
        }

    async def fake_get_content_analytics(
        _db: Any,
        workspace_id: uuid.UUID,
        *,
        campaign_id: uuid.UUID | None = None,
        content_type: ContentType | None = None,
        data_origin: DataOrigin | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict[str, Any]:
        rows = [co for co in demo_store.contents.values() if co.workspace_id == workspace_id]
        if campaign_id is not None:
            rows = [co for co in rows if co.campaign_id == campaign_id]
        if content_type is not None:
            rows = [co for co in rows if co.content_type == content_type]
        if data_origin is not None:
            rows = [co for co in rows if co.data_origin == data_origin]
        if date_from is not None:
            rows = [co for co in rows if co.created_at.date() >= date_from]
        if date_to is not None:
            rows = [co for co in rows if co.created_at.date() <= date_to]

        status_counts: dict[str, int] = {}
        type_counts: dict[ContentType, int] = {}
        platform_counts: dict[str, int] = {}
        rag_count = 0
        for co in rows:
            status_counts[co.status.value] = status_counts.get(co.status.value, 0) + 1
            type_counts[co.content_type] = type_counts.get(co.content_type, 0) + 1
            platform_counts[co.platform] = platform_counts.get(co.platform, 0) + 1
            if co.used_rag_doc_ids:
                rag_count += 1

        return {
            "status_counts": status_counts,
            "by_content_type": [
                {"content_type": ct, "count": cnt}
                for ct, cnt in sorted(type_counts.items(), key=lambda x: -x[1])
            ],
            "by_platform": [
                {"platform": plat, "count": cnt}
                for plat, cnt in sorted(platform_counts.items(), key=lambda x: -x[1])
            ],
            "rag_grounded_count": rag_count,
        }

    async def fake_get_creator_analytics(
        _db: Any,
        workspace_id: uuid.UUID,
        *,
        platform: CreatorPlatform | None = None,
        status: CreatorStatus | None = None,
        data_origin: DataOrigin | None = None,
    ) -> dict[str, Any]:
        creators = [
            cr
            for cr in demo_store.creators.values()
            if cr.workspace_id == workspace_id and cr.deleted_at is None
        ]
        if platform is not None:
            creators = [cr for cr in creators if cr.platform == platform]
        if status is not None:
            creators = [cr for cr in creators if cr.status == status]
        if data_origin is not None:
            creators = [cr for cr in creators if cr.data_origin == data_origin]

        plat_groups: dict[CreatorPlatform, list[Creator]] = {}
        niche_groups: dict[str, list[Creator]] = {}
        for cr in creators:
            plat_groups.setdefault(cr.platform, []).append(cr)
            niche_groups.setdefault(cr.niche, []).append(cr)

        plat_dist = [
            {
                "platform": plat,
                "creators_count": len(items),
                "active_count": sum(1 for c in items if c.status == CreatorStatus.ACTIVE),
                "total_followers": sum(c.followers_count for c in items),
                "average_engagement_rate": round(
                    sum(float(c.engagement_rate) for c in items) / len(items), 2
                ),
            }
            for plat, items in sorted(plat_groups.items(), key=lambda x: -len(x[1]))
        ]
        niche_dist = [
            {
                "niche": niche,
                "creators_count": len(items),
                "total_followers": sum(c.followers_count for c in items),
                "average_engagement_rate": round(
                    sum(float(c.engagement_rate) for c in items) / len(items), 2
                ),
            }
            for niche, items in sorted(niche_groups.items(), key=lambda x: (-len(x[1]), x[0]))
        ]

        summaries = []
        for cr in sorted(creators, key=lambda c: (float(c.engagement_rate), c.followers_count), reverse=True)[
            :20
        ]:
            assigns = [
                a
                for a in demo_store.assignments.values()
                if a.creator_id == cr.id
                and a.campaign_id in demo_store.campaigns
                and demo_store.campaigns[a.campaign_id].workspace_id == workspace_id
                and demo_store.campaigns[a.campaign_id].deleted_at is None
            ]
            summaries.append(
                {
                    "creator": cr,
                    "total_assignments": len(assigns),
                    "published_deliverables": sum(
                        1 for a in assigns if a.status == DeliverableStatus.PUBLISHED
                    ),
                    "total_fees": sum((a.fee for a in assigns), Decimal("0.00")),
                }
            )

        return {
            "total_creators": len(creators),
            "active_creators": sum(1 for cr in creators if cr.status == CreatorStatus.ACTIVE),
            "total_followers": sum(cr.followers_count for cr in creators),
            "average_engagement_rate": (
                round(sum(float(cr.engagement_rate) for cr in creators) / len(creators), 2)
                if creators
                else 0.0
            ),
            "average_cpm": (
                (sum((cr.avg_cpm for cr in creators), Decimal("0.00")) / Decimal(len(creators))).quantize(
                    Decimal("0.01")
                )
                if creators
                else Decimal("0.00")
            ),
            "platform_distribution": plat_dist,
            "niche_distribution": niche_dist,
            "creator_summaries": summaries,
        }

    async def fake_get_campaign_metric_counts(
        _db: Any,
        workspace_id: uuid.UUID,
        campaign_ids: list[uuid.UUID],
        *,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict[uuid.UUID, int]:
        counts: dict[uuid.UUID, int] = {}
        for cid in campaign_ids:
            camp = demo_store.campaigns.get(cid)
            if not camp or camp.workspace_id != workspace_id or camp.deleted_at is not None:
                continue
            rows = [m for m in demo_store.metrics if m["campaign_id"] == cid]
            if date_from is not None:
                rows = [r for r in rows if r["metric_date"] >= date_from]
            if date_to is not None:
                rows = [r for r in rows if r["metric_date"] <= date_to]
            if rows:
                counts[cid] = len(rows)
        return counts

    monkeypatch.setattr(analytics_repo, "get_dashboard_aggregates", fake_get_dashboard_aggregates)
    monkeypatch.setattr(analytics_repo, "get_campaign_analytics", fake_get_campaign_analytics)
    monkeypatch.setattr(analytics_repo, "get_content_analytics", fake_get_content_analytics)
    monkeypatch.setattr(analytics_repo, "get_creator_analytics", fake_get_creator_analytics)
    monkeypatch.setattr(analytics_repo, "get_campaign_metric_counts", fake_get_campaign_metric_counts)

    # Patch knowledge_document_repo
    async def fake_list_knowledge_docs(
        _db: Any,
        workspace_id: uuid.UUID,
        *,
        status: KnowledgeDocStatus | None = None,
        filename: str | None = None,
        category: KnowledgeCategory | None = None,
        data_origin: DataOrigin | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[KnowledgeDocument], int]:
        rows = [
            d
            for d in demo_store.knowledge_docs.values()
            if d.workspace_id == workspace_id and d.deleted_at is None
        ]
        if status is not None:
            rows = [d for d in rows if d.status == status]
        if category is not None:
            rows = [d for d in rows if d.category == category]
        if data_origin is not None:
            rows = [d for d in rows if d.data_origin == data_origin]
        if filename and filename.strip():
            q = filename.strip().lower()
            rows = [d for d in rows if q in d.original_filename.lower() or q in d.title.lower()]
        rows = sorted(rows, key=lambda d: d.created_at, reverse=True)
        total = len(rows)
        offset = (page - 1) * page_size
        return rows[offset : offset + page_size], total

    async def fake_get_knowledge_doc(
        _db: Any, workspace_id: uuid.UUID, document_id: uuid.UUID
    ) -> KnowledgeDocument | None:
        doc = demo_store.knowledge_docs.get(document_id)
        if not doc or doc.workspace_id != workspace_id or doc.deleted_at is not None:
            return None
        return doc

    async def fake_create_doc_with_asset(
        _db: Any, asset: MediaAsset, document: KnowledgeDocument
    ) -> tuple[MediaAsset, KnowledgeDocument]:
        now = datetime.now(UTC)
        asset.id = asset.id or uuid.uuid4()
        asset.created_at = now
        asset.updated_at = now
        demo_store.assets[asset.id] = asset

        document.id = document.id or uuid.uuid4()
        document.asset_id = asset.id
        document.created_at = now
        document.updated_at = now
        demo_store.knowledge_docs[document.id] = document
        return asset, document

    async def fake_save_knowledge_doc(_db: Any, document: KnowledgeDocument) -> KnowledgeDocument:
        document.updated_at = datetime.now(UTC)
        demo_store.knowledge_docs[document.id] = document
        return document

    async def fake_upsert_extracted_text(
        _db: Any,
        workspace_id: uuid.UUID,
        document_id: uuid.UUID,
        extracted_text: str,
        char_count: int,
    ) -> None:
        now = datetime.now(UTC)
        demo_store.knowledge_texts[document_id] = KnowledgeDocumentText(
            document_id=document_id,
            workspace_id=workspace_id,
            extracted_text=extracted_text,
            char_count=char_count,
            created_at=now,
            updated_at=now,
        )

    async def fake_delete_extracted_text(_db: Any, workspace_id: uuid.UUID, document_id: uuid.UUID) -> None:
        existing = demo_store.knowledge_texts.get(document_id)
        if existing and existing.workspace_id == workspace_id:
            demo_store.knowledge_texts.pop(document_id, None)

    async def fake_soft_delete_knowledge_doc(_db: Any, document: KnowledgeDocument) -> None:
        document.deleted_at = datetime.now(UTC)

    async def fake_get_extracted_text(
        _db: Any, workspace_id: uuid.UUID, document_id: uuid.UUID
    ) -> KnowledgeDocumentText | None:
        rec = demo_store.knowledge_texts.get(document_id)
        if not rec or rec.workspace_id != workspace_id:
            return None
        return rec

    async def fake_try_acquire_indexing_lock(
        _db: Any, workspace_id: uuid.UUID, document_id: uuid.UUID
    ) -> bool:
        doc = demo_store.knowledge_docs.get(document_id)
        eligible = {
            KnowledgeDocStatus.READY_FOR_INDEXING,
            KnowledgeDocStatus.FAILED,
            KnowledgeDocStatus.INDEXED,
        }
        if (
            not doc
            or doc.workspace_id != workspace_id
            or doc.deleted_at is not None
            or doc.status not in eligible
        ):
            return False
        doc.status = KnowledgeDocStatus.INDEXING
        doc.extraction_error_code = None
        doc.error_message = None
        return True

    async def fake_list_active_document_ids(
        _db: Any, workspace_id: uuid.UUID, document_ids: list[uuid.UUID]
    ) -> set[uuid.UUID]:
        return {
            did
            for did in document_ids
            if did in demo_store.knowledge_docs
            and demo_store.knowledge_docs[did].workspace_id == workspace_id
            and demo_store.knowledge_docs[did].deleted_at is None
        }

    monkeypatch.setattr(knowledge_document_repo, "list_documents", fake_list_knowledge_docs)
    monkeypatch.setattr(knowledge_document_repo, "get_document", fake_get_knowledge_doc)
    monkeypatch.setattr(knowledge_document_repo, "create_document_with_asset", fake_create_doc_with_asset)
    monkeypatch.setattr(knowledge_document_repo, "save_document", fake_save_knowledge_doc)
    monkeypatch.setattr(knowledge_document_repo, "upsert_extracted_text", fake_upsert_extracted_text)
    monkeypatch.setattr(knowledge_document_repo, "delete_extracted_text", fake_delete_extracted_text)
    monkeypatch.setattr(knowledge_document_repo, "soft_delete_document", fake_soft_delete_knowledge_doc)
    monkeypatch.setattr(knowledge_document_repo, "get_extracted_text", fake_get_extracted_text)
    monkeypatch.setattr(knowledge_document_repo, "try_acquire_indexing_lock", fake_try_acquire_indexing_lock)
    monkeypatch.setattr(knowledge_document_repo, "list_active_document_ids", fake_list_active_document_ids)

    # Patch assistant_repo
    async def fake_get_assistant_session(
        _db: Any, workspace_id: uuid.UUID, user_id: uuid.UUID, session_id: uuid.UUID
    ) -> AssistantSession | None:
        sess = demo_store.assistant_sessions.get(session_id)
        if not sess or sess.workspace_id != workspace_id or sess.user_id != user_id:
            return None
        return sess

    async def fake_list_assistant_sessions(
        _db: Any,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        *,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[AssistantSession, int]], int]:
        rows = [
            s
            for s in demo_store.assistant_sessions.values()
            if s.workspace_id == workspace_id and s.user_id == user_id
        ]
        rows.sort(key=lambda s: (s.updated_at, s.created_at), reverse=True)
        total = len(rows)
        offset = (page - 1) * page_size
        sliced = rows[offset : offset + page_size]
        with_counts = [
            (
                s,
                sum(1 for m in demo_store.assistant_messages.values() if m.session_id == s.id),
            )
            for s in sliced
        ]
        return with_counts, total

    async def fake_list_recent_messages(
        _db: Any, session_id: uuid.UUID, limit: int
    ) -> list[AssistantMessage]:
        if limit <= 0:
            return []
        msgs = sorted(
            [m for m in demo_store.assistant_messages.values() if m.session_id == session_id],
            key=lambda m: m.created_at,
        )
        return msgs[-limit:]

    async def fake_list_messages(
        _db: Any, session_id: uuid.UUID, *, page: int = 1, page_size: int = 50
    ) -> tuple[list[AssistantMessage], int]:
        msgs = sorted(
            [m for m in demo_store.assistant_messages.values() if m.session_id == session_id],
            key=lambda m: m.created_at,
        )
        total = len(msgs)
        offset = (page - 1) * page_size
        return msgs[offset : offset + page_size], total

    async def fake_persist_chat_turn(
        _db: Any,
        *,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        session: AssistantSession | None,
        session_title: str,
        user_content: str,
        assistant_content: str,
        sources_payload: list[dict[str, Any]],
        tool_calls_payload: list[dict[str, Any]] | None = None,
        pending_actions: list[AssistantPendingAction] | None = None,
    ) -> tuple[AssistantSession, AssistantMessage, AssistantMessage]:
        now = datetime.now(UTC)
        if session is None:
            session = AssistantSession(
                id=uuid.uuid4(),
                workspace_id=workspace_id,
                user_id=user_id,
                title=session_title[:200],
                created_at=now,
                updated_at=now,
            )
            demo_store.assistant_sessions[session.id] = session
        else:
            session.updated_at = now

        u_msg = AssistantMessage(
            id=uuid.uuid4(),
            session_id=session.id,
            role=MessageRole.USER,
            content=user_content,
            tool_calls=[],
            sources=[],
            created_at=now,
        )
        a_msg = AssistantMessage(
            id=uuid.uuid4(),
            session_id=session.id,
            role=MessageRole.ASSISTANT,
            content=assistant_content,
            tool_calls=tool_calls_payload or [],
            sources=sources_payload,
            created_at=now + timedelta(microseconds=1),
        )
        demo_store.assistant_messages[u_msg.id] = u_msg
        demo_store.assistant_messages[a_msg.id] = a_msg
        for action in pending_actions or []:
            action.id = action.id or uuid.uuid4()
            action.workspace_id = workspace_id
            action.session_id = session.id
            action.message_id = a_msg.id
            action.requested_by_user_id = user_id
            demo_store.assistant_pending_actions[action.id] = action
        return session, u_msg, a_msg

    async def fake_delete_assistant_session(_db: Any, session: AssistantSession) -> None:
        demo_store.assistant_sessions.pop(session.id, None)
        to_del = [mid for mid, msg in demo_store.assistant_messages.items() if msg.session_id == session.id]
        for mid in to_del:
            demo_store.assistant_messages.pop(mid, None)
        act_del = [
            aid for aid, act in demo_store.assistant_pending_actions.items() if act.session_id == session.id
        ]
        for aid in act_del:
            demo_store.assistant_pending_actions.pop(aid, None)

    async def fake_list_pending_actions(
        _db: Any,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        *,
        session_id: uuid.UUID | None = None,
        status: PendingActionStatus | None = PendingActionStatus.PENDING,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[AssistantPendingAction], int]:
        rows = [
            a
            for a in demo_store.assistant_pending_actions.values()
            if a.workspace_id == workspace_id and a.requested_by_user_id == user_id
        ]
        if session_id is not None:
            rows = [a for a in rows if a.session_id == session_id]
        if status is not None:
            rows = [a for a in rows if a.status == status]
        rows.sort(key=lambda a: a.created_at, reverse=True)
        total = len(rows)
        offset = (page - 1) * page_size
        return rows[offset : offset + page_size], total

    async def fake_get_pending_action_for_update(
        db: Any, workspace_id: uuid.UUID, action_id: uuid.UUID
    ) -> AssistantPendingAction | None:
        lock = demo_store.action_locks.setdefault(action_id, asyncio.Lock())
        if hasattr(db, "acquire_lock"):
            await db.acquire_lock(lock)
        act = demo_store.assistant_pending_actions.get(action_id)
        if not act or act.workspace_id != workspace_id:
            return None
        return act

    async def fake_save_pending_action_resolution(
        db: Any,
        action: AssistantPendingAction,
        *,
        follow_up_message: AssistantMessage | None = None,
    ) -> tuple[AssistantPendingAction, AssistantMessage | None]:
        demo_store.assistant_pending_actions[action.id] = action
        if follow_up_message is not None:
            follow_up_message.id = follow_up_message.id or uuid.uuid4()
            follow_up_message.created_at = follow_up_message.created_at or datetime.now(UTC)
            demo_store.assistant_messages[follow_up_message.id] = follow_up_message
            sess = demo_store.assistant_sessions.get(action.session_id)
            if sess is not None:
                sess.updated_at = datetime.now(UTC)
        await db.commit()
        return action, follow_up_message

    monkeypatch.setattr(assistant_repo, "get_session", fake_get_assistant_session)
    monkeypatch.setattr(assistant_repo, "list_sessions", fake_list_assistant_sessions)
    monkeypatch.setattr(assistant_repo, "list_recent_messages", fake_list_recent_messages)
    monkeypatch.setattr(assistant_repo, "list_messages", fake_list_messages)
    monkeypatch.setattr(assistant_repo, "persist_chat_turn", fake_persist_chat_turn)
    monkeypatch.setattr(assistant_repo, "delete_session", fake_delete_assistant_session)
    monkeypatch.setattr(assistant_repo, "list_pending_actions", fake_list_pending_actions)
    monkeypatch.setattr(assistant_repo, "get_pending_action_for_update", fake_get_pending_action_for_update)
    monkeypatch.setattr(assistant_repo, "save_pending_action_resolution", fake_save_pending_action_resolution)

    # Patch content_repo
    async def fake_list_contents(
        _db: Any,
        workspace_id: uuid.UUID,
        *,
        status: ContentStatus | None = None,
        content_type: ContentType | None = None,
        campaign_id: uuid.UUID | None = None,
        platform: str | None = None,
        data_origin: DataOrigin | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[GeneratedContent], int]:
        rows = [c for c in demo_store.contents.values() if c.workspace_id == workspace_id]
        if status is not None:
            rows = [c for c in rows if c.status == status]
        if content_type is not None:
            rows = [c for c in rows if c.content_type == content_type]
        if campaign_id is not None:
            rows = [c for c in rows if c.campaign_id == campaign_id]
        if platform and platform.strip():
            rows = [c for c in rows if c.platform.lower() == platform.strip().lower()]
        if data_origin is not None:
            rows = [c for c in rows if c.data_origin == data_origin]
        if search and search.strip():
            q = search.strip().lower()
            rows = [c for c in rows if q in c.prompt_brief.lower() or q in c.generated_body.lower()]
        rows.sort(key=lambda c: (c.updated_at, c.created_at), reverse=True)
        total = len(rows)
        offset = (page - 1) * page_size
        return rows[offset : offset + page_size], total

    async def fake_get_content(
        _db: Any, workspace_id: uuid.UUID, content_id: uuid.UUID
    ) -> GeneratedContent | None:
        c = demo_store.contents.get(content_id)
        if not c or c.workspace_id != workspace_id:
            return None
        return c

    async def fake_list_revisions(
        _db: Any, workspace_id: uuid.UUID, content_id: uuid.UUID
    ) -> list[ContentRevision]:
        c = demo_store.contents.get(content_id)
        if not c or c.workspace_id != workspace_id:
            return []
        return sorted(
            demo_store.content_revisions.get(content_id, []),
            key=lambda r: r.created_at,
        )

    async def fake_create_content_with_revision(
        _db: Any, content: GeneratedContent, initial_revision: ContentRevision
    ) -> GeneratedContent:
        now = datetime.now(UTC)
        content.id = content.id or uuid.uuid4()
        content.created_at = now
        content.updated_at = now
        demo_store.contents[content.id] = content

        initial_revision.id = initial_revision.id or uuid.uuid4()
        initial_revision.content_id = content.id
        initial_revision.created_at = now
        demo_store.content_revisions.setdefault(content.id, []).append(initial_revision)
        return content

    async def fake_save_content_with_revision(
        _db: Any, content: GeneratedContent, revision: ContentRevision, *, commit: bool = True
    ) -> GeneratedContent:
        now = datetime.now(UTC)
        content.updated_at = now
        demo_store.contents[content.id] = content

        revision.id = revision.id or uuid.uuid4()
        revision.content_id = content.id
        revision.created_at = now + timedelta(
            microseconds=len(demo_store.content_revisions.get(content.id, [])) + 1
        )
        demo_store.content_revisions.setdefault(content.id, []).append(revision)
        return content

    async def fake_delete_content(_db: Any, content: GeneratedContent) -> None:
        demo_store.contents.pop(content.id, None)
        demo_store.content_revisions.pop(content.id, None)

    async def fake_get_rag_doc_metadata_map(
        _db: Any, workspace_id: uuid.UUID, doc_ids: list[str]
    ) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for raw in doc_ids:
            try:
                did = uuid.UUID(str(raw))
            except ValueError:
                continue
            doc = demo_store.knowledge_docs.get(did)
            if doc and doc.workspace_id == workspace_id:
                out[str(did)] = {
                    "document_id": str(did),
                    "title": doc.title,
                    "document_name": doc.original_filename or doc.title,
                    "category": doc.category.value,
                }
        return out

    monkeypatch.setattr(content_repo, "list_contents", fake_list_contents)
    monkeypatch.setattr(content_repo, "get_content", fake_get_content)
    monkeypatch.setattr(content_repo, "get_content_for_update", fake_get_content)
    monkeypatch.setattr(content_repo, "list_revisions", fake_list_revisions)
    monkeypatch.setattr(content_repo, "create_content_with_revision", fake_create_content_with_revision)
    monkeypatch.setattr(content_repo, "save_content_with_revision", fake_save_content_with_revision)
    monkeypatch.setattr(content_repo, "delete_content", fake_delete_content)
    monkeypatch.setattr(content_repo, "get_rag_doc_metadata_map", fake_get_rag_doc_metadata_map)

    # Patch content_task_repo
    async def fake_create_content_task(_db: Any, task: ContentTask, *, commit: bool = True) -> ContentTask:
        now = datetime.now(UTC)
        task.id = task.id or uuid.uuid4()
        task.created_at = now
        task.updated_at = now
        demo_store.content_tasks[task.id] = task
        return task

    async def fake_list_content_tasks(
        _db: Any,
        workspace_id: uuid.UUID,
        *,
        status: ContentTaskStatus | None = None,
        campaign_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[ContentTask], int]:
        rows = [t for t in demo_store.content_tasks.values() if t.workspace_id == workspace_id]
        if status is not None:
            rows = [t for t in rows if t.status == status]
        if campaign_id is not None:
            rows = [t for t in rows if t.campaign_id == campaign_id]
        rows.sort(key=lambda t: t.created_at, reverse=True)
        total = len(rows)
        offset = (page - 1) * page_size
        return rows[offset : offset + page_size], total

    async def fake_get_content_task(
        _db: Any, workspace_id: uuid.UUID, task_id: uuid.UUID
    ) -> ContentTask | None:
        task = demo_store.content_tasks.get(task_id)
        if not task or task.workspace_id != workspace_id:
            return None
        return task

    async def fake_save_content_task(_db: Any, task: ContentTask) -> ContentTask:
        task.updated_at = datetime.now(UTC)
        demo_store.content_tasks[task.id] = task
        return task

    monkeypatch.setattr(content_task_repo, "create_content_task", fake_create_content_task)
    monkeypatch.setattr(content_task_repo, "get_content_task", fake_get_content_task)
    monkeypatch.setattr(content_task_repo, "save_content_task", fake_save_content_task)
    monkeypatch.setattr(content_task_repo, "list_content_tasks", fake_list_content_tasks)

    def _token_for(role: UserRole) -> str:
        user = next(u for u in demo_store.users.values() if u.role == role)
        return create_access_token(subject=str(user.id), role=user.role.value, email=user.email, settings=cfg)

    transport = ASGITransport(app=app)
    client = AsyncClient(transport=transport, base_url="http://testserver")
    yield client, demo_store, _token_for
    app.dependency_overrides.clear()
