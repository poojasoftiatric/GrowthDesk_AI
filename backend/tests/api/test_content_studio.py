import uuid
from datetime import UTC, datetime

import boto3
import pytest
import requests
from moto import mock_aws

from app.core.config import Settings, get_settings
from app.core.exceptions import GrowthDeskError
from app.models.enums import AssetKind, AssetUploadStatus, DataOrigin, UserRole
from app.models.media import MediaAsset
from app.services import groq_service, pinecone_service
from tests.api.test_knowledge_rag_indexing import FakePineconeIndex


def _headers(token: str, workspace_id: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Workspace-Id": str(workspace_id)}


def _stage3d_settings(*, groq_key: str = "gsk_stage3d_test_key_123456") -> Settings:
    return Settings(
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-chars-long",
        AWS_ACCESS_KEY_ID="testing_access_key",
        AWS_SECRET_ACCESS_KEY="testing_secret_key",
        AWS_REGION="us-east-1",
        AWS_S3_BUCKET="growthdesk-stage3d-bucket",
        PINECONE_API_KEY="pcsk_stage3d_test_key_123456",
        PINECONE_INDEX_NAME="growthdesk-knowledge",
        GROQ_API_KEY=groq_key,
        GROQ_MODEL="llama-3.3-70b-versatile",
        ASSISTANT_MIN_RELEVANCE_SCORE=0.10,
    )


async def _seed_and_index_brand_doc(client, headers: dict[str, str]) -> str:
    content = (
        b"Brand Voice Guide: Write with directness, zero hype, and cite real ROAS attribution.\n\n"
        b"LinkedIn Messaging: Focus on Marketing Operations Directors eliminating spreadsheet chaos."
    )
    pre = await client.post(
        "/api/v1/knowledge/documents/presign-upload",
        headers=headers,
        json={
            "filename": "brand-voice-guide.txt",
            "content_type": "text/plain",
            "size_bytes": len(content),
            "category": "brand_guidelines",
        },
    )
    assert pre.status_code == 201
    p = pre.json()
    requests.put(p["upload_url"], data=content, headers=p["required_headers"], timeout=5)
    assert (
        await client.post(f"/api/v1/knowledge/documents/{p['document_id']}/confirm", headers=headers)
    ).status_code == 200
    assert (
        await client.post(f"/api/v1/knowledge/documents/{p['document_id']}/index", headers=headers)
    ).status_code == 200
    return str(p["document_id"])


@pytest.mark.asyncio
async def test_content_generation_approval_revisions_and_honest_publish_gate(
    monkeypatch: pytest.MonkeyPatch, stage2a_client
) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)
    admin_token = token_for(UserRole.ADMIN)

    from app.main import app

    app.dependency_overrides[get_settings] = lambda: _stage3d_settings()
    fake_index = FakePineconeIndex()
    monkeypatch.setattr(pinecone_service, "_get_client_and_index", lambda _s: (None, fake_index))

    captured_prompts: list[list[dict[str, str]]] = []

    async def fake_groq_completion(
        messages: list[dict[str, str]],
        _settings: Settings,
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        captured_prompts.append(messages)
        return "Eliminate spreadsheet chaos with unified ROAS attribution across your creator campaigns."

    monkeypatch.setattr(groq_service, "generate_chat_completion", fake_groq_completion)

    hist_campaign = next(c for c in store.campaigns.values() if c.workspace_id == demo_ws.id)
    now = datetime.now(UTC)
    demo_asset = MediaAsset(
        id=uuid.uuid4(),
        workspace_id=demo_ws.id,
        s3_bucket="growthdesk-stage3d-bucket",
        s3_key=f"workspaces/{demo_ws.id}/image/hero.png",
        original_filename="hero.png",
        content_type="image/png",
        size_bytes=1200,
        asset_kind=AssetKind.IMAGE,
        upload_status=AssetUploadStatus.UPLOADED,
        data_origin=DataOrigin.USER_CREATED,
        created_at=now,
        updated_at=now,
    )
    store.assets[demo_asset.id] = demo_asset

    with mock_aws():
        s3 = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id="testing_access_key",
            aws_secret_access_key="testing_secret_key",
        )
        s3.create_bucket(Bucket="growthdesk-stage3d-bucket")

        async with client:
            m_headers = _headers(marketer_token, demo_ws.id)
            a_headers = _headers(admin_token, demo_ws.id)

            doc_id = await _seed_and_index_brand_doc(client, m_headers)

            # 1. Generate RAG-grounded draft linked to campaign and asset
            gen_res = await client.post(
                "/api/v1/content/generate",
                headers=m_headers,
                json={
                    "content_type": "ad_copy",
                    "platform": "linkedin",
                    "tone": "executive",
                    "prompt_brief": "Write a LinkedIn sponsored post for our Q4 Marketing Ops launch.",
                    "campaign_id": str(hist_campaign.id),
                    "asset_id": str(demo_asset.id),
                    "use_brand_knowledge": True,
                },
            )
            assert gen_res.status_code == 201
            created = gen_res.json()
            content_id = created["id"]
            assert created["status"] == "draft"
            assert created["used_rag_doc_ids"] == [doc_id]
            assert created["rag_sources"][0]["document_name"] == "brand-voice-guide.txt"
            assert hist_campaign.name in captured_prompts[0][1]["content"]

            # 2. Submit for review (draft -> in_review); duplicate submit blocked with 409
            sub_res = await client.post(f"/api/v1/content/{content_id}/submit-review", headers=m_headers)
            assert sub_res.status_code == 200
            assert sub_res.json()["status"] == "in_review"

            dup_sub = await client.post(f"/api/v1/content/{content_id}/submit-review", headers=m_headers)
            assert dup_sub.status_code == 409

            # 3. Marketer cannot approve or request changes (Admin only -> 403)
            m_approve = await client.post(f"/api/v1/content/{content_id}/approve", headers=m_headers)
            assert m_approve.status_code == 403

            m_req_changes = await client.post(
                f"/api/v1/content/{content_id}/request-changes",
                headers=m_headers,
                json={"review_notes": "Please tighten CTA"},
            )
            assert m_req_changes.status_code == 403

            # 4. Admin requests changes (in_review -> draft)
            req_res = await client.post(
                f"/api/v1/content/{content_id}/request-changes",
                headers=a_headers,
                json={"review_notes": "Add a clear CTA to book a workflow demo."},
            )
            assert req_res.status_code == 200
            assert req_res.json()["status"] == "draft"

            # 5. Marketer edits draft and resubmits; Admin approves
            edit_res = await client.patch(
                f"/api/v1/content/{content_id}",
                headers=m_headers,
                json={
                    "generated_body": "Eliminate spreadsheet chaos with GrowthDesk AI. Book a 15-minute workflow demo today.",
                    "edit_note": "Added direct CTA.",
                },
            )
            assert edit_res.status_code == 200
            assert edit_res.json()["status"] == "draft"

            assert (
                await client.post(f"/api/v1/content/{content_id}/submit-review", headers=m_headers)
            ).status_code == 200

            app_res = await client.post(
                f"/api/v1/content/{content_id}/approve",
                headers=a_headers,
                json={"review_notes": "Ready for Q4 LinkedIn campaign."},
            )
            assert app_res.status_code == 200
            app_body = app_res.json()
            assert app_body["status"] == "approved"
            assert app_body["approved_at"] is not None

            # 6. Cannot delete approved content (409)
            del_blocked = await client.delete(f"/api/v1/content/{content_id}", headers=a_headers)
            assert del_blocked.status_code == 409

            # 7. Honest publishing gate: returns 501 and preserves 'approved' status!
            pub_res = await client.post(
                f"/api/v1/content/{content_id}/publish",
                headers=a_headers,
                json={"publish_target": "instagram"},
            )
            assert pub_res.status_code == 501
            assert pub_res.json()["error_code"] == "unsupported_integration"

            check_still_approved = await client.get(f"/api/v1/content/{content_id}", headers=m_headers)
            assert check_still_approved.status_code == 200
            detail = check_still_approved.json()
            assert detail["status"] == "approved"
            assert detail["published_at"] is None
            assert detail["external_publish_id"] is None

            # 8. Editing an approved item resets it to draft and clears approved_at
            edit_approved = await client.patch(
                f"/api/v1/content/{content_id}",
                headers=m_headers,
                json={"tone": "conversational"},
            )
            assert edit_approved.status_code == 200
            assert edit_approved.json()["status"] == "draft"
            assert edit_approved.json()["approved_at"] is None

            # 9. Verify full chronological revision audit trail
            revs_res = await client.get(f"/api/v1/content/{content_id}/revisions", headers=m_headers)
            assert revs_res.status_code == 200
            revs = revs_res.json()
            assert len(revs) == 7
            assert [(r["previous_status"], r["new_status"]) for r in revs] == [
                ("draft", "draft"),
                ("draft", "in_review"),
                ("in_review", "draft"),
                ("draft", "draft"),
                ("draft", "in_review"),
                ("in_review", "approved"),
                ("approved", "draft"),
            ]

            # 10. Archive and delete archived content
            arch_res = await client.post(f"/api/v1/content/{content_id}/archive", headers=a_headers)
            assert arch_res.status_code == 200
            assert arch_res.json()["status"] == "archived"

            del_ok = await client.delete(f"/api/v1/content/{content_id}", headers=a_headers)
            assert del_ok.status_code == 204


