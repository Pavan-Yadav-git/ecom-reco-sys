from __future__ import annotations

import json
from typing import Any, List, Optional

from sqlalchemy import JSON, Text
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.types import TypeDecorator

try:
    from pgvector.sqlalchemy import Vector as PgVector

    HAS_PGVECTOR = True
except Exception:  # pragma: no cover
    PgVector = None
    HAS_PGVECTOR = False


class Base(DeclarativeBase):
    pass


class EmbeddingVector(TypeDecorator):
    """Cross-dialect 384-d vector type.

    Uses native `pgvector.sqlalchemy.Vector(dim)` on PostgreSQL and stores
    a compact JSON float array on SQLite so local tests run cleanly with
    zero external services.
    """

    impl = Text
    cache_ok = True

    def __init__(self, dim: int = 384) -> None:
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "postgresql" and HAS_PGVECTOR and PgVector is not None:
            return dialect.type_descriptor(PgVector(self.dim))
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value: Optional[List[float]], dialect: Any) -> Any:
        if value is None:
            return None
        vec = [float(x) for x in value]
        if dialect.name == "postgresql" and HAS_PGVECTOR and PgVector is not None:
            return vec
        return vec

    def process_result_value(self, value: Any, dialect: Any) -> Optional[List[float]]:
        if value is None:
            return None
        if isinstance(value, str):
            return [float(x) for x in json.loads(value)]
        return [float(x) for x in value]
