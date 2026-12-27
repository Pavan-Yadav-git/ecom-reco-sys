from __future__ import annotations

import threading
import time
from collections import defaultdict
from typing import Any, Dict

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

# Prometheus instruments
HTTP_REQUESTS_TOTAL = Counter(
    "ecom_reco_http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
)
HTTP_REQUEST_LATENCY = Histogram(
    "ecom_reco_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)
RECO_REQUESTS_TOTAL = Counter(
    "ecom_reco_requests_total",
    "Total recommendation requests",
    ["strategy", "status"],
)
RECO_LATENCY = Histogram(
    "ecom_reco_duration_seconds",
    "Recommendation generation latency in seconds",
    ["strategy"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0),
)
CACHE_EVENTS_TOTAL = Counter(
    "ecom_reco_cache_events_total",
    "Redis cache events",
    ["outcome"],
)
SEARCH_REQUESTS_TOTAL = Counter(
    "ecom_reco_search_requests_total",
    "Total search requests",
    ["mode"],
)
EMBEDDING_LATENCY = Histogram(
    "ecom_reco_embedding_duration_seconds",
    "Embedding generation latency in seconds",
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)


class AppMetricsStore:
    """Thread-safe in-process metrics mirror for the Admin monitoring UI."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.started_at = time.time()
        self.http_total = 0
        self.http_errors = 0
        self.http_latency_sum = 0.0
        self.reco_total = 0
        self.reco_failures = 0
        self.reco_latency_sum = 0.0
        self.reco_by_strategy: Dict[str, int] = defaultdict(int)
        self.cache_hits = 0
        self.cache_misses = 0
        self.cache_fallbacks = 0
        self.search_total = 0
        self.embedding_runs = 0
        self.embedding_latency_sum = 0.0
        self.db_query_count = 0
        self.db_query_latency_sum = 0.0

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            cache_ops = self.cache_hits + self.cache_misses
            hit_rate = round(self.cache_hits / cache_ops, 4) if cache_ops > 0 else 0.0
            error_rate = round(self.http_errors / self.http_total, 4) if self.http_total > 0 else 0.0
            avg_http_ms = (
                round((self.http_latency_sum / self.http_total) * 1000.0, 2)
                if self.http_total > 0
                else 0.0
            )
            avg_reco_ms = (
                round((self.reco_latency_sum / self.reco_total) * 1000.0, 2)
                if self.reco_total > 0
                else 0.0
            )
            avg_embed_ms = (
                round((self.embedding_latency_sum / self.embedding_runs) * 1000.0, 2)
                if self.embedding_runs > 0
                else 0.0
            )
            return {
                "uptime_seconds": round(time.time() - self.started_at, 1),
                "http_requests_total": self.http_total,
                "http_errors_total": self.http_errors,
                "error_rate": error_rate,
                "avg_api_latency_ms": avg_http_ms,
                "recommendation_requests_total": self.reco_total,
                "recommendation_failures_total": self.reco_failures,
                "avg_recommendation_latency_ms": avg_reco_ms,
                "recommendation_by_strategy": dict(self.reco_by_strategy),
                "cache_hits": self.cache_hits,
                "cache_misses": self.cache_misses,
                "cache_fallbacks": self.cache_fallbacks,
                "cache_hit_rate": hit_rate,
                "search_requests_total": self.search_total,
                "embedding_runs": self.embedding_runs,
                "avg_embedding_latency_ms": avg_embed_ms,
            }


metrics_store = AppMetricsStore()


def _normalize_path(path: str) -> str:
    parts = [p for p in path.split("/") if p]
    normalized = []
    for part in parts:
        if part.isdigit() or (len(part) >= 32 and "-" in part):
            normalized.append("{id}")
        else:
            normalized.append(part)
    return "/" + "/".join(normalized)


def record_http_request(method: str, path: str, status_code: int, latency_seconds: float) -> None:
    norm = _normalize_path(path)
    HTTP_REQUESTS_TOTAL.labels(method=method, path=norm, status=str(status_code)).inc()
    HTTP_REQUEST_LATENCY.labels(method=method, path=norm).observe(latency_seconds)
    with metrics_store._lock:
        metrics_store.http_total += 1
        metrics_store.http_latency_sum += latency_seconds
        if status_code >= 500:
            metrics_store.http_errors += 1


def record_recommendation(strategy: str, latency_seconds: float, success: bool = True) -> None:
    status = "success" if success else "failure"
    RECO_REQUESTS_TOTAL.labels(strategy=strategy, status=status).inc()
    RECO_LATENCY.labels(strategy=strategy).observe(latency_seconds)
    with metrics_store._lock:
        metrics_store.reco_total += 1
        metrics_store.reco_latency_sum += latency_seconds
        metrics_store.reco_by_strategy[strategy] += 1
        if not success:
            metrics_store.reco_failures += 1


def record_cache_event(outcome: str) -> None:
    CACHE_EVENTS_TOTAL.labels(outcome=outcome).inc()
    with metrics_store._lock:
        if outcome == "hit":
            metrics_store.cache_hits += 1
        elif outcome == "miss":
            metrics_store.cache_misses += 1
        elif outcome == "fallback":
            metrics_store.cache_fallbacks += 1


def record_search(mode: str) -> None:
    SEARCH_REQUESTS_TOTAL.labels(mode=mode).inc()
    with metrics_store._lock:
        metrics_store.search_total += 1


def record_embedding(latency_seconds: float) -> None:
    EMBEDDING_LATENCY.observe(latency_seconds)
    with metrics_store._lock:
        metrics_store.embedding_runs += 1
        metrics_store.embedding_latency_sum += latency_seconds


def prometheus_payload() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
