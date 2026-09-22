from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.project import ProjectRole


class ResourceType(str, enum.Enum):
    server = "server"
    domain = "domain"
    hosting_account = "hosting_account"
    person = "person"
    service = "service"
    other = "other"


class AccessPermission(str, enum.Enum):
    read = "read"
    manage = "manage"


class Resource(Base):
    """Единица модуля доступов: сервер, домен, хостинг-аккаунт, человек и т.д.

    Иерархия через parent_id: хостинг-аккаунт -> серверы; человек -> его ТГ-аккаунты.
    Метаданные (name, notes) не секретны; секреты живут в Credential (зашифрованы).
    """

    __tablename__ = "resources"

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[ResourceType] = mapped_column(Enum(ResourceType, name="resource_type"))
    name: Mapped[str] = mapped_column(String(255), index=True)
    notes: Mapped[str] = mapped_column(String(2000), default="")
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("resources.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    parent: Mapped["Resource | None"] = relationship(remote_side=[id])
    credentials: Mapped[list["Credential"]] = relationship(
        back_populates="resource", cascade="all, delete-orphan"
    )
    access_grants: Mapped[list["ResourceAccess"]] = relationship(
        back_populates="resource", cascade="all, delete-orphan"
    )


class Credential(Base):
    """Секретная часть ресурса. encrypted_payload зашифрован envelope-шифрованием."""

    __tablename__ = "credentials"

    id: Mapped[int] = mapped_column(primary_key=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("resources.id", ondelete="CASCADE"), index=True
    )
    label: Mapped[str] = mapped_column(String(255))
    # JSON envelope-токен (см. app.core.crypto). НИКОГДА не отдаётся в task-домен/MCP.
    encrypted_payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    resource: Mapped["Resource"] = relationship(back_populates="credentials")


class ProjectResource(Base):
    """Связь проекта с ресурсом Vault (общий сервер/домен для нескольких проектов)."""

    __tablename__ = "project_resources"
    __table_args__ = (
        UniqueConstraint("project_id", "resource_id", name="uq_project_resource"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("resources.id", ondelete="CASCADE"), index=True
    )


class ResourceRoleAccess(Base):
    """Грант доступа НЕ человеку, а роли в проекте.

    Позволяет не раздавать гранты вручную каждому: «админка сайта видна всем
    developer проекта SITE-42». role=None означает «любой участник проекта».
    Работает вместе с персональными грантами (ResourceAccess): доступ есть,
    если сработал хотя бы один из них.
    """

    __tablename__ = "resource_role_access"
    __table_args__ = (
        UniqueConstraint("resource_id", "project_id", "role", name="uq_resource_role_access"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("resources.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    # NULL = все участники проекта, независимо от роли
    role: Mapped[ProjectRole | None] = mapped_column(
        Enum(ProjectRole, name="project_role", native_enum=False, length=16), nullable=True
    )
    permission: Mapped[AccessPermission] = mapped_column(
        Enum(AccessPermission, name="access_permission"), default=AccessPermission.read
    )


class ResourceAccess(Base):
    """Грант доступа пользователя к ресурсу (выдаёт админ). Админы видят всё без грантов."""

    __tablename__ = "resource_access"
    __table_args__ = (
        UniqueConstraint("resource_id", "user_id", name="uq_resource_access"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("resources.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    permission: Mapped[AccessPermission] = mapped_column(
        Enum(AccessPermission, name="access_permission"), default=AccessPermission.read
    )

    resource: Mapped["Resource"] = relationship(back_populates="access_grants")
