"""Run offline chronological evaluation and write a JSON report to ml/evaluation/."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db.session import SessionLocal
from app.recommendation.evaluation import run_offline_evaluation


def main() -> None:
    db = SessionLocal()
    try:
        report = run_offline_evaluation(db, k=10)
        out_dir = ROOT.parent / "ml" / "evaluation"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / "latest_evaluation.json"
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        print(f"\nSaved evaluation report to {out_path}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
