"""Схемы шаблонов проектов.

Тело шаблона — вложенный документ; pydantic здесь одновременно и валидатор
JSON-колонки, и контракт редактора шаблонов в UI.
В строках name/title поддерживаются подстановки {project} и {key}.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field

from app.models.project import ProjectMode, ProjectRole
from app.models.task import Priority, TaskType
from app.models.vault import AccessPermission, ResourceType


class TemplateStatus(BaseModel):
    name: str
    is_done: bool = False


class TemplateTask(BaseModel):
    title: str
    description: str = ""
    # кому достанется задача: роль в проекте (конкретный человек подставляется при
    # создании проекта из состава участников)
    role: ProjectRole | None = None
    status: str | None = None  # имя колонки; None → первая
    priority: Priority = Priority.medium
    type: TaskType = TaskType.task
    # сроки задаются смещением в днях от даты старта проекта
    start_offset_days: int | None = None
    due_offset_days: int | None = None
    estimate: float | None = None
    children: list["TemplateTask"] = Field(default_factory=list)


class TemplateResource(BaseModel):
    """Заготовка («пустая полка») в модуле доступов: логины вписывают позже."""

    type: ResourceType = ResourceType.other
    name: str
    notes: str = ""
    # каким ролям проекта открыть доступ; пустой список = всем участникам проекта
    roles: list[ProjectRole] = Field(default_factory=list)
    permission: AccessPermission = AccessPermission.read


class TemplateBody(BaseModel):
    statuses: list[TemplateStatus] = Field(default_factory=list)
    tasks: list[TemplateTask] = Field(default_factory=list)
    resources: list[TemplateResource] = Field(default_factory=list)


class TemplateCreate(BaseModel):
    slug: str
    name: str
    description: str = ""
    mode: ProjectMode = ProjectMode.simple
    body: TemplateBody = Field(default_factory=TemplateBody)


class TemplateUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    mode: ProjectMode | None = None
    body: TemplateBody | None = None


class TemplateOut(BaseModel):
    id: int
    slug: str
    name: str
    description: str
    mode: ProjectMode
    body: TemplateBody
    is_builtin: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class MemberRoleIn(BaseModel):
    user_id: int
    role: ProjectRole = ProjectRole.member


class ApplyTemplateIn(BaseModel):
    """Создание проекта по шаблону."""

    key: str
    name: str
    description: str = ""
    mode: ProjectMode | None = None  # None → режим из шаблона
    start_date: date | None = None  # база для смещений сроков; None → сегодня
    members: list[MemberRoleIn] = Field(default_factory=list)
    with_tasks: bool = True
    with_resources: bool = True
    # текст ТЗ: кладётся в проект отдельным документом «Техническое задание»
    brief: str | None = None
    # заказчик: существующий по id либо новый по имени (если такого ещё нет)
    client_id: int | None = None
    client_name: str | None = None


class AppliedResourceOut(BaseModel):
    id: int
    name: str
    type: ResourceType


class ApplyTemplateOut(BaseModel):
    project_id: int
    project_key: str
    client_id: int | None = None
    task_refs: list[str]
    resources: list[AppliedResourceOut]
    brief_doc_id: int | None = None
