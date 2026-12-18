import asyncio
import time
from typing import Any

import boto3
from botocore.config import Config as BotoConfig
from groq import AsyncGroq
from pinecone import Pinecone
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import redact_secrets
from app.schemas.system import (
    CapabilitiesResponse,
    ExternalPublishingCapability,
    HealthResponse,
    IntegrationStatus,
)


async def check_postgresql(db: AsyncSession) -> IntegrationStatus:
    """Verify live PostgreSQL connectivity using SELECT 1."""
    start = time.perf_counter()
    try:
        await asyncio.wait_for(db.execute(text("SELECT 1")), timeout=3.0)
        latency = round((time.perf_counter() - start) * 1000, 2)
        return IntegrationStatus(
            name="PostgreSQL",
            configured=True,
            status="connected",
            message="PostgreSQL connection is healthy.",
            latency_ms=latency,
        )
    except Exception as exc:
        return IntegrationStatus(
            name="PostgreSQL",
            configured=True,
            status="unavailable",
            message=f"PostgreSQL connection failed: {redact_secrets(str(exc))}",
            setup_hint="Ensure PostgreSQL is running via 'docker compose up -d postgres' and DATABASE_URL is valid.",
        )


async def check_groq(settings: Settings, probe: bool = True) -> IntegrationStatus:
    """Check Groq API credential configuration and optional live connectivity."""
    if not settings.is_groq_configured:
        return IntegrationStatus(
            name="Groq LLM",
            configured=False,
            status="not_configured",
            message="GROQ_API_KEY is missing. Live AI generation, RAG answers, and Assistant tool calling are disabled.",
            setup_hint="Set GROQ_API_KEY in .env. Fake AI responses are never substituted.",
            details={"model": settings.GROQ_MODEL},
        )

    if not probe:
        return IntegrationStatus(
            name="Groq LLM",
            configured=True,
            status="configured",
            message="Groq API key is configured (live probe skipped).",
            details={"model": settings.GROQ_MODEL},
        )

    start = time.perf_counter()
    try:
        client = AsyncGroq(api_key=settings.GROQ_API_KEY, timeout=3.0)
        await asyncio.wait_for(client.models.list(), timeout=3.5)
        latency = round((time.perf_counter() - start) * 1000, 2)
        return IntegrationStatus(
            name="Groq LLM",
            configured=True,
            status="connected",
            message="Groq API is reachable and ready.",
            latency_ms=latency,
            details={"model": settings.GROQ_MODEL},
        )
    except Exception as exc:
        return IntegrationStatus(
            name="Groq LLM",
            configured=True,
            status="unavailable",
            message=f"Groq API check failed: {redact_secrets(str(exc), settings)}",
            setup_hint="Verify GROQ_API_KEY and outbound internet connectivity.",
            details={"model": settings.GROQ_MODEL},
        )


def _probe_pinecone_sync(settings: Settings) -> dict[str, Any]:
    pc = Pinecone(api_key=settings.PINECONE_API_KEY)
    desc = pc.describe_index(settings.PINECONE_INDEX_NAME)
    dimension = getattr(desc, "dimension", None)
    metric = getattr(desc, "metric", None)
    return {"dimension": dimension, "metric": metric}


async def check_pinecone(settings: Settings, probe: bool = True) -> IntegrationStatus:
    """Check Pinecone API configuration and optional live index verification."""
    if not settings.is_pinecone_configured:
        return IntegrationStatus(
            name="Pinecone Vector DB",
            configured=False,
            status="not_configured",
            message="PINECONE_API_KEY is missing. Knowledge Hub vector indexing and semantic RAG retrieval are disabled.",
            setup_hint=(
                f"Set PINECONE_API_KEY and create a {settings.EMBEDDING_DIMENSION}-dimension "
                f"cosine index named '{settings.PINECONE_INDEX_NAME}'."
            ),
            details={
                "index_name": settings.PINECONE_INDEX_NAME,
                "expected_dimension": settings.EMBEDDING_DIMENSION,
            },
        )

    if not probe:
        return IntegrationStatus(
            name="Pinecone Vector DB",
            configured=True,
            status="configured",
            message="Pinecone credentials are configured (live probe skipped).",
            details={
                "index_name": settings.PINECONE_INDEX_NAME,
                "expected_dimension": settings.EMBEDDING_DIMENSION,
            },
        )

    start = time.perf_counter()
    try:
        info = await asyncio.wait_for(asyncio.to_thread(_probe_pinecone_sync, settings), timeout=3.5)
        latency = round((time.perf_counter() - start) * 1000, 2)
        actual_dim = info.get("dimension")
        if actual_dim is not None and actual_dim != settings.EMBEDDING_DIMENSION:
            return IntegrationStatus(
                name="Pinecone Vector DB",
                configured=True,
                status="unavailable",
                message=(
                    f"Pinecone index dimension mismatch: expected {settings.EMBEDDING_DIMENSION}, "
                    f"found {actual_dim}."
                ),
                setup_hint=f"Recreate '{settings.PINECONE_INDEX_NAME}' with dimension={settings.EMBEDDING_DIMENSION}.",
                latency_ms=latency,
                details={
                    "index_name": settings.PINECONE_INDEX_NAME,
                    "dimension": actual_dim,
                    "metric": info.get("metric"),
                },
            )
        return IntegrationStatus(
            name="Pinecone Vector DB",
            configured=True,
            status="connected",
            message="Pinecone index is reachable and matches embedding dimensions.",
            latency_ms=latency,
            details={
                "index_name": settings.PINECONE_INDEX_NAME,
                "dimension": actual_dim,
                "metric": info.get("metric"),
            },
        )
    except Exception as exc:
        return IntegrationStatus(
            name="Pinecone Vector DB",
            configured=True,
            status="unavailable",
            message=f"Pinecone index check failed: {redact_secrets(str(exc), settings)}",
            setup_hint=(
                f"Verify PINECONE_API_KEY and confirm index '{settings.PINECONE_INDEX_NAME}' exists."
            ),
            details={"index_name": settings.PINECONE_INDEX_NAME},
        )


