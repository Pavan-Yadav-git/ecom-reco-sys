"""Initial normalized schema for ecom-reco-sys (21 tables + pgvector support).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-27
"""
from __future__ import annotations

from alembic import op
from sqlalchemy import text

from app import models  # noqa: F401
from app.db.base import Base

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        bind.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
