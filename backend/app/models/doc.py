"""Документация (знания) — markdown-документы с деревом, FTS и «скрыто от ИИ».

Хранится в PostgreSQL (не отдельная БД): дерево через parent_id, полнотекстовый
поиск через tsvector (конфиг simple — корректно работает с кириллицей),
семантический поиск позже — pgvector в той же таблице.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class Doc(Base):
    """Markdown-документ. project_id NULL → глобальный (личный) документ.

    hidden_from_ai=True → документ целиком невидим для MCP-слоя.
    Фрагменты внутри текста скрываются блоками :::ai-hide ... ::: (см. сервис).
    """

    __tablename__ = "docs"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True
    )
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("docs.id", ondelete="CASCADE"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(500))
    body: Mapped[str] = mapped_column(Text, default="")
    hidden_from_ai: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    parent: Mapped["Doc | None"] = relationship(remote_side=[id])
    links: Mapped[list["DocLink"]] = relationship(
        back_populates="doc", cascade="all, delete-orphan"
    )


class DocLink(Base):
    """Отметка на другой сущности: задача (KEY-N), ресурс Vault, другой документ."""

    __tablename__ = "doc_links"
    __table_args__ = (Index("ix_doc_links_doc", "doc_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    doc_id: Mapped[int] = mapped_column(ForeignKey("docs.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(16))  # task | resource | doc
    target: Mapped[str] = mapped_column(String(255))  # 'ATL-42' / resource name|id / doc ref

    doc: Mapped["Doc"] = relationship(back_populates="links")


# Полнотекстовый индекс создаётся идемпотентно в app.initdb (tsvector + GIN),
# т.к. SQLAlchemy create_all генерируемые колонки не делает.
DOCS_FTS_DDL = [
    "ALTER TABLE docs ADD COLUMN IF NOT EXISTS fts tsvector",
    "CREATE INDEX IF NOT EXISTS ix_docs_fts ON docs USING GIN (fts)",
]
