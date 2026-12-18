import io
import json
import logging
import uuid

import boto3
import docx
import pymupdf
import pytest
import requests
from moto import mock_aws

from app.core.config import Settings, get_settings
from app.models.enums import UserRole


def _headers(token: str, workspace_id: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Workspace-Id": str(workspace_id)}


def _s3_test_settings() -> Settings:
    return Settings(
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-chars-long",
        AWS_ACCESS_KEY_ID="testing_access_key",
        AWS_SECRET_ACCESS_KEY="testing_secret_key",
        AWS_REGION="us-east-1",
        AWS_S3_BUCKET="growthdesk-knowledge-test-bucket",
        PINECONE_API_KEY="",
    )


def _sample_pdf() -> bytes:
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text((72, 72), "GrowthDesk AI Brand Voice: Direct, measurable, zero fluff.")
    p2 = doc.new_page()
    p2.insert_text((72, 72), "Audience Persona: B2B Marketing Ops Directors at mid-market SaaS.")
    return doc.tobytes()


def _sample_docx() -> bytes:
    d = docx.Document()
    d.add_paragraph("Product Launch SOP: Coordinate creator briefs 14 days prior to launch.")
    d.add_paragraph("Review all generated ad copy inside the approval queue before export.")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


@pytest.mark.asyncio
async def test_knowledge_unconfigured_s3_returns_503(stage2a_client) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)

    async with client:
        res = await client.post(
            "/api/v1/knowledge/documents/presign-upload",
            headers=_headers(marketer_token, demo_ws.id),
            json={
                "filename": "brand-guide.pdf",
                "content_type": "application/pdf",
                "size_bytes": 2048,
                "category": "brand_guidelines",
            },
        )
        assert res.status_code == 503
        assert res.json()["error_code"] == "integration_unavailable"


@pytest.mark.asyncio
async def test_knowledge_full_upload_confirm_extract_download_and_delete_for_pdf_docx_txt(
    stage2a_client, caplog: pytest.LogCaptureFixture
) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)
    admin_token = token_for(UserRole.ADMIN)

    from app.main import app

    app.dependency_overrides[get_settings] = _s3_test_settings
    caplog.set_level(logging.INFO, logger="growthdesk")

    test_files = [
        (
            "brand-playbook.pdf",
            "application/pdf",
            _sample_pdf(),
            "brand_guidelines",
            "GrowthDesk AI Brand Voice",
            2,
        ),
        (
            "launch-sop.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            _sample_docx(),
            "campaign_brief",
            "Product Launch SOP",
            None,
        ),
        (
            "messaging-notes.txt",
            "text/plain",
            b"Target ICP: Marketing Operations leaders managing multi-channel creator programs.",
            "audience_persona",
            "Target ICP: Marketing Operations",
            1,
        ),
    ]

    with mock_aws():
        s3 = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id="testing_access_key",
            aws_secret_access_key="testing_secret_key",
        )
        s3.create_bucket(Bucket="growthdesk-knowledge-test-bucket")

        created_doc_ids: list[str] = []
        async with client:
            for fname, mime, raw_bytes, category, expected_snippet, expected_pages in test_files:
                # 1. Presign upload
                pre_res = await client.post(
                    "/api/v1/knowledge/documents/presign-upload",
                    headers=_headers(marketer_token, demo_ws.id),
                    json={
                        "filename": fname,
                        "content_type": mime,
                        "size_bytes": len(raw_bytes),
                        "category": category,
                    },
                )
                assert pre_res.status_code == 201
                pre = pre_res.json()
                assert pre["status"] == "pending_upload"
                assert "testing_secret_key" not in json.dumps(pre)
                doc_id = pre["document_id"]
                created_doc_ids.append(doc_id)

                # Cannot download before confirmation
                early_dl = await client.get(
                    f"/api/v1/knowledge/documents/{doc_id}/download-url",
                    headers=_headers(marketer_token, demo_ws.id),
                )
                assert early_dl.status_code == 409

                # 2. Upload file bytes to private S3
                put_res = requests.put(
                    pre["upload_url"],
                    data=raw_bytes,
                    headers=pre["required_headers"],
                    timeout=5,
                )
                assert put_res.status_code in {200, 204}

                # 3. Confirm & extract
                conf_res = await client.post(
                    f"/api/v1/knowledge/documents/{doc_id}/confirm",
                    headers=_headers(marketer_token, demo_ws.id),
                )
                assert conf_res.status_code == 200
                doc_data = conf_res.json()
                assert doc_data["status"] == "ready_for_indexing"
                assert doc_data["page_count"] == expected_pages
                assert doc_data["extracted_char_count"] >= 20
                assert doc_data["processed_at"] is not None
                # Extracted text must NOT be exposed in API response
                assert "extracted_text" not in doc_data
                assert expected_snippet not in json.dumps(doc_data)

                # Private storage holds extracted text for Stage 3B
                stored_text = store.knowledge_texts[uuid.UUID(doc_id)].extracted_text
                assert expected_snippet in stored_text

                # 4. Download URL works and matches original bytes
                dl_res = await client.get(
                    f"/api/v1/knowledge/documents/{doc_id}/download-url",
                    headers=_headers(marketer_token, demo_ws.id),
                )
                assert dl_res.status_code == 200
                file_dl = requests.get(dl_res.json()["download_url"], timeout=5)
                assert file_dl.status_code == 200
                assert file_dl.content == raw_bytes

            # 5. List, filter by filename & status, and paginate
            list_res = await client.get(
                "/api/v1/knowledge/documents?status=ready_for_indexing&page=1&page_size=2",
                headers=_headers(marketer_token, demo_ws.id),
            )
            assert list_res.status_code == 200
            list_body = list_res.json()
            assert list_body["total"] == 3
            assert len(list_body["items"]) == 2
            assert list_body["total_pages"] == 2

            search_res = await client.get(
                "/api/v1/knowledge/documents?filename=launch-sop",
                headers=_headers(marketer_token, demo_ws.id),
            )
            assert search_res.status_code == 200
            assert search_res.json()["total"] == 1
            assert search_res.json()["items"][0]["original_filename"] == "launch-sop.docx"

            # 6. Delete first document as Admin -> purges extracted text & S3 object
            del_res = await client.delete(
                f"/api/v1/knowledge/documents/{created_doc_ids[0]}",
                headers=_headers(admin_token, demo_ws.id),
            )
            assert del_res.status_code == 204
            assert uuid.UUID(created_doc_ids[0]) not in store.knowledge_texts

            get_deleted = await client.get(
                f"/api/v1/knowledge/documents/{created_doc_ids[0]}",
                headers=_headers(admin_token, demo_ws.id),
            )
            assert get_deleted.status_code == 404

    # Verify extracted document text was never logged
    for rec in caplog.records:
        assert "Direct, measurable, zero fluff" not in rec.getMessage()


