import asyncio
import threading
from typing import Any

from sentence_transformers import SentenceTransformer

from app.core.config import Settings
from app.core.exceptions import IntegrationUnavailableError
from app.core.logging import get_logger
from app.core.security import redact_secrets

logger = get_logger("embeddings")

_model_lock = threading.Lock()
_model_cache: dict[str, Any] = {}


def _load_model_sync(settings: Settings) -> SentenceTransformer:
    model_name = settings.EMBEDDING_MODEL
    if model_name in _model_cache:
        return _model_cache[model_name]

    with _model_lock:
        if model_name in _model_cache:
            return _model_cache[model_name]

        kwargs: dict[str, Any] = {}
        if settings.HF_TOKEN and settings.HF_TOKEN.strip():
            kwargs["token"] = settings.HF_TOKEN.strip()

        model = SentenceTransformer(model_name, **kwargs)
        _model_cache[model_name] = model
        logger.info("embedding_model_loaded", extra={"embedding_model": model_name})
        return model


def _encode_batch_sync(texts: list[str], settings: Settings) -> list[list[float]]:
    model = _load_model_sync(settings)
    raw_vectors = model.encode(
        texts,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    vectors: list[list[float]] = []
    for vec in raw_vectors:
        as_list = [float(x) for x in vec.tolist()]
        if len(as_list) != settings.EMBEDDING_DIMENSION:
            raise IntegrationUnavailableError(
                service_name="Hugging Face Embeddings",
                message=(
                    f"Embedding dimension mismatch: expected {settings.EMBEDDING_DIMENSION}, "
                    f"got {len(as_list)}."
                ),
                setup_hint="Check EMBEDDING_MODEL and EMBEDDING_DIMENSION in .env.",
            )
        vectors.append(as_list)
    return vectors


async def embed_texts(texts: list[str], settings: Settings) -> list[list[float]]:
    """Generate normalized 384-dimensional embeddings for a batch of texts."""
    if not texts:
        return []
    try:
        return await asyncio.to_thread(_encode_batch_sync, texts, settings)
    except IntegrationUnavailableError:
        raise
    except Exception as exc:
        logger.error("embedding_inference_failed")
        raise IntegrationUnavailableError(
            service_name="Hugging Face Embeddings",
            message=f"Embedding inference failed: {redact_secrets(str(exc), settings)}",
            setup_hint="Verify EMBEDDING_MODEL is cached or accessible via Hugging Face Hub.",
        ) from exc


async def embed_query(query: str, settings: Settings) -> list[float]:
    """Generate a normalized 384-dimensional embedding for a single search query."""
    vectors = await embed_texts([query], settings)
    if not vectors:
        raise IntegrationUnavailableError(
            service_name="Hugging Face Embeddings",
            message="Failed to produce query embedding vector.",
        )
    return vectors[0]
