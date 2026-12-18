import asyncio
from typing import Any

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError

from app.core.config import Settings
from app.core.exceptions import IntegrationUnavailableError, NotFoundError
from app.core.security import redact_secrets


def ensure_s3_configured(settings: Settings) -> None:
    """Fail fast with 503 when AWS S3 credentials or bucket are missing."""
    if not settings.is_s3_configured:
        raise IntegrationUnavailableError(
            service_name="AWS S3 Storage",
            message="AWS S3 credentials or bucket name are not configured.",
            setup_hint=(
                "Set AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION, and AWS_S3_BUCKET in .env."
            ),
        )


def _create_s3_client(settings: Settings) -> Any:
    return boto3.client(
        "s3",
        region_name=settings.AWS_REGION,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        config=BotoConfig(
            signature_version="s3v4",
            connect_timeout=5,
            read_timeout=10,
            retries={"max_attempts": 2},
        ),
    )


def _presign_put_sync(settings: Settings, s3_key: str, content_type: str, expires_in: int) -> str:
    client = _create_s3_client(settings)
    return str(
        client.generate_presigned_url(
            ClientMethod="put_object",
            Params={
                "Bucket": settings.AWS_S3_BUCKET,
                "Key": s3_key,
                "ContentType": content_type,
            },
            ExpiresIn=expires_in,
        )
    )


def _presign_get_sync(
    settings: Settings,
    s3_key: str,
    original_filename: str,
    content_type: str,
    expires_in: int,
) -> str:
    client = _create_s3_client(settings)
    return str(
        client.generate_presigned_url(
            ClientMethod="get_object",
            Params={
                "Bucket": settings.AWS_S3_BUCKET,
                "Key": s3_key,
                "ResponseContentType": content_type,
                "ResponseContentDisposition": f'inline; filename="{original_filename}"',
            },
            ExpiresIn=expires_in,
        )
    )


def _head_object_sync(settings: Settings, s3_key: str) -> dict[str, Any]:
    client = _create_s3_client(settings)
    response = client.head_object(Bucket=settings.AWS_S3_BUCKET, Key=s3_key)
    return {
        "content_length": int(response.get("ContentLength", 0)),
        "content_type": str(response.get("ContentType", "")).split(";")[0].strip().lower(),
        "etag": str(response.get("ETag", "")).strip('"'),
    }


def _delete_object_sync(settings: Settings, s3_key: str) -> None:
    client = _create_s3_client(settings)
    client.delete_object(Bucket=settings.AWS_S3_BUCKET, Key=s3_key)


def _download_object_bytes_sync(settings: Settings, s3_key: str) -> bytes:
    client = _create_s3_client(settings)
    response = client.get_object(Bucket=settings.AWS_S3_BUCKET, Key=s3_key)
    body = response["Body"]
    try:
        return bytes(body.read())
    finally:
        body.close()


async def generate_presigned_upload_url(
    settings: Settings,
    s3_key: str,
    content_type: str,
) -> str:
    ensure_s3_configured(settings)
    try:
        return await asyncio.to_thread(
            _presign_put_sync,
            settings,
            s3_key,
            content_type,
            settings.AWS_S3_PRESIGNED_UPLOAD_EXPIRES_SECONDS,
        )
    except Exception as exc:
        raise IntegrationUnavailableError(
            service_name="AWS S3 Storage",
            message=f"Could not generate upload URL: {redact_secrets(str(exc), settings)}",
            setup_hint="Verify AWS credentials and S3 bucket configuration.",
        ) from exc


async def head_object(settings: Settings, s3_key: str) -> dict[str, Any]:
    ensure_s3_configured(settings)
    try:
        return await asyncio.to_thread(_head_object_sync, settings, s3_key)
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        status_code = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if code in {"404", "NoSuchKey", "NotFound"} or status_code == 404:
            raise NotFoundError(
                "Uploaded object was not found in S3. Complete the PUT upload before confirming."
            ) from exc
        raise IntegrationUnavailableError(
            service_name="AWS S3 Storage",
            message=f"S3 HeadObject verification failed: {redact_secrets(str(exc), settings)}",
            setup_hint="Check AWS S3 permissions (s3:GetObject) and bucket reachability.",
        ) from exc
    except Exception as exc:
        raise IntegrationUnavailableError(
            service_name="AWS S3 Storage",
            message=f"S3 HeadObject verification failed: {redact_secrets(str(exc), settings)}",
        ) from exc


async def generate_presigned_download_url(
    settings: Settings,
    s3_key: str,
    original_filename: str,
    content_type: str,
) -> str:
    ensure_s3_configured(settings)
    try:
        return await asyncio.to_thread(
            _presign_get_sync,
            settings,
            s3_key,
            original_filename,
            content_type,
            settings.AWS_S3_PRESIGNED_DOWNLOAD_EXPIRES_SECONDS,
        )
    except Exception as exc:
        raise IntegrationUnavailableError(
            service_name="AWS S3 Storage",
            message=f"Could not generate download URL: {redact_secrets(str(exc), settings)}",
        ) from exc


async def delete_object(settings: Settings, s3_key: str) -> None:
    ensure_s3_configured(settings)
    try:
        await asyncio.to_thread(_delete_object_sync, settings, s3_key)
    except Exception as exc:
        raise IntegrationUnavailableError(
            service_name="AWS S3 Storage",
            message=f"Could not delete object from S3: {redact_secrets(str(exc), settings)}",
        ) from exc


async def download_object_bytes(settings: Settings, s3_key: str) -> bytes:
    """Download private S3 object bytes strictly using backend-owned s3_key."""
    ensure_s3_configured(settings)
    try:
        return await asyncio.to_thread(_download_object_bytes_sync, settings, s3_key)
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        status_code = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if code in {"404", "NoSuchKey", "NotFound"} or status_code == 404:
            raise NotFoundError("Document object was not found in S3.") from exc
        raise IntegrationUnavailableError(
            service_name="AWS S3 Storage",
            message=f"Could not download object from S3: {redact_secrets(str(exc), settings)}",
        ) from exc
    except Exception as exc:
        raise IntegrationUnavailableError(
            service_name="AWS S3 Storage",
            message=f"Could not download object from S3: {redact_secrets(str(exc), settings)}",
        ) from exc