@pytest.mark.asyncio
async def test_knowledge_failures_missing_s3_empty_and_malformed_docs(stage2a_client) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)

    from app.main import app

    app.dependency_overrides[get_settings] = _s3_test_settings

    with mock_aws():
        s3 = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id="testing_access_key",
            aws_secret_access_key="testing_secret_key",
        )
        s3.create_bucket(Bucket="growthdesk-knowledge-test-bucket")

        async with client:
            # 1. Missing S3 object on confirm -> 404, remains pending_upload
            pre_missing = await client.post(
                "/api/v1/knowledge/documents/presign-upload",
                headers=_headers(marketer_token, demo_ws.id),
                json={
                    "filename": "missing.txt",
                    "content_type": "text/plain",
                    "size_bytes": 100,
                },
            )
            missing_id = pre_missing.json()["document_id"]
            conf_missing = await client.post(
                f"/api/v1/knowledge/documents/{missing_id}/confirm",
                headers=_headers(marketer_token, demo_ws.id),
            )
            assert conf_missing.status_code == 404
            assert store.knowledge_docs[uuid.UUID(missing_id)].status.value == "pending_upload"

            # 2. Empty TXT file -> confirm fails 422 & persists failed status + error code
            empty_bytes = b"   \n   "
            pre_empty = await client.post(
                "/api/v1/knowledge/documents/presign-upload",
                headers=_headers(marketer_token, demo_ws.id),
                json={
                    "filename": "empty.txt",
                    "content_type": "text/plain",
                    "size_bytes": len(empty_bytes),
                },
            )
            empty_pre = pre_empty.json()
            requests.put(
                empty_pre["upload_url"],
                data=empty_bytes,
                headers=empty_pre["required_headers"],
                timeout=5,
            )
            conf_empty = await client.post(
                f"/api/v1/knowledge/documents/{empty_pre['document_id']}/confirm",
                headers=_headers(marketer_token, demo_ws.id),
            )
            assert conf_empty.status_code == 422
            assert conf_empty.json()["error_code"] == "empty_document"

            get_empty = await client.get(
                f"/api/v1/knowledge/documents/{empty_pre['document_id']}",
                headers=_headers(marketer_token, demo_ws.id),
            )
            assert get_empty.status_code == 200
            assert get_empty.json()["status"] == "failed"
            assert get_empty.json()["extraction_error_code"] == "EMPTY_DOCUMENT"

            # 3. Malformed PDF (plain text disguised with application/pdf MIME) -> failed
            fake_pdf = b"Definitely not a PDF binary stream"
            pre_bad = await client.post(
                "/api/v1/knowledge/documents/presign-upload",
                headers=_headers(marketer_token, demo_ws.id),
                json={
                    "filename": "fake.pdf",
                    "content_type": "application/pdf",
                    "size_bytes": len(fake_pdf),
                },
            )
            bad_pre = pre_bad.json()
            requests.put(
                bad_pre["upload_url"],
                data=fake_pdf,
                headers=bad_pre["required_headers"],
                timeout=5,
            )
            conf_bad = await client.post(
                f"/api/v1/knowledge/documents/{bad_pre['document_id']}/confirm",
                headers=_headers(marketer_token, demo_ws.id),
            )
            assert conf_bad.status_code == 422
            assert conf_bad.json()["error_code"] == "malformed_document"


