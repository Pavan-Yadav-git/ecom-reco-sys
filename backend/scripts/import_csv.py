"""CLI wrapper for CSV product ingestion."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db.session import SessionLocal
from app.embeddings.service import embedding_service
from app.services.ingestion_service import import_products_csv


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python scripts/import_csv.py <path-to-products.csv>")
        sys.exit(1)
    csv_path = Path(sys.argv[1])
    db = SessionLocal()
    try:
        report = import_products_csv(db, csv_path)
        embed_res = embedding_service.generate_for_products(db)
        print(json.dumps({"import": report, "embeddings": embed_res}, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