@pytest.mark.asyncio
async def test_content_generation_failures_isolation_and_no_partial_records(
    monkeypatch: pytest.MonkeyPatch, stage2a_client
) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    exec_ws = next(w for w in store.workspaces.values() if w.slug == "exec-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)
    admin_token = token_for(UserRole.ADMIN)

    from app.main import app

    app.dependency_overrides[get_settings] = lambda: _stage3d_settings()
    exec_asset = next(a for a in store.assets.values() if a.workspace_id == exec_ws.id)

    async def fail_groq(*_args, **_kwargs) -> str:
        raise GrowthDeskError("Groq timeout", status_code=504, error_code="groq_timeout")

    monkeypatch.setattr(groq_service, "generate_chat_completion", fail_groq)

    async with client:
        m_headers = _headers(marketer_token, demo_ws.id)

        # 1. Cross-workspace asset_id rejected with 404
        cross_asset = await client.post(
            "/api/v1/content/generate",
            headers=m_headers,
            json={
                "content_type": "social_post",
                "platform": "instagram",
                "tone": "bold",
                "prompt_brief": "Launch announcement post",
                "asset_id": str(exec_asset.id),
                "use_brand_knowledge": False,
            },
        )
        assert cross_asset.status_code == 404

        # 2. Failed Groq generation leaves zero partial DB records
        before_contents = len(store.contents)
        before_revs = sum(len(v) for v in store.content_revisions.values())

        gen_fail = await client.post(
            "/api/v1/content/generate",
            headers=m_headers,
            json={
                "content_type": "social_post",
                "platform": "instagram",
                "tone": "bold",
                "prompt_brief": "Launch announcement post without RAG",
                "use_brand_knowledge": False,
            },
        )
        assert gen_fail.status_code == 504
        assert len(store.contents) == before_contents
        assert sum(len(v) for v in store.content_revisions.values()) == before_revs

        # 3. Missing Groq API key -> 503
        app.dependency_overrides[get_settings] = lambda: _stage3d_settings(groq_key="")
        no_key = await client.post(
            "/api/v1/content/generate",
            headers=m_headers,
            json={
                "content_type": "social_post",
                "platform": "instagram",
                "tone": "bold",
                "prompt_brief": "Launch announcement post without key",
                "use_brand_knowledge": False,
            },
        )
        assert no_key.status_code == 503

        # 4. Cross-workspace GET /content blocked for marketer on exec_ws (403) and unauthenticated (401)
        assert (
            await client.get("/api/v1/content", headers=_headers(marketer_token, exec_ws.id))
        ).status_code == 403
        assert (
            await client.get("/api/v1/content", headers={"X-Workspace-Id": str(demo_ws.id)})
        ).status_code == 401
        assert (
            await client.get("/api/v1/content", headers=_headers(admin_token, demo_ws.id))
        ).status_code == 200