@pytest.mark.asyncio
async def test_knowledge_validation_rbac_and_workspace_isolation(stage2a_client) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    exec_ws = next(w for w in store.workspaces.values() if w.slug == "exec-ws")
    admin_token = token_for(UserRole.ADMIN)
    marketer_token = token_for(UserRole.MARKETING_TEAM)

    from app.main import app

    app.dependency_overrides[get_settings] = _s3_test_settings

    with mock_aws():
        s3 = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id="testing_access_key",
            aws_secret_access_key="testing_secret_key",
        )
        s3.create_bucket(Bucket="growthdesk-knowledge-test-bucket")

        async with client:
            # 1. Unauthorized -> 401
            no_auth = await client.get(
                "/api/v1/knowledge/documents", headers={"X-Workspace-Id": str(demo_ws.id)}
            )
            assert no_auth.status_code == 401

            # 2. Unsupported file type (.html / .md) & MIME mismatch & oversized -> 422
            for bad_payload in (
                {
                    "filename": "script.html",
                    "content_type": "text/html",
                    "size_bytes": 100,
                },
                {
                    "filename": "mismatch.pdf",
                    "content_type": "text/plain",
                    "size_bytes": 100,
                },
                {
                    "filename": "huge.pdf",
                    "content_type": "application/pdf",
                    "size_bytes": 25 * 1024 * 1024,
                },
            ):
                res = await client.post(
                    "/api/v1/knowledge/documents/presign-upload",
                    headers=_headers(marketer_token, demo_ws.id),
                    json=bad_payload,
                )
                assert res.status_code == 422

            # 3. Admin creates doc in exec_ws; marketer cannot access exec_ws (403)
            exec_pre = await client.post(
                "/api/v1/knowledge/documents/presign-upload",
                headers=_headers(admin_token, exec_ws.id),
                json={
                    "filename": "exec-secret.txt",
                    "content_type": "text/plain",
                    "size_bytes": 40,
                },
            )
            assert exec_pre.status_code == 201
            exec_doc_id = exec_pre.json()["document_id"]

            forbidden_ws = await client.get(
                "/api/v1/knowledge/documents", headers=_headers(marketer_token, exec_ws.id)
            )
            assert forbidden_ws.status_code == 403

            # Admin querying exec_doc_id from demo_ws -> 404 (strict isolation)
            cross_ws = await client.get(
                f"/api/v1/knowledge/documents/{exec_doc_id}",
                headers=_headers(admin_token, demo_ws.id),
            )
            assert cross_ws.status_code == 404

            # 4. Admin creates doc in demo_ws; marketer (not creator, not admin) cannot delete it (403)
            demo_admin_pre = await client.post(
                "/api/v1/knowledge/documents/presign-upload",
                headers=_headers(admin_token, demo_ws.id),
                json={
                    "filename": "admin-sop.txt",
                    "content_type": "text/plain",
                    "size_bytes": 50,
                },
            )
            demo_admin_doc_id = demo_admin_pre.json()["document_id"]
            marketer_del = await client.delete(
                f"/api/v1/knowledge/documents/{demo_admin_doc_id}",
                headers=_headers(marketer_token, demo_ws.id),
            )
            assert marketer_del.status_code == 403
