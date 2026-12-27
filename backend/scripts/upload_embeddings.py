"""Generate precomputed product embeddings locally and/or upload them to Supabase pgvector.

Why this script exists:
Render Free has 512 MB RAM, which is too small to run PyTorch + sentence-transformers
during web serving. Run this script on your laptop (with requirements-ml.txt installed)
to compute real 384-d `sentence-transformers/all-MiniLM-L6-v2` embeddings and push them
into Supabase PostgreSQL (`product_embeddings`).

Examples:
  # 1) Generate locally and upload straight to Supabase:
  DATABASE_URL="postgresql://..." EMBEDDING_INFERENCE_ENABLED=true EMBEDDING_DOWNLOAD_ENABLED=true \
      python scripts/upload_embeddings.py

  # 2) Generate locally and save a JSONL backup file:
  EMBEDDING_INFERENCE_ENABLED=true EMBEDDING_DOWNLOAD_ENABLED=true \
      python scripts/upload_embeddings.py --export ../data/processed/embeddings.jsonl

  # 3) Upload an existing JSONL file without loading PyTorch:
  DATABASE_URL="postgresql://..." \
      python scripts/upload_embeddings.py --upload-file ../data/processed/embeddings.jsonl
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy.orm import joinedload

from app.core.config import settings
from app.db.session import SessionLocal
from app.embeddings.service import build_product_text, compute_content_hash, embedding_service
from app.models.analytics import ModelRegistry
from app.models.catalog import Product, ProductEmbedding
from app.models.user import utcnow


def export_embeddings(out_path: Path, force: bool = False) -> int:
    db = SessionLocal()
    try:
        embedding_service._ensure_loaded()
        info = embedding_service.info
        if info["status"] == "precomputed_only":
            raise RuntimeError(
                "Inference is disabled. Set EMBEDDING_INFERENCE_ENABLED=true "
                "and EMBEDDING_DOWNLOAD_ENABLED=true (with requirements-ml.txt installed)."
            )
        products = (
            db.query(Product)
            .options(joinedload(Product.category), joinedload(Product.brand))
            .order_by(Product.id.asc())
            .all()
        )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        batch_size = max(1, settings.embedding_batch_size)
        written = 0
        with out_path.open("w", encoding="utf-8") as fh:
            for start in range(0, len(products), batch_size):
                batch = products[start : start + batch_size]
                texts = [build_product_text(p) for p in batch]
                vectors = embedding_service.encode_texts(texts)
                for product, text, vec in zip(batch, texts, vectors):
                    record: Dict[str, Any] = {
                        "sku": product.sku,
                        "embedding": [round(float(x), 7) for x in vec.tolist()],
                        "model_name": info["active_model"],
                        "model_version": info["version"],
                        "dimension": int(len(vec)),
                        "content_hash": compute_content_hash(
                            text, info["active_model"], info["version"]
                        ),
                        "is_fallback": bool(info["is_fallback"]),
                    }
                    fh.write(json.dumps(record) + "\n")
                    written += 1
        print(
            f"Exported {written} embeddings to {out_path} "
            f"(model={info['active_model']}, is_fallback={info['is_fallback']})"
        )
        return written
    finally:
        db.close()


def upload_from_file(in_path: Path, batch_size: int = 50, dry_run: bool = False) -> Dict[str, int]:
    if not in_path.exists():
        raise FileNotFoundError(f"Embedding file not found: {in_path}")

    db = SessionLocal()
    try:
        sku_to_product: Dict[str, Product] = {
            p.sku: p
            for p in db.query(Product).options(joinedload(Product.embedding)).all()
        }
        stats = {"inserted": 0, "updated": 0, "skipped_missing_sku": 0, "skipped_unchanged": 0}
        pending = 0
        latest_model: Dict[str, Any] = {}

        with in_path.open("r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, start=1):
                raw = line.strip()
                if not raw:
                    continue
                rec = json.loads(raw)
                sku = rec["sku"]
                vec: List[float] = rec["embedding"]
                if len(vec) != settings.embedding_dimension:
                    raise ValueError(
                        f"Line {line_no} ({sku}): expected dim {settings.embedding_dimension}, got {len(vec)}"
                    )
                prod = sku_to_product.get(sku)
                if prod is None:
                    stats["skipped_missing_sku"] += 1
                    continue

                latest_model = {
                    "model_name": rec["model_name"],
                    "model_version": rec.get("model_version", "1.0.0"),
                    "dimension": len(vec),
                    "is_fallback": bool(rec.get("is_fallback", False)),
                }

                if (
                    prod.embedding is not None
                    and prod.embedding.content_hash == rec["content_hash"]
                    and prod.embedding.model_name == rec["model_name"]
                ):
                    stats["skipped_unchanged"] += 1
                    continue

                if dry_run:
                    if prod.embedding is None:
                        stats["inserted"] += 1
                    else:
                        stats["updated"] += 1
                    continue

                if prod.embedding is None:
                    db.add(
                        ProductEmbedding(
                            product_id=prod.id,
                            embedding=vec,
                            model_name=rec["model_name"],
                            model_version=rec.get("model_version", "1.0.0"),
                            dimension=len(vec),
                            content_hash=rec["content_hash"],
                            is_fallback=bool(rec.get("is_fallback", False)),
                        )
                    )
                    stats["inserted"] += 1
                else:
                    prod.embedding.embedding = vec
                    prod.embedding.model_name = rec["model_name"]
                    prod.embedding.model_version = rec.get("model_version", "1.0.0")
                    prod.embedding.dimension = len(vec)
                    prod.embedding.content_hash = rec["content_hash"]
                    prod.embedding.is_fallback = bool(rec.get("is_fallback", False))
                    stats["updated"] += 1

                pending += 1
                if pending >= batch_size:
                    db.commit()
                    pending = 0

        if not dry_run:
            db.commit()
            if latest_model and (stats["inserted"] + stats["updated"] > 0):
                entry = (
                    db.query(ModelRegistry)
                    .filter(ModelRegistry.name == latest_model["model_name"])
                    .first()
                )
                now = utcnow()
                if entry is None:
                    db.add(
                        ModelRegistry(
                            name=latest_model["model_name"],
                            version=latest_model["model_version"],
                            model_type="embedding",
                            dimension=latest_model["dimension"],
                            status="precomputed_uploaded",
                            is_active=True,
                            is_fallback=latest_model["is_fallback"],
                            last_embedding_update=now,
                            notes="Uploaded from local precomputation script.",
                        )
                    )
                else:
                    entry.status = "precomputed_uploaded"
                    entry.is_fallback = latest_model["is_fallback"]
                    entry.last_embedding_update = now
                db.commit()

        print(f"Upload summary (dry_run={dry_run}): {json.dumps(stats)}")
        return stats
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate precomputed product embeddings locally and/or upload to Supabase pgvector."
    )
    parser.add_argument("--export", type=Path, help="Export generated embeddings to JSONL file.")
    parser.add_argument("--upload-file", type=Path, help="Upload embeddings from an existing JSONL file.")
    parser.add_argument("--batch-size", type=int, default=50)
    parser.add_argument("--force", action="store_true", help="Recompute/overwrite existing vectors.")
    parser.add_argument("--dry-run", action="store_true", help="Validate upload without writing to DB.")
    args = parser.parse_args()

    if args.upload_file:
        upload_from_file(args.upload_file, batch_size=args.batch_size, dry_run=args.dry_run)
        return

    if args.export:
        export_embeddings(args.export, force=args.force)
        return

    # Default: compute in-place and upsert into configured DATABASE_URL.
    db = SessionLocal()
    try:
        res = embedding_service.generate_for_products(db, force=args.force)
        print(json.dumps(res, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
