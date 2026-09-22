from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.models.project import ProjectRole
from app.models.vault import AccessPermission, ResourceType


class ResourceCreate(BaseModel):
    type: ResourceType
    name: str
    notes: str = ""
    parent_id: int | None = None


class ResourceOut(BaseModel):
    id: int
    type: ResourceType
    name: str
    notes: str
    parent_id: int | None
    created_at: datetime

    model_config = {"from_attributes": True}


class CredentialCreate(BaseModel):
    label: str
    # секретные поля: произвольный словарь (логин/пароль/токен/ip/ssh/tg-handle...)
    secret: dict


class CredentialUpdate(BaseModel):
    """Частичное обновление секрета: метка и/или payload (payload перешифровывается)."""

    label: str | None = None
    secret: dict | None = None


class CredentialMeta(BaseModel):
    """Метаданные секрета БЕЗ раскрытия payload."""

    id: int
    resource_id: int
    label: str
    created_at: datetime

    model_config = {"from_attributes": True}


class CredentialReveal(CredentialMeta):
    """Раскрытый секрет — только при праве доступа read/manage (или админ)."""

    secret: dict


class AccessGrantIn(BaseModel):
    user_id: int
    permission: AccessPermission = AccessPermission.read


class AccessGrantOut(BaseModel):
    id: int
    resource_id: int
    user_id: int
    permission: AccessPermission

    model_config = {"from_attributes": True}


class RoleGrantIn(BaseModel):
    """Доступ не человеку, а роли в проекте. role=None — всем участникам проекта."""

    project_id: int
    role: ProjectRole | None = None
    permission: AccessPermission = AccessPermission.read


class RoleGrantOut(BaseModel):
    id: int
    resource_id: int
    project_id: int
    role: ProjectRole | None
    permission: AccessPermission

    model_config = {"from_attributes": True}


class ProjectLinkIn(BaseModel):
    project_id: int
