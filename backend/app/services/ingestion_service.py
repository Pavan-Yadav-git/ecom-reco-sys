from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any, Dict, List, Set

from sqlalchemy.orm import Session

from app.models.catalog import Brand, Category, Product, ProductImage


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "item"


def import_products_csv(db: Session, csv_path: Path, batch_size: int = 100) -> Dict[str, Any]:
    """Validate, normalize, deduplicate, and batch-insert products from CSV."""
    report: Dict[str, Any] = {
        "inserted": 0,
        "updated": 0,
        "skipped_duplicates": 0,
        "invalid_records": [],
    }
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV not found: {csv_path}")

    existing_cats = {c.slug: c for c in db.query(Category).all()}
    existing_brands = {b.slug: b for b in db.query(Brand).all()}
    seen_skus: Set[str] = set()

    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)

    for idx, row in enumerate(rows, start=2):
        sku = (row.get("sku") or "").strip()
        title = (row.get("title") or "").strip()
        if not sku or not title:
            report["invalid_records"].append({"row": idx, "reason": "Missing sku or title"})
            continue
        if sku in seen_skus:
            report["skipped_duplicates"] += 1
            continue
        seen_skus.add(sku)

        try:
            price = float(row.get("price") or 0)
            if price <= 0:
                raise ValueError("price must be > 0")
            discount = max(0.0, min(90.0, float(row.get("discount_percent") or 0)))
            rating = max(0.0, min(5.0, float(row.get("rating") or 0)))
            review_count = max(0, int(float(row.get("review_count") or 0)))
            stock = max(0, int(float(row.get("stock_quantity") or 0)))
        except ValueError as exc:
            report["invalid_records"].append({"row": idx, "sku": sku, "reason": str(exc)})
            continue

        cat_name = (row.get("category") or "General").strip()
        cat_slug = slugify(cat_name)
        if cat_slug not in existing_cats:
            cat = Category(name=cat_name, slug=cat_slug, description=f"{cat_name} catalog items")
            db.add(cat)
            db.flush()
            existing_cats[cat_slug] = cat

        brand_name = (row.get("brand") or "Generic").strip()
        brand_slug = slugify(brand_name)
        if brand_slug not in existing_brands:
            brand = Brand(name=brand_name, slug=brand_slug, description=f"{brand_name} products")
            db.add(brand)
            db.flush()
            existing_brands[brand_slug] = brand

        tags = [t.strip() for t in (row.get("tags") or "").split(",") if t.strip()]
        prod = db.query(Product).filter(Product.sku == sku).first()
        if prod is None:
            prod = Product(
                sku=sku,
                slug=f"{slugify(title)}-{sku.lower()}",
                title=title,
                description=(row.get("description") or title).strip(),
                price=round(price, 2),
                discount_percent=round(discount, 2),
                rating=round(rating, 2),
                review_count=review_count,
                stock_quantity=stock,
                category_id=existing_cats[cat_slug].id,
                brand_id=existing_brands[brand_slug].id,
                tags=tags,
                attributes={},
                is_active=True,
            )
            db.add(prod)
            db.flush()
            img_url = (row.get("image_url") or "").strip()
            if img_url:
                db.add(
                    ProductImage(
                        product_id=prod.id,
                        image_url=img_url,
                        alt_text=title,
                        is_primary=True,
                        sort_order=0,
                    )
                )
            report["inserted"] += 1
        else:
            prod.title = title
            prod.price = round(price, 2)
            prod.discount_percent = round(discount, 2)
            prod.stock_quantity = stock
            report["updated"] += 1

        if (report["inserted"] + report["updated"]) % batch_size == 0:
            db.commit()

    db.commit()
    return report
