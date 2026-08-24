from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.models.project import ProjectMode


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


class ProjectOut(BaseModel):
    id: int
    key: str
    name: str
    description: str
    mode: ProjectMode
    created_at: datetime
    statuses: list[StatusOut]

    model_config = {"from_attributes": True}


class ProjectMemberIn(BaseModel):
    user_id: int
