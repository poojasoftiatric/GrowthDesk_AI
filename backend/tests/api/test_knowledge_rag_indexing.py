import math
import uuid
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

import boto3
import pytest
import requests
from moto import mock_aws

from app.core.config import Settings, get_settings
from app.models.enums import KnowledgeDocStatus, UserRole
from app.services import pinecone_service


def _headers(token: str, workspace_id: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Workspace-Id": str(workspace_id)}


def _rag_test_settings(*, pinecone_key: str = "pcsk_fake_test_key_123456") -> Settings:
    return Settings(
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-chars-long",
        AWS_ACCESS_KEY_ID="testing_access_key",
        AWS_SECRET_ACCESS_KEY="testing_secret_key",
        AWS_REGION="us-east-1",
        AWS_S3_BUCKET="growthdesk-rag-test-bucket",
        PINECONE_API_KEY=pinecone_key,
        PINECONE_INDEX_NAME="growthdesk-knowledge",
        CHUNK_SIZE_CHARS=240,
        CHUNK_OVERLAP_CHARS=40,
        PINECONE_UPSERT_BATCH_SIZE=2,
    )


def _cosine_sim(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na > 0 and nb > 0 else 0.0


@dataclass
class _FakeDocsNamespaceStore:
    records: dict[str, dict[str, Any]]


class FakePineconeIndex:
    """In-memory mock matching Pinecone v11 Index.documents API."""

    def __init__(self) -> None:
        self.namespaces: dict[str, dict[str, dict[str, Any]]] = {}
        self.fail_on_upsert_call: int | None = None
        self.upsert_call_count = 0
        self.ops_log: list[str] = []
        self.documents = _FakeDocumentsClient(self)


class _FakeDocumentsClient:
    def __init__(self, parent: FakePineconeIndex) -> None:
        self._parent = parent

    def list(
        self,
        *,
        namespace: str,
        prefix: str | None = None,
        limit: int | None = None,
        pagination_token: str | None = None,
        timeout: float | None = None,
    ) -> list[SimpleNamespace]:
        self._parent.ops_log.append("list")
        ns = self._parent.namespaces.get(namespace, {})
        ids = sorted(vid for vid in ns if prefix is None or vid.startswith(prefix))
        return [SimpleNamespace(id=vid) for vid in ids]

    def upsert(
        self, *, namespace: str, documents: list[dict[str, Any]], timeout: float | None = None
    ) -> SimpleNamespace:
        self._parent.ops_log.append("upsert")
        self._parent.upsert_call_count += 1
        if (
            self._parent.fail_on_upsert_call is not None
            and self._parent.upsert_call_count == self._parent.fail_on_upsert_call
        ):
            raise RuntimeError("Simulated Pinecone transient batch failure")
        ns = self._parent.namespaces.setdefault(namespace, {})
        for doc in documents:
            ns[doc["_id"]] = dict(doc)
        return SimpleNamespace(upserted_count=len(documents))

    def fetch(self, *, namespace: str, ids: list[str], timeout: float | None = None) -> SimpleNamespace:
        self._parent.ops_log.append("fetch")
        ns = self._parent.namespaces.get(namespace, {})
        found = {vid: ns[vid] for vid in ids if vid in ns}
        return SimpleNamespace(documents=found)

    def delete(
        self,
        *,
        namespace: str,
        ids: list[str] | None = None,
        filter: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> SimpleNamespace:
        self._parent.ops_log.append("delete")
        ns = self._parent.namespaces.setdefault(namespace, {})
        if ids is not None:
            for vid in ids:
                ns.pop(vid, None)
        elif filter is not None:
            to_del = [
                vid
                for vid, rec in ns.items()
                if all(rec.get(k) == cond.get("$eq") for k, cond in filter.items())
            ]
            for vid in to_del:
                ns.pop(vid, None)
        return SimpleNamespace(matched_records=None)

    def search(
        self,
        *,
        namespace: str,
        score_by: list[Any],
        top_k: int,
        filter: dict[str, Any] | None = None,
        include_fields: list[str] | None = None,
        timeout: float | None = None,
    ) -> SimpleNamespace:
        ns = self._parent.namespaces.get(namespace, {})
        query_vec = score_by[0].values
        scored: list[dict[str, Any]] = []
        for rec in ns.values():
            if filter and not all(rec.get(k) == cond.get("$eq") for k, cond in filter.items()):
                continue
            score = _cosine_sim(query_vec, rec["embedding"])
            item = {"_id": rec["_id"], "_score": score}
            for field_name in include_fields or []:
                if field_name in rec:
                    item[field_name] = rec[field_name]
            scored.append(item)
        scored.sort(key=lambda r: r["_score"], reverse=True)
        return SimpleNamespace(matches=scored[:top_k])


async def _upload_and_confirm_txt(
    client, headers: dict[str, str], filename: str, text_bytes: bytes, category: str = "brand_guidelines"
) -> str:
    pre = await client.post(
        "/api/v1/knowledge/documents/presign-upload",
        headers=headers,
        json={
            "filename": filename,
            "content_type": "text/plain",
            "size_bytes": len(text_bytes),
            "category": category,
        },
    )
    assert pre.status_code == 201
    pre_data = pre.json()
    put_res = requests.put(
        pre_data["upload_url"],
        data=text_bytes,
        headers=pre_data["required_headers"],
        timeout=5,
    )
    assert put_res.status_code in {200, 204}
    conf = await client.post(
        f"/api/v1/knowledge/documents/{pre_data['document_id']}/confirm",
        headers=headers,
    )
    assert conf.status_code == 200
    assert conf.json()["status"] == "ready_for_indexing"
    return str(pre_data["document_id"])


@pytest.mark.asyncio
async def test_indexing_missing_pinecone_config_returns_503(stage2a_client) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)
    headers = _headers(marketer_token, demo_ws.id)

    from app.main import app

    app.dependency_overrides[get_settings] = lambda: _rag_test_settings(pinecone_key="")

    with mock_aws():
        s3 = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id="testing_access_key",
            aws_secret_access_key="testing_secret_key",
        )
        s3.create_bucket(Bucket="growthdesk-rag-test-bucket")

        async with client:
            doc_id = await _upload_and_confirm_txt(
                client,
                headers,
                "brand-notes.txt",
                b"GrowthDesk AI keeps brand voice crisp, measurable, and customer-centric.",
            )
            idx_res = await client.post(
                f"/api/v1/knowledge/documents/{doc_id}/index",
                headers=headers,
            )
            assert idx_res.status_code == 503
            assert idx_res.json()["error_code"] == "integration_unavailable"
            # Status remains ready_for_indexing (not corrupted)
            assert store.knowledge_docs[uuid.UUID(doc_id)].status == KnowledgeDocStatus.READY_FOR_INDEXING

            search_res = await client.post(
                "/api/v1/knowledge/search",
                headers=headers,
                json={"query": "brand voice", "top_k": 3},
            )
            assert search_res.status_code == 503


@pytest.mark.asyncio
async def test_index_search_idempotency_isolation_and_delete_cleanup(
    monkeypatch: pytest.MonkeyPatch, stage2a_client
) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    exec_ws = next(w for w in store.workspaces.values() if w.slug == "exec-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)
    admin_token = token_for(UserRole.ADMIN)

    from app.main import app

    app.dependency_overrides[get_settings] = lambda: _rag_test_settings()

    fake_index = FakePineconeIndex()
    monkeypatch.setattr(
        pinecone_service,
        "_get_client_and_index",
        lambda _s: (None, fake_index),
    )

    demo_text = (
        b"GrowthDesk AI Brand Voice: Direct, evidence-driven, and built for marketing ops teams.\n\n"
        b"Creator Playbook: Brief TikTok and Instagram creators 14 days before product launch.\n\n"
        b"Target KPI: Maintain blended ROAS above 3.5x across LinkedIn ABM and creator sprints."
    )
    exec_text = b"CONFIDENTIAL EXEC STRATEGY: Board-level acquisition roadmap and private M&A targets."

    with mock_aws():
        s3 = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id="testing_access_key",
            aws_secret_access_key="testing_secret_key",
        )
        s3.create_bucket(Bucket="growthdesk-rag-test-bucket")

        async with client:
            demo_headers = _headers(marketer_token, demo_ws.id)
            exec_headers = _headers(admin_token, exec_ws.id)

            # 1. Upload & index document in demo_ws and another in exec_ws
            demo_doc_id = await _upload_and_confirm_txt(
                client, demo_headers, "brand-playbook.txt", demo_text, "brand_guidelines"
            )
            exec_doc_id = await _upload_and_confirm_txt(
                client, exec_headers, "exec-roadmap.txt", exec_text, "competitor_intel"
            )

            idx_demo = await client.post(
                f"/api/v1/knowledge/documents/{demo_doc_id}/index", headers=demo_headers
            )
            assert idx_demo.status_code == 200
            idx_body = idx_demo.json()
            assert idx_body["document"]["status"] == "indexed"
            assert idx_body["vector_dimension"] == 384
            assert idx_body["pinecone_namespace"] == demo_ws.pinecone_namespace
            first_chunk_count = idx_body["chunks_indexed"]
            assert first_chunk_count >= 2

            idx_exec = await client.post(
                f"/api/v1/knowledge/documents/{exec_doc_id}/index", headers=exec_headers
            )
            assert idx_exec.status_code == 200

            # 2. Idempotent re-indexing does not create duplicate vectors
            reidx_demo = await client.post(
                f"/api/v1/knowledge/documents/{demo_doc_id}/index", headers=demo_headers
            )
            assert reidx_demo.status_code == 200
            assert reidx_demo.json()["chunks_indexed"] == first_chunk_count
            assert len(fake_index.namespaces[demo_ws.pinecone_namespace]) == first_chunk_count

            # 3. Semantic search returns relevant chunks from demo_ws ONLY (never exec_ws)
            search_res = await client.post(
                "/api/v1/knowledge/search",
                headers=demo_headers,
                json={"query": "What is the brand voice and creator briefing timeline?", "top_k": 5},
            )
            assert search_res.status_code == 200
            s_data = search_res.json()
            assert s_data["total_results"] >= 1
            for hit in s_data["results"]:
                assert hit["workspace_id"] == str(demo_ws.id)
                assert hit["document_id"] == demo_doc_id
                assert "M&A targets" not in hit["chunk_text"]

            # 4. Searching with category that has no matching docs returns 0 hits cleanly
            empty_cat = await client.post(
                "/api/v1/knowledge/search",
                headers=demo_headers,
                json={"query": "brand voice", "top_k": 5, "category": "competitor_intel"},
            )
            assert empty_cat.status_code == 200
            assert empty_cat.json()["total_results"] == 0
            assert empty_cat.json()["results"] == []

            # 5. Cross-workspace document_id filter -> 404; unauthorized -> 401; empty query -> 422
            cross_doc_search = await client.post(
                "/api/v1/knowledge/search",
                headers=_headers(admin_token, demo_ws.id),
                json={"query": "acquisition roadmap", "document_id": exec_doc_id},
            )
            assert cross_doc_search.status_code == 404

            unauth = await client.post(
                "/api/v1/knowledge/search",
                headers={"X-Workspace-Id": str(demo_ws.id)},
                json={"query": "brand voice"},
            )
            assert unauth.status_code == 401

            empty_q = await client.post(
                "/api/v1/knowledge/search",
                headers=demo_headers,
                json={"query": "   "},
            )
            assert empty_q.status_code == 422

            # 6. Deleting document removes Pinecone vectors and subsequent search yields 0 results
            del_res = await client.delete(f"/api/v1/knowledge/documents/{demo_doc_id}", headers=demo_headers)
            assert del_res.status_code == 204
            assert len(fake_index.namespaces[demo_ws.pinecone_namespace]) == 0

            post_del_search = await client.post(
                "/api/v1/knowledge/search",
                headers=demo_headers,
                json={"query": "brand voice", "top_k": 5},
            )
            assert post_del_search.status_code == 200
            assert post_del_search.json()["total_results"] == 0


@pytest.mark.asyncio
async def test_partial_batch_failure_retry_and_concurrent_lock(
    monkeypatch: pytest.MonkeyPatch, stage2a_client
) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)
    headers = _headers(marketer_token, demo_ws.id)

    from app.main import app

    app.dependency_overrides[get_settings] = lambda: _rag_test_settings()

    fake_index = FakePineconeIndex()
    # Batch size is 2; make the 4th upsert call fail (batch 2 on attempt 1..3) -> fail!
    # Wait: upsert retries 3 times per batch, so call 1 succeeds (batch 1), calls 2,3,4 fail (batch 2).
    call_counter = {"n": 0}

    def flaky_upsert(*, namespace: str, documents: list[dict[str, Any]], timeout: float | None = None):
        call_counter["n"] += 1
        if call_counter["n"] in {2, 3, 4}:
            raise RuntimeError("Simulated Pinecone batch 2 outage")
        ns = fake_index.namespaces.setdefault(namespace, {})
        for doc in documents:
            ns[doc["_id"]] = dict(doc)
        return SimpleNamespace(upserted_count=len(documents))

    monkeypatch.setattr(fake_index.documents, "upsert", flaky_upsert)
    monkeypatch.setattr(
        pinecone_service,
        "_get_client_and_index",
        lambda _s: (None, fake_index),
    )

    long_text = (
        b"Section 1: Brand messaging framework for GrowthDesk AI enterprise buyers, focusing on "
        b"direct, measurable marketing ROI across creator and paid acquisition programs.\n\n"
        b"Section 2: Creator onboarding checklist, brief approvals, and deliverable milestones "
        b"for Q4 multi-channel product launch sprints.\n\n"
        b"Section 3: Attribution reporting rules, blended ROAS governance standards, and weekly "
        b"channel spend audits for RevOps leadership.\n\n"
        b"Section 4: Paid LinkedIn ABM ad copy approval guidelines, compliance checks, and "
        b"brand voice tone rules for global campaigns."
    )

    with mock_aws():
        s3 = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id="testing_access_key",
            aws_secret_access_key="testing_secret_key",
        )
        s3.create_bucket(Bucket="growthdesk-rag-test-bucket")

        async with client:
            doc_id = await _upload_and_confirm_txt(client, headers, "long-guide.txt", long_text)

            # 1. Partial batch failure sets status = failed cleanly
            fail_res = await client.post(f"/api/v1/knowledge/documents/{doc_id}/index", headers=headers)
            assert fail_res.status_code == 503
            doc_obj = store.knowledge_docs[uuid.UUID(doc_id)]
            assert doc_obj.status == KnowledgeDocStatus.FAILED
            assert doc_obj.extraction_error_code == "INDEXING_INTEGRATION_UNAVAILABLE"

            # 2. Retry succeeds cleanly and reaches indexed
            retry_res = await client.post(f"/api/v1/knowledge/documents/{doc_id}/index", headers=headers)
            assert retry_res.status_code == 200
            assert retry_res.json()["document"]["status"] == "indexed"

            # 3. Concurrent indexing guard rejects when status is already 'indexing'
            doc_obj.status = KnowledgeDocStatus.INDEXING
            concurrent_res = await client.post(f"/api/v1/knowledge/documents/{doc_id}/index", headers=headers)
            assert concurrent_res.status_code == 409
            assert "already in progress" in concurrent_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_search_empty_namespace_not_found_returns_zero_results(
    monkeypatch: pytest.MonkeyPatch, stage2a_client
) -> None:
    from pinecone.errors import NotFoundError as PineconeNotFoundError

    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)

    from app.main import app

    app.dependency_overrides[get_settings] = lambda: _rag_test_settings()

    fake_index = FakePineconeIndex()

    def raise_ns_not_found(**_kwargs: Any) -> Any:
        raise PineconeNotFoundError("Namespace not found", status_code=404)

    monkeypatch.setattr(fake_index.documents, "search", raise_ns_not_found)
    monkeypatch.setattr(pinecone_service, "_get_client_and_index", lambda _s: (None, fake_index))

    async with client:
        res = await client.post(
            "/api/v1/knowledge/search",
            headers=_headers(marketer_token, demo_ws.id),
            json={"query": "brand guidelines", "top_k": 5},
        )
        assert res.status_code == 200
        assert res.json()["total_results"] == 0
        assert res.json()["results"] == []


