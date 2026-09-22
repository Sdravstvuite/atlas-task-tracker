"""Клиент (заказчик) — тот, для кого делаются сайты.

Намеренно простая карточка, а не CRM: имя компании, контактное лицо и как с ним
связаться. Сделки, суммы и воронки сюда не тянем. Секретное (пароль от почты
клиента, доступы к его хостингу) живёт в Vault, здесь только несекретные контакты.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Client(Base):
    __tablename__ = "clients"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)  # «Пекарня Колосок»
    contact_person: Mapped[str] = mapped_column(String(255), default="")  # «Ирина, директор»
    phone: Mapped[str] = mapped_column(String(64), default="")
    telegram: Mapped[str] = mapped_column(String(64), default="")
    email: Mapped[str] = mapped_column(String(255), default="")
    notes: Mapped[str] = mapped_column(String(4000), default="")
    # бывший клиент: прячется из основного списка, проекты и доступы остаются
    is_archived: Mapped[bool] = mapped_column(default=False, server_default="false")
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
