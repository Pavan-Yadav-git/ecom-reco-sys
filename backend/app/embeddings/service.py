from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models.analytics import ModelRegistry
from app.models.catalog import Product, ProductEmbedding
from app.models.user import utcnow
from app.monitoring.metrics import record_embedding

logger = logging.getLogger("ecom_reco_sys.embeddings")

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def build_product_text(product: Product) -> str:
    """Build deterministic semantic text from product metadata."""
    parts = [
        f"Title: {product.title}",
        f"Category: {product.category.name}" if product.category else "",
        f"Brand: {product.brand.name}" if product.brand else "",
        f"Description: {product.description}",
    ]
    if product.tags:
        parts.append("Tags: " + ", ".join(str(t) for t in product.tags))
    if product.attributes:
        attr_text = ", ".join(f"{k}: {v}" for k, v in sorted(product.attributes.items()))
        parts.append(f"Attributes: {attr_text}")
    return " | ".join(p for p in parts if p)


def compute_content_hash(text: str, model_name: str, model_version: str) -> str:
    payload = f"{model_name}:{model_version}:{text}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _deterministic_fallback_embed(texts: Sequence[str], dim: int = 384) -> np.ndarray:
    """Deterministic signed-feature-hashing vectorizer with L2 normalization.

    Used ONLY when sentence-transformers or Hugging Face weights cannot be loaded.
    Explicitly flagged as `is_fallback=True` across health, registry, and API outputs.
    """
    vectors = np.zeros((len(texts), dim), dtype=np.float32)
    for row_idx, text in enumerate(texts):
        tokens = _TOKEN_RE.findall(text.lower())
        if not tokens:
            continue
        features: List[Tuple[str, float]] = [(tok, 1.0) for tok in tokens]
        # Character trigrams help match partial words and plurals
        for tok in tokens:
            if len(tok) >= 4:
                for i in range(len(tok) - 2):
                    features.append((f"#{tok[i:i+3]}#", 0.45))
        # Word bigrams capture short phrases (e.g. "noise cancelling", "running shoes")
        for i in range(len(tokens) - 1):
            features.append((f"{tokens[i]}_{tokens[i+1]}", 0.75))

        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vectors[row_idx, idx] += sign * weight

        norm = float(np.linalg.norm(vectors[row_idx]))
        if norm > 0.0:
            vectors[row_idx] /= norm
    return vectors


