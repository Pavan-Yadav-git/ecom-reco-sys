from __future__ import annotations

import json
import logging
from typing import Any, Optional

from app.core.config import settings
from app.monitoring.metrics import record_cache_event

logger = logging.getLogger("ecom_reco_sys.cache")

try:
    import redis

    HAS_REDIS_LIB = True
except Exception:  # pragma: no cover
    redis = None
    HAS_REDIS_LIB = False


class CacheService:
    """Fail-open Redis cache with key versioning, TTL, bypass flag, and fallback."""

    def __init__(self) -> None:
        self._client: Optional[Any] = None
        self._available: bool = False
        self._connect_attempted: bool = False

    def _get_client(self) -> Optional[Any]:
        if not settings.redis_enabled or not HAS_REDIS_LIB or redis is None:
            return None
        if self._client is None and not self._connect_attempted:
            self._connect_attempted = True
            try:
                client = redis.Redis.from_url(
                    settings.redis_url,
                    socket_timeout=0.5,
                    socket_connect_timeout=0.5,
                    decode_responses=True,
                )
                client.ping()
                self._client = client
                self._available = True
                logger.info("Connected to Redis cache")
            except Exception as exc:
                self._client = None
                self._available = False
                logger.warning("Redis unavailable; falling back to direct DB queries: %s", exc)
        return self._client

    def ping(self) -> bool:
        if not settings.redis_enabled or not HAS_REDIS_LIB:
            return False
        client = self._get_client()
        if client is None:
            return False
        try:
            ok = bool(client.ping())
            self._available = ok
            return ok
        except Exception:
            self._available = False
            self._client = None
            self._connect_attempted = False
            return False

    def get_json(self, key: str, bypass: bool = False) -> Optional[Any]:
        if bypass or settings.cache_bypass:
            return None
        client = self._get_client()
        if client is None:
            record_cache_event("fallback")
            return None
        try:
            raw = client.get(f"ecom_reco:{key}")
            if raw is None:
                record_cache_event("miss")
                return None
            record_cache_event("hit")
            return json.loads(raw)
        except Exception as exc:
            logger.debug("Redis GET failed for %s: %s", key, exc)
            self._available = False
            record_cache_event("fallback")
            return None

    def set_json(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> bool:
        if settings.cache_bypass:
            return False
        ttl = settings.cache_ttl_seconds if ttl_seconds is None else ttl_seconds
        if ttl <= 0:
            return False
        client = self._get_client()
        if client is None:
            return False
        try:
            client.setex(f"ecom_reco:{key}", int(ttl), json.dumps(value, default=str))
            return True
        except Exception as exc:
            logger.debug("Redis SET failed for %s: %s", key, exc)
            self._available = False
            return False

    def delete_pattern(self, pattern: str) -> int:
        client = self._get_client()
        if client is None:
            return 0
        try:
            keys = list(client.scan_iter(match=f"ecom_reco:{pattern}", count=100))
            if not keys:
                return 0
            return int(client.delete(*keys))
        except Exception as exc:
            logger.debug("Redis delete_pattern failed for %s: %s", pattern, exc)
            return 0

    def invalidate_catalog(self) -> None:
        self.delete_pattern("products:*")
        self.delete_pattern("reco:*")
        self.delete_pattern("search:*")

    def invalidate_recommendations(self) -> None:
        self.delete_pattern("reco:*")

    @property
    def status(self) -> str:
        if not settings.redis_enabled:
            return "disabled"
        return "connected" if self._available else "unavailable_fallback"


cache_service = CacheService()
