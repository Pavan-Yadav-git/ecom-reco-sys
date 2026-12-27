from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from app.core.config import settings

logger = logging.getLogger("ecom_reco_sys.mlflow")


class MLflowTracker:
    """Optional MLflow metadata & evaluation logger.

    Never fabricates training runs. Only records pretrained embedding metadata,
    recommendation configuration snapshots, and real offline evaluation metrics.
    """

    def _get_mlflow(self):
        if not settings.mlflow_enabled:
            return None
        try:
            import mlflow

            mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
            mlflow.set_experiment(settings.mlflow_experiment_name)
            return mlflow
        except Exception as exc:
            logger.warning("MLflow unavailable (%s); continuing without experiment logging", exc)
            return None

    def log_embedding_run(self, model_info: Dict[str, Any], generated: int, skipped: int) -> Optional[str]:
        mlflow = self._get_mlflow()
        if mlflow is None:
            return None
        try:
            with mlflow.start_run(run_name="embedding_index_sync") as run:
                mlflow.set_tag("run_kind", "pretrained_embedding_indexing")
                mlflow.set_tag("training_performed", "false")
                mlflow.log_params(
                    {
                        "configured_model": model_info.get("configured_model"),
                        "active_model": model_info.get("active_model"),
                        "version": model_info.get("version"),
                        "dimension": model_info.get("dimension"),
                        "device": model_info.get("device"),
                        "is_fallback": model_info.get("is_fallback"),
                    }
                )
                mlflow.log_metrics(
                    {
                        "embeddings_generated": float(generated),
                        "embeddings_skipped": float(skipped),
                        "load_time_ms": float(model_info.get("load_time_ms") or 0.0),
                    }
                )
                return run.info.run_id
        except Exception as exc:
            logger.warning("MLflow embedding log failed: %s", exc)
            return None

    def log_evaluation_report(self, report: Dict[str, Any], config_snapshot: Dict[str, Any]) -> Optional[str]:
        mlflow = self._get_mlflow()
        if mlflow is None or report.get("status") != "completed":
            return None
        try:
            with mlflow.start_run(run_name=f"offline_eval_k{report.get('k', 10)}") as run:
                mlflow.set_tag("run_kind", "offline_evaluation")
                mlflow.set_tag("training_performed", "false")
                mlflow.log_params({f"cfg_{k}": v for k, v in config_snapshot.items()})
                mlflow.log_param("k", report.get("k"))
                mlflow.log_param("evaluated_users", report.get("evaluated_users"))
                for strat, metrics in report.get("strategies", {}).items():
                    for metric_name, val in metrics.items():
                        if val is not None:
                            safe_name = f"{strat}_{metric_name}".replace("@", "_at_")
                            mlflow.log_metric(safe_name, float(val))
                return run.info.run_id
        except Exception as exc:
            logger.warning("MLflow evaluation log failed: %s", exc)
            return None


mlflow_tracker = MLflowTracker()