class EmbeddingService:
    """Lazy singleton embedding generator for sentence-transformers/all-MiniLM-L6-v2.

    - Pretrained inference only (no fine-tuning, no LLM).
    - Loaded at most once per worker process on first demand.
    - Falls back transparently to deterministic 384-d hashed vectors if unavailable.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model: Optional[Any] = None
        self._initialized: bool = False
        self._is_fallback: bool = False
        self._active_model_name: str = settings.embedding_model_name
        self._active_version: str = settings.embedding_model_version
        self._load_time_ms: Optional[float] = None
        self._status: str = "uninitialized"
        self._error: Optional[str] = None

    def _ensure_loaded(self) -> None:
        if self._initialized:
            return
        with self._lock:
            if self._initialized:
                return
            t0 = time.perf_counter()
            loaded = False
            if settings.embedding_download_enabled:
                try:
                    from sentence_transformers import SentenceTransformer

                    self._model = SentenceTransformer(
                        settings.embedding_model_name,
                        device=settings.embedding_device,
                        cache_folder=settings.embedding_cache_dir,
                    )
                    self._active_model_name = settings.embedding_model_name
                    self._active_version = settings.embedding_model_version
                    self._is_fallback = False
                    self._status = "ready"
                    loaded = True
                except Exception as exc:
                    self._error = str(exc)
                    logger.warning(
                        "Could not load %s (%s). Evaluating fallback mode.",
                        settings.embedding_model_name,
                        exc,
                    )
            else:
                self._error = "Model download disabled via EMBEDDING_DOWNLOAD_ENABLED=false"

            if not loaded:
                if settings.embedding_allow_fallback:
                    self._model = None
                    self._is_fallback = True
                    self._active_model_name = "deterministic-hash-vectorizer-fallback"
                    self._active_version = "1.0.0"
                    self._status = "fallback_ready"
                else:
                    self._status = "unavailable"
            self._load_time_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            self._initialized = True

    def reset_for_tests(self) -> None:
        with self._lock:
            self._model = None
            self._initialized = False
            self._is_fallback = False
            self._status = "uninitialized"
            self._error = None
            self._load_time_ms = None

    @property
    def info(self) -> Dict[str, Any]:
        return {
            "configured_model": settings.embedding_model_name,
            "active_model": self._active_model_name,
            "version": self._active_version,
            "dimension": settings.embedding_dimension,
            "device": settings.embedding_device,
            "status": self._status,
            "is_fallback": self._is_fallback,
            "load_time_ms": self._load_time_ms,
            "error": self._error,
        }

    def encode_texts(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, settings.embedding_dimension), dtype=np.float32)
        self._ensure_loaded()
        t0 = time.perf_counter()
        if self._model is not None and not self._is_fallback:
            vecs = self._model.encode(
                list(texts),
                batch_size=settings.embedding_batch_size,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            arr = np.asarray(vecs, dtype=np.float32)
        elif self._is_fallback:
            arr = _deterministic_fallback_embed(texts, dim=settings.embedding_dimension)
        else:
            raise RuntimeError("Embedding model is unavailable and fallback is disabled")
        record_embedding(time.perf_counter() - t0)
        return arr

    def encode_query(self, query: str) -> Optional[np.ndarray]:
        try:
            arr = self.encode_texts([query])
            return arr[0] if len(arr) > 0 else None
        except Exception as exc:
            logger.warning("Query embedding failed: %s", exc)
            return None

    def sync_registry(self, db: Session, updated_embeddings: bool = False) -> ModelRegistry:
        entry = (
            db.query(ModelRegistry)
            .filter(ModelRegistry.name == settings.embedding_model_name)
            .first()
        )
        now = utcnow()
        if entry is None:
            entry = ModelRegistry(
                name=settings.embedding_model_name,
                version=settings.embedding_model_version,
                model_type="embedding",
                dimension=settings.embedding_dimension,
                status=self._status,
                is_active=True,
                is_fallback=self._is_fallback,
                load_time_ms=self._load_time_ms,
                metadata_json=self.info,
                notes=(
                    "Pretrained sentence-transformers model (no fine-tuning, no LLM). "
                    "When offline/unavailable, deterministic 384-d feature hashing fallback is active."
                ),
                last_embedding_update=now if updated_embeddings else None,
            )
            db.add(entry)
        else:
            entry.status = self._status
            entry.is_fallback = self._is_fallback
            entry.load_time_ms = self._load_time_ms
            entry.metadata_json = self.info
            if updated_embeddings:
                entry.last_embedding_update = now
        db.commit()
        db.refresh(entry)
        return entry

    def generate_for_products(
        self,
        db: Session,
        product_ids: Optional[Sequence[int]] = None,
        force: bool = False,
    ) -> Dict[str, Any]:
        """Generate or refresh embeddings in batches; skips unchanged content hashes."""
        self._ensure_loaded()
        query = db.query(Product).options(
            joinedload(Product.category),
            joinedload(Product.brand),
            joinedload(Product.embedding),
        )
        if product_ids:
            query = query.filter(Product.id.in_(list(product_ids)))
        products = query.all()

        to_embed: List[Tuple[Product, str, str]] = []
        skipped = 0
        for p in products:
            text = build_product_text(p)
            chash = compute_content_hash(text, self._active_model_name, self._active_version)
            if (
                not force
                and p.embedding is not None
                and p.embedding.content_hash == chash
                and p.embedding.model_name == self._active_model_name
            ):
                skipped += 1
                continue
            to_embed.append((p, text, chash))

        generated = 0
        batch_size = max(1, settings.embedding_batch_size)
        for start in range(0, len(to_embed), batch_size):
            batch = to_embed[start : start + batch_size]
            vectors = self.encode_texts([t for _, t, _ in batch])
            for (product, _, chash), vec in zip(batch, vectors):
                vec_list = [float(x) for x in vec.tolist()]
                if product.embedding is None:
                    emb = ProductEmbedding(
                        product_id=product.id,
                        embedding=vec_list,
                        model_name=self._active_model_name,
                        model_version=self._active_version,
                        dimension=len(vec_list),
                        content_hash=chash,
                        is_fallback=self._is_fallback,
                    )
                    db.add(emb)
                else:
                    product.embedding.embedding = vec_list
                    product.embedding.model_name = self._active_model_name
                    product.embedding.model_version = self._active_version
                    product.embedding.dimension = len(vec_list)
                    product.embedding.content_hash = chash
                    product.embedding.is_fallback = self._is_fallback
                generated += 1
            db.commit()

        self.sync_registry(db, updated_embeddings=generated > 0)
        return {
            "total_products": len(products),
            "generated": generated,
            "skipped": skipped,
            "model_info": self.info,
        }


embedding_service = EmbeddingService()