def _probe_s3_sync(settings: Settings) -> None:
    s3_client = boto3.client(
        "s3",
        region_name=settings.AWS_REGION,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        config=BotoConfig(connect_timeout=2, read_timeout=2, retries={"max_attempts": 1}),
    )
    s3_client.head_bucket(Bucket=settings.AWS_S3_BUCKET)


async def check_aws_s3(settings: Settings, probe: bool = True) -> IntegrationStatus:
    """Check AWS S3 credential configuration and optional HeadBucket reachability."""
    if not settings.is_s3_configured:
        return IntegrationStatus(
            name="AWS S3 Storage",
            configured=False,
            status="not_configured",
            message="AWS S3 credentials or bucket name are missing. Pre-signed document and media uploads are disabled.",
            setup_hint="Set AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION, and AWS_S3_BUCKET in .env.",
            details={"region": settings.AWS_REGION, "bucket": settings.AWS_S3_BUCKET or None},
        )

    if not probe:
        return IntegrationStatus(
            name="AWS S3 Storage",
            configured=True,
            status="configured",
            message="AWS S3 credentials and bucket are configured (live probe skipped).",
            details={"region": settings.AWS_REGION, "bucket": settings.AWS_S3_BUCKET},
        )

    start = time.perf_counter()
    try:
        await asyncio.wait_for(asyncio.to_thread(_probe_s3_sync, settings), timeout=3.5)
        latency = round((time.perf_counter() - start) * 1000, 2)
        return IntegrationStatus(
            name="AWS S3 Storage",
            configured=True,
            status="connected",
            message="AWS S3 bucket is reachable.",
            latency_ms=latency,
            details={"region": settings.AWS_REGION, "bucket": settings.AWS_S3_BUCKET},
        )
    except Exception as exc:
        return IntegrationStatus(
            name="AWS S3 Storage",
            configured=True,
            status="unavailable",
            message=f"AWS S3 HeadBucket check failed: {redact_secrets(str(exc), settings)}",
            setup_hint="Verify AWS credentials, IAM s3:ListBucket/HeadBucket permissions, and AWS_S3_BUCKET.",
            details={"region": settings.AWS_REGION, "bucket": settings.AWS_S3_BUCKET},
        )


async def build_health_report(
    db: AsyncSession, settings: Settings, probe_external: bool = True
) -> HealthResponse:
    """Gather health status across PostgreSQL, Groq, Pinecone, and AWS S3."""
    pg_status, groq_status, pinecone_status, s3_status = await asyncio.gather(
        check_postgresql(db),
        check_groq(settings, probe=probe_external),
        check_pinecone(settings, probe=probe_external),
        check_aws_s3(settings, probe=probe_external),
    )

    integrations = {
        "postgresql": pg_status,
        "groq": groq_status,
        "pinecone": pinecone_status,
        "aws_s3": s3_status,
    }
    overall_status = "healthy" if pg_status.status == "connected" else "degraded"
    return HealthResponse(
        app_name=settings.APP_NAME,
        environment=settings.APP_ENV,
        overall_status=overall_status,
        integrations=integrations,
    )


async def build_capabilities_report(
    db: AsyncSession, settings: Settings, probe_external: bool = False
) -> CapabilitiesResponse:
    """Build structured feature availability & integration status payload for clients."""
    health = await build_health_report(db, settings, probe_external=probe_external)
    integrations = health.integrations

    groq_ready = integrations["groq"].status in {"connected", "configured"}
    pinecone_ready = integrations["pinecone"].status in {"connected", "configured"}
    s3_ready = integrations["aws_s3"].status in {"connected", "configured"}
    pg_ready = integrations["postgresql"].status == "connected"

    return CapabilitiesResponse(
        app_name=settings.APP_NAME,
        environment=settings.APP_ENV,
        demo_mode_active=settings.DEMO_MODE,
        integrations=integrations,
        external_publishing={
            "instagram": ExternalPublishingCapability(
                connected=False,
                message=(
                    "No live Instagram publishing integration connected. "
                    "Content can be reviewed and approved internally, but cannot be marked published."
                ),
            ),
            "tiktok": ExternalPublishingCapability(
                connected=False,
                message=(
                    "No live TikTok publishing integration connected. "
                    "Content can be reviewed and approved internally, but cannot be marked published."
                ),
            ),
        },
        features={
            "postgresql_ready": pg_ready,
            "auth_rbac": True,
            "workspace_isolation": True,
            "rag_knowledge_hub": groq_ready and pinecone_ready,
            "ai_content_studio": groq_ready,
            "ai_assistant": groq_ready,
            "s3_media_storage": s3_ready,
        },
    )
