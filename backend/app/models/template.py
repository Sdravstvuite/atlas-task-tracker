"""Шаблоны проектов: «прилетело ТЗ → развернули проект за минуту».

Тело шаблона (body) хранится одним JSON-документом, а не разложено по таблицам:
шаблон всегда читается и правится целиком (редактор в UI отдаёт весь документ),
поэтому отдельные таблицы дали бы только лишний CRUD. Структуру валидирует
pydantic-схема TemplateBody, так что «схема» у JSON всё-таки есть.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.project import ProjectMode


class ProjectTemplate(Base):
    __tablename__ = "project_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    # slug для ссылок из MCP/сида: "website", "landing", ...
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(String(2000), default="")
    # режим создаваемого проекта (simple по умолчанию — simple-first)
    mode: Mapped[ProjectMode] = mapped_column(
        String(16), default=ProjectMode.simple.value, server_default="simple"
    )
    # {"statuses": [...], "tasks": [...], "resources": [...]} — см. schemas/template.py
    body: Mapped[dict] = mapped_column(JSON, default=dict)
    # встроенный шаблон из поставки: его можно править и отключать, но нельзя удалить,
    # чтобы «сброс к заводскому» всегда был доступен
    is_builtin: Mapped[bool] = mapped_column(default=False)
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
