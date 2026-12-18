import json
import uuid

import boto3
import pytest
import requests
from moto import mock_aws

from app.core.config import Settings, get_settings
from app.models.enums import UserRole


def _headers(token: str, workspace_id: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Workspace-Id": str(workspace_id)}


@pytest.mark.asyncio
async def test_s3_unconfigured_returns_503_and_lists_db_metadata(stage2a_client) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)

    async with client:
        res = await client.post(
            "/api/v1/assets/presign-upload",
            headers=_headers(marketer_token, demo_ws.id),
            json={
                "filename": "brand-guide.pdf",
                "content_type": "application/pdf",
                "size_bytes": 2048,
                "asset_kind": "document",
            },
        )
        assert res.status_code == 503
        body = res.json()
        assert body["error_code"] == "integration_unavailable"
        assert "AWS_S3_BUCKET" in body["setup_hint"]

        list_res = await client.get("/api/v1/assets", headers=_headers(marketer_token, demo_ws.id))
        assert list_res.status_code == 200


@pytest.mark.asyncio
async def test_s3_presign_upload_head_confirm_download_and_delete_with_moto(
    stage2a_client,
) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)
    admin_token = token_for(UserRole.ADMIN)

    s3_settings = Settings(
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-chars-long",
        AWS_ACCESS_KEY_ID="testing_access_key",
        AWS_SECRET_ACCESS_KEY="testing_secret_key",
        AWS_REGION="us-east-1",
        AWS_S3_BUCKET="growthdesk-test-bucket",
    )
    from app.main import app

    app.dependency_overrides[get_settings] = lambda: s3_settings
    pdf_bytes = b"%PDF-1.4\n%GrowthDesk Test Brand Guidelines\n%%EOF"

    with mock_aws():
        s3 = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id="testing_access_key",
            aws_secret_access_key="testing_secret_key",
        )
        s3.create_bucket(Bucket="growthdesk-test-bucket")

        async with client:
            # 1. Presign upload
            presign_res = await client.post(
                "/api/v1/assets/presign-upload",
                headers=_headers(marketer_token, demo_ws.id),
                json={
                    "filename": "brand-guidelines.pdf",
                    "content_type": "application/pdf",
                    "size_bytes": len(pdf_bytes),
                    "asset_kind": "document",
                },
            )
            assert presign_res.status_code == 201
            presign_data = presign_res.json()
            asset_id = presign_data["asset_id"]
            assert presign_data["s3_key"].startswith(f"workspaces/{demo_ws.id}/document/")
            assert "testing_secret_key" not in json.dumps(presign_data)

            # 2. Cannot download before HeadObject confirmation (409)
            premature_dl = await client.get(
                f"/api/v1/assets/{asset_id}/download-url",
                headers=_headers(marketer_token, demo_ws.id),
            )
            assert premature_dl.status_code == 409

            # 3. Direct PUT to presigned S3 URL
            put_resp = requests.put(
                presign_data["upload_url"],
                data=pdf_bytes,
                headers=presign_data["required_headers"],
                timeout=5,
            )
            assert put_resp.status_code in {200, 204}

            # 4. Confirm upload via S3 HeadObject
            confirm_res = await client.post(
                f"/api/v1/assets/{asset_id}/confirm",
                headers=_headers(marketer_token, demo_ws.id),
            )
            assert confirm_res.status_code == 200
            confirmed = confirm_res.json()
            assert confirmed["upload_status"] == "uploaded"
            assert confirmed["size_bytes"] == len(pdf_bytes)

            # 5. Get presigned download URL and verify object bytes
            dl_res = await client.get(
                f"/api/v1/assets/{asset_id}/download-url",
                headers=_headers(marketer_token, demo_ws.id),
            )
            assert dl_res.status_code == 200
            dl_data = dl_res.json()
            assert "testing_secret_key" not in json.dumps(dl_data)

            get_resp = requests.get(dl_data["download_url"], timeout=5)
            assert get_resp.status_code == 200
            assert get_resp.content == pdf_bytes

            # 6. Delete asset (Admin deletes S3 object + marks deleted)
            del_res = await client.delete(
                f"/api/v1/assets/{asset_id}",
                headers=_headers(admin_token, demo_ws.id),
            )
            assert del_res.status_code == 204

            # Verify object removed from S3 and hidden from list
            list_res = await client.get("/api/v1/assets", headers=_headers(admin_token, demo_ws.id))
            assert list_res.status_code == 200
            assert all(item["id"] != asset_id for item in list_res.json()["items"])
            objects = s3.list_objects_v2(Bucket="growthdesk-test-bucket").get("Contents", [])
            assert objects == []


