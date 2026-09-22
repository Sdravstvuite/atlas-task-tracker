from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.models.project import ProjectMode, ProjectRole


class StatusOut(BaseModel):
    id: int
    name: str
    order: int
    is_done: bool

    model_config = {"from_attributes": True}


class ProjectCreate(BaseModel):
    key: str
    name: str
    description: str = ""
    mode: ProjectMode = ProjectMode.simple
    client_id: int | None = None


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    mode: ProjectMode | None = None
    is_archived: bool | None = None
    # «-1» снимает заказчика (проект стал внутренним)
    client_id: int | None = None


class ProjectOut(BaseModel):
    id: int
    key: str
    name: str
    description: str
    mode: ProjectMode
    is_archived: bool
    client_id: int | None
    created_at: datetime
    statuses: list[StatusOut]

    model_config = {"from_attributes": True}


class ProjectMemberIn(BaseModel):
    user_id: int
    role: ProjectRole = ProjectRole.member


class ProjectMemberRoleIn(BaseModel):
    role: ProjectRole


class ProjectMemberOut(BaseModel):
    """Участник проекта: системная роль (admin/member) + роль В проекте."""

    id: int
    email: str
    name: str
    role: str
    is_active: bool
    project_role: ProjectRole
