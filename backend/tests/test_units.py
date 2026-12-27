from __future__ import annotations

import json
import sys
from pathlib import Path

from app.core.config import settings
from app.db.session import SessionLocal
from app.embeddings.service import _deterministic_fallback_embed, embedding_service
from app.models.catalog import Product, ProductEmbedding
from app.search.service import search_products
from app.services.cache_service import CacheService
from scripts.upload_embeddings import upload_from_file


def test_embedding_fallback_normalization():
    vecs = _deterministic_fallback_embed(
        ["wireless noise cancelling headphones", "espresso pour over kettle"], dim=384
    )
    assert vecs.shape == (2, 384)
    norms = (vecs ** 2).sum(axis=1) ** 0.5
    assert abs(float(norms[0]) - 1.0) < 1e-4
    assert abs(float(norms[1]) - 1.0) < 1e-4
    v_same = _deterministic_fallback_embed(["wireless noise cancelling headphones"], dim=384)[0]
    assert abs(float(vecs[0] @ v_same) - 1.0) < 1e-4
    assert float(vecs[0] @ vecs[1]) < 0.8


def test_cache_service_fail_open():
    svc = CacheService()
    assert svc.get_json("missing-key") is None
    assert svc.set_json("missing-key", {"ok": True}, ttl_seconds=60) is False
    assert svc.delete_pattern("reco:*") == 0


def test_heavy_ml_libs_not_imported_on_startup():
    assert "torch" not in sys.modules
    assert "sentence_transformers" not in sys.modules


def test_embedding_service_reports_fallback_honestly():
    embedding_service.reset_for_tests()
    embedding_service.encode_texts(["test product title"])
    info = embedding_service.info
    assert info["dimension"] == 384
    assert info["is_fallback"] is True
    assert info["status"] == "fallback_ready"


def test_precomputed_only_mode_skips_inference_and_falls_back_to_keyword(monkeypatch):
    monkeypatch.setattr(settings, "embedding_inference_enabled", False)
    monkeypatch.setattr(settings, "embedding_allow_fallback", False)
    embedding_service.reset_for_tests()

    assert embedding_service.encode_query("wireless headphones") is None
    assert embedding_service.info["status"] == "precomputed_only"

    db = SessionLocal()
    try:
        res = embedding_service.generate_for_products(db)
        assert res["status"] == "skipped_precomputed_only"
        assert res["generated"] == 0

        s = search_products(db, query="headphones", mode="semantic")
        assert s["mode"] == "keyword"
        assert s["fallback_reason"] == "live_inference_disabled"
        assert s["total"] >= 1
    finally:
        db.close()
        embedding_service.reset_for_tests()


def test_query_mismatch_avoids_mixing_fallback_and_minilm_vectors(monkeypatch):
    db = SessionLocal()
    try:
        prod = db.query(Product).first()
        emb = db.query(ProductEmbedding).filter(ProductEmbedding.product_id == prod.id).first()
        orig_model = emb.model_name
        orig_fb = emb.is_fallback

        # Simulate all stored embeddings coming from real MiniLM
        db.query(ProductEmbedding).update(
            {
                ProductEmbedding.model_name: "sentence-transformers/all-MiniLM-L6-v2",
                ProductEmbedding.is_fallback: False,
            }
        )
        db.commit()

        monkeypatch.setattr(settings, "embedding_inference_enabled", False)
        monkeypatch.setattr(settings, "embedding_allow_fallback", True)
        embedding_service.reset_for_tests()

        compatible, reason = embedding_service.is_query_compatible_with_stored(db)
        assert compatible is False
        assert reason is not None and reason.startswith("model_mismatch:")

        # Ensure fallback sync does NOT overwrite real MiniLM stored embeddings
        gen = embedding_service.generate_for_products(db, product_ids=[prod.id], force=False)
        assert gen["generated"] == 0
        assert gen["skipped"] == 1

        # Semantic search cleanly downgrades to keyword search instead of noisy cross-space scores
        s = search_products(db, query="kettle", mode="semantic")
        assert s["mode"] == "keyword"
        assert s["fallback_reason"].startswith("model_mismatch:")
        assert s["total"] >= 1

        # Restore original test rows
        db.query(ProductEmbedding).update(
            {
                ProductEmbedding.model_name: orig_model,
                ProductEmbedding.is_fallback: orig_fb,
            }
        )
        db.commit()
    finally:
        db.close()
        embedding_service.reset_for_tests()


def test_upload_embeddings_dry_run_and_validation(tmp_path: Path):
    db = SessionLocal()
    try:
        prod = db.query(Product).first()
        sku = prod.sku
    finally:
        db.close()

    jsonl = tmp_path / "embs.jsonl"
    rec = {
        "sku": sku,
        "embedding": [0.01] * 384,
        "model_name": "sentence-transformers/all-MiniLM-L6-v2",
        "model_version": "1.0.0",
        "dimension": 384,
        "content_hash": "test-hash-dry-run",
        "is_fallback": False,
    }
    jsonl.write_text(json.dumps(rec) + "\n", encoding="utf-8")

    stats = upload_from_file(jsonl, dry_run=True)
    assert stats["updated"] + stats["inserted"] == 1
