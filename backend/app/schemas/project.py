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


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    mode: ProjectMode | None = None
    is_archived: bool | None = None


class ProjectOut(BaseModel):
    id: int
    key: str
    name: str
    description: str
    mode: ProjectMode
    is_archived: bool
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