@pytest.mark.asyncio
async def test_reindex_failure_preserves_working_index_and_chunk_count(
    monkeypatch: pytest.MonkeyPatch, stage2a_client
) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)
    headers = _headers(marketer_token, demo_ws.id)

    from app.main import app

    app.dependency_overrides[get_settings] = lambda: _rag_test_settings()
    fake_index = FakePineconeIndex()
    monkeypatch.setattr(pinecone_service, "_get_client_and_index", lambda _s: (None, fake_index))

    initial_text = (
        b"Section 1: Brand messaging framework for GrowthDesk AI enterprise buyers, focusing on "
        b"direct, measurable marketing ROI across creator and paid acquisition programs.\n\n"
        b"Section 2: Creator onboarding checklist, brief approvals, and deliverable milestones "
        b"for Q4 multi-channel product launch sprints.\n\n"
        b"Section 3: Attribution reporting rules, blended ROAS governance standards, and weekly "
        b"channel spend audits for RevOps leadership.\n\n"
        b"Section 4: Paid LinkedIn ABM ad copy approval guidelines, compliance checks, and "
        b"brand voice tone rules for global campaigns."
    )

    with mock_aws():
        s3 = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id="testing_access_key",
            aws_secret_access_key="testing_secret_key",
        )
        s3.create_bucket(Bucket="growthdesk-rag-test-bucket")

        async with client:
            doc_id = await _upload_and_confirm_txt(client, headers, "brand-guide.txt", initial_text)

            # 1. Initial indexing succeeds cleanly with 4 chunks
            ok_res = await client.post(f"/api/v1/knowledge/documents/{doc_id}/index", headers=headers)
            assert ok_res.status_code == 200
            initial_chunks = ok_res.json()["chunks_indexed"]
            assert initial_chunks == 4
            ns_vectors = fake_index.namespaces[demo_ws.pinecone_namespace]
            assert len(ns_vectors) == 4

            # 2. Simulate re-index failure during upsert -> delete MUST NOT run, working index preserved!
            fake_index.ops_log.clear()

            def fail_all_upserts(
                *, namespace: str, documents: list[dict[str, Any]], timeout: float | None = None
            ):
                fake_index.ops_log.append("upsert")
                raise RuntimeError("Simulated Pinecone outage during re-index")

            monkeypatch.setattr(fake_index.documents, "upsert", fail_all_upserts)

            reindex_fail = await client.post(f"/api/v1/knowledge/documents/{doc_id}/index", headers=headers)
            assert reindex_fail.status_code == 503
            assert "delete" not in fake_index.ops_log
            assert len(fake_index.namespaces[demo_ws.pinecone_namespace]) == 4

            # PostgreSQL status & chunk_count remain preserved as INDEXED / 4 with REINDEX_FAILED error
            doc_obj = store.knowledge_docs[uuid.UUID(doc_id)]
            assert doc_obj.status == KnowledgeDocStatus.INDEXED
            assert doc_obj.chunk_count == 4
            assert doc_obj.extraction_error_code == "REINDEX_FAILED"

            # Search continues working against the preserved index
            search_res = await client.post(
                "/api/v1/knowledge/search",
                headers=headers,
                json={"query": "LinkedIn ABM ad copy approval", "top_k": 3},
            )
            assert search_res.status_code == 200
            assert search_res.json()["total_results"] >= 1


