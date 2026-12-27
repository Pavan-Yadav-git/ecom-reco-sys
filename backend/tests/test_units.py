from __future__ import annotations

from app.embeddings.service import _deterministic_fallback_embed, embedding_service
from app.services.cache_service import CacheService


def test_embedding_fallback_normalization():
    vecs = _deterministic_fallback_embed(
        ["wireless noise cancelling headphones", "espresso pour over kettle"], dim=384
    )
    assert vecs.shape == (2, 384)
    # Unit L2 norms
    norms = (vecs ** 2).sum(axis=1) ** 0.5
    assert abs(float(norms[0]) - 1.0) < 1e-4
    assert abs(float(norms[1]) - 1.0) < 1e-4
    # Identical texts have cosine similarity 1.0
    v_same = _deterministic_fallback_embed(["wireless noise cancelling headphones"], dim=384)[0]
    assert abs(float(vecs[0] @ v_same) - 1.0) < 1e-4
    assert float(vecs[0] @ vecs[1]) < 0.8


def test_cache_service_fail_open():
    svc = CacheService()
    assert svc.get_json("missing-key") is None
    assert svc.set_json("missing-key", {"ok": True}, ttl_seconds=60) is False
    assert svc.delete_pattern("reco:*") == 0


def test_embedding_service_reports_fallback_honestly():
    embedding_service.encode_texts(["test product title"])
    info = embedding_service.info
    assert info["dimension"] == 384
    assert info["is_fallback"] is True
    assert info["status"] == "fallback_ready"