@pytest.mark.asyncio
async def test_s3_confirm_rejects_missing_or_mismatched_object(stage2a_client) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)

    s3_settings = Settings(
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-chars-long",
        AWS_ACCESS_KEY_ID="testing_access_key",
        AWS_SECRET_ACCESS_KEY="testing_secret_key",
        AWS_REGION="us-east-1",
        AWS_S3_BUCKET="growthdesk-test-bucket",
    )
    from app.main import app

    app.dependency_overrides[get_settings] = lambda: s3_settings

    with mock_aws():
        s3 = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id="testing_access_key",
            aws_secret_access_key="testing_secret_key",
        )
        s3.create_bucket(Bucket="growthdesk-test-bucket")

        async with client:
            presign_res = await client.post(
                "/api/v1/assets/presign-upload",
                headers=_headers(marketer_token, demo_ws.id),
                json={
                    "filename": "hero.png",
                    "content_type": "image/png",
                    "size_bytes": 100,
                    "asset_kind": "image",
                },
            )
            assert presign_res.status_code == 201
            data = presign_res.json()
            asset_id = data["asset_id"]

            # 1. Confirm before uploading -> 404 (not marked uploaded)
            missing_confirm = await client.post(
                f"/api/v1/assets/{asset_id}/confirm",
                headers=_headers(marketer_token, demo_ws.id),
            )
            assert missing_confirm.status_code == 404
            assert store.assets[uuid.UUID(asset_id)].upload_status.value == "pending"

            # 2. Upload mismatched byte size -> 422 and marked failed
            requests.put(
                data["upload_url"],
                data=b"x" * 250,
                headers=data["required_headers"],
                timeout=5,
            )
            mismatch_confirm = await client.post(
                f"/api/v1/assets/{asset_id}/confirm",
                headers=_headers(marketer_token, demo_ws.id),
            )
            assert mismatch_confirm.status_code == 422
            assert store.assets[uuid.UUID(asset_id)].upload_status.value == "failed"


@pytest.mark.asyncio
async def test_s3_validation_and_cross_workspace_isolation(stage2a_client) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    exec_ws = next(w for w in store.workspaces.values() if w.slug == "exec-ws")
    admin_token = token_for(UserRole.ADMIN)
    marketer_token = token_for(UserRole.MARKETING_TEAM)
    exec_asset = next(a for a in store.assets.values() if a.workspace_id == exec_ws.id)

    s3_settings = Settings(
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-chars-long",
        AWS_ACCESS_KEY_ID="testing_access_key",
        AWS_SECRET_ACCESS_KEY="testing_secret_key",
        AWS_REGION="us-east-1",
        AWS_S3_BUCKET="growthdesk-test-bucket",
    )
    from app.main import app

    app.dependency_overrides[get_settings] = lambda: s3_settings

    with mock_aws():
        s3 = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id="testing_access_key",
            aws_secret_access_key="testing_secret_key",
        )
        s3.create_bucket(Bucket="growthdesk-test-bucket")

        async with client:
            # 1. Reject invalid MIME type
            bad_mime = await client.post(
                "/api/v1/assets/presign-upload",
                headers=_headers(marketer_token, demo_ws.id),
                json={
                    "filename": "payload.html",
                    "content_type": "text/html",
                    "size_bytes": 512,
                    "asset_kind": "document",
                },
            )
            assert bad_mime.status_code == 422

            # 2. Reject oversized document (>20 MB)
            oversized = await client.post(
                "/api/v1/assets/presign-upload",
                headers=_headers(marketer_token, demo_ws.id),
                json={
                    "filename": "huge.pdf",
                    "content_type": "application/pdf",
                    "size_bytes": 25 * 1024 * 1024,
                    "asset_kind": "document",
                },
            )
            assert oversized.status_code == 422

            # 3. Cross-workspace asset download/confirm/delete blocked (404 when querying from demo_ws)
            cross_dl = await client.get(
                f"/api/v1/assets/{exec_asset.id}/download-url",
                headers=_headers(admin_token, demo_ws.id),
            )
            assert cross_dl.status_code == 404

            # 4. Marketer cannot access exec_ws assets at all (403)
            forbidden_ws = await client.get(
                "/api/v1/assets",
                headers=_headers(marketer_token, exec_ws.id),
            )
            assert forbidden_ws.status_code == 403

            # 5. Admin uploads asset in demo_ws; marketer (non-uploader, non-admin) cannot delete it (403)
            admin_presign = await client.post(
                "/api/v1/assets/presign-upload",
                headers=_headers(admin_token, demo_ws.id),
                json={
                    "filename": "brief.md",
                    "content_type": "text/markdown",
                    "size_bytes": 12,
                    "asset_kind": "document",
                },
            )
            admin_asset_id = admin_presign.json()["asset_id"]
            marketer_del = await client.delete(
                f"/api/v1/assets/{admin_asset_id}",
                headers=_headers(marketer_token, demo_ws.id),
            )
            assert marketer_del.status_code == 403