@pytest.mark.asyncio
async def test_reindex_fewer_chunks_verifies_new_then_prunes_only_stale_vectors(
    monkeypatch: pytest.MonkeyPatch, stage2a_client
) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)
    headers = _headers(marketer_token, demo_ws.id)

    from app.main import app

    app.dependency_overrides[get_settings] = lambda: _rag_test_settings()
    fake_index = FakePineconeIndex()
    monkeypatch.setattr(pinecone_service, "_get_client_and_index", lambda _s: (None, fake_index))

    four_chunk_text = (
        b"Section 1: Brand messaging framework for GrowthDesk AI enterprise buyers, focusing on "
        b"direct, measurable marketing ROI across creator and paid acquisition programs.\n\n"
        b"Section 2: Creator onboarding checklist, brief approvals, and deliverable milestones "
        b"for Q4 multi-channel product launch sprints.\n\n"
        b"Section 3: Attribution reporting rules, blended ROAS governance standards, and weekly "
        b"channel spend audits for RevOps leadership.\n\n"
        b"Section 4: Paid LinkedIn ABM ad copy approval guidelines, compliance checks, and "
        b"brand voice tone rules for global campaigns."
    )
    other_doc_text = b"Separate companion document in the same workspace that must remain untouched."

    with mock_aws():
        s3 = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id="testing_access_key",
            aws_secret_access_key="testing_secret_key",
        )
        s3.create_bucket(Bucket="growthdesk-rag-test-bucket")

        async with client:
            doc_id = await _upload_and_confirm_txt(client, headers, "primary.txt", four_chunk_text)
            other_id = await _upload_and_confirm_txt(client, headers, "companion.txt", other_doc_text)

            assert (
                await client.post(f"/api/v1/knowledge/documents/{doc_id}/index", headers=headers)
            ).status_code == 200
            assert (
                await client.post(f"/api/v1/knowledge/documents/{other_id}/index", headers=headers)
            ).status_code == 200

            ns_vectors = fake_index.namespaces[demo_ws.pinecone_namespace]
            assert len(ns_vectors) == 5  # 4 chunks for doc_id + 1 chunk for other_id

            # Update extracted text to 1 concise chunk and re-index
            new_short_text = "Updated concise Brand Playbook: Focus strictly on verified Q4 creator ROI."
            store.knowledge_texts[uuid.UUID(doc_id)].extracted_text = new_short_text
            store.knowledge_texts[uuid.UUID(doc_id)].char_count = len(new_short_text)

            fake_index.ops_log.clear()
            reidx = await client.post(f"/api/v1/knowledge/documents/{doc_id}/index", headers=headers)
            assert reidx.status_code == 200
            assert reidx.json()["chunks_indexed"] == 1
            assert reidx.json()["document"]["status"] == "indexed"
            assert reidx.json()["document"]["extraction_error_code"] is None

            # Verify upsert and fetch happened BEFORE delete (never deleting prior index before verification)
            assert "delete" in fake_index.ops_log
            assert fake_index.ops_log.index("fetch") < fake_index.ops_log.index("delete")
            assert fake_index.ops_log.index("upsert") < fake_index.ops_log.index("delete")

            # Stale chunks (1, 2, 3) removed; chunk 0 updated; companion doc untouched (total 2)
            assert len(ns_vectors) == 2
            kept_doc_vec = ns_vectors[f"ws:{demo_ws.id}:doc:{doc_id}:chunk:0"]
            assert kept_doc_vec["chunk_text"] == new_short_text
            assert f"ws:{demo_ws.id}:doc:{doc_id}:chunk:1" not in ns_vectors
            assert f"ws:{demo_ws.id}:doc:{other_id}:chunk:0" in ns_vectors
