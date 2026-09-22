from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class ProjectMode(str, enum.Enum):
    simple = "simple"  # основной режим: минимум фич, без жаргона
    pro = "pro"  # продвинутый: вехи, оценки, зависимости, эпики, Гант и т.д.


class ProjectRole(str, enum.Enum):
    """Роль человека В КОНКРЕТНОМ проекте (не системная роль admin/member).

    Нужна для двух вещей: шаблон проекта раздаёт задачи по ролям
    («дизайн → designer»), и Vault выдаёт доступы по ролям
    («админка сайта → всем developer этого проекта»).
    """

    manager = "manager"  # менеджер: общение с клиентом, договор, сроки
    designer = "designer"
    developer = "developer"
    content = "content"  # наполнение контентом
    member = "member"  # участник без специализации (по умолчанию)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(16), unique=True, index=True)  # напр. ATL
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(String(2000), default="")
    mode: Mapped[ProjectMode] = mapped_column(
        Enum(ProjectMode, name="project_mode", native_enum=False, length=16),
        default=ProjectMode.simple,
        server_default="simple",
    )
    # заказчик проекта; None — внутренний проект студии
    client_id: Mapped[int | None] = mapped_column(
        ForeignKey("clients.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # завершённый/замороженный проект: прячется из списков, данные остаются
    is_archived: Mapped[bool] = mapped_column(default=False, server_default="false")
    # счётчик номеров задач в проекте (ATL-1, ATL-2, ...)
    task_seq: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    statuses: Mapped[list["Status"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="Status.order"
    )
    members: Mapped[list["ProjectMember"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class ProjectMember(Base):
    __tablename__ = "project_members"
    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_project_member"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[ProjectRole] = mapped_column(
        Enum(ProjectRole, name="project_role", native_enum=False, length=16),
        default=ProjectRole.member,
        server_default="member",
    )

    project: Mapped["Project"] = relationship(back_populates="members")


class Status(Base):
    """Колонка доски проекта (todo / in_progress / blocked / done ...)."""

    __tablename__ = "statuses"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_status_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(64))
    order: Mapped[int] = mapped_column(Integer, default=0)
    # is_done помечает терминальную колонку (для аналитики/фильтров)
    is_done: Mapped[bool] = mapped_column(default=False)

    project: Mapped["Project"] = relationship(back_populates="statuses")
