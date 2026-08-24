from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel

from app.models.task import Priority, TaskType


class UserRef(BaseModel):
    id: int
    name: str

    model_config = {"from_attributes": True}


class LabelRef(BaseModel):
    id: int
    name: str
    color: str

    model_config = {"from_attributes": True}


class MilestoneRef(BaseModel):
    id: int
    name: str

    model_config = {"from_attributes": True}


class TaskCreate(BaseModel):
    project_id: int
    title: str
    description: str = ""
    type: TaskType = TaskType.task
    parent: str | None = None  # ref или id родителя (эпика/задачи)
    status_id: int | None = None  # по умолчанию — первая колонка проекта
    assignee_id: int | None = None
    priority: Priority = Priority.medium
    start_date: date | None = None
    due_date: date | None = None
    milestone_id: int | None = None
    estimate: float | None = None
    label_ids: list[int] | None = None


class TaskUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    type: TaskType | None = None
    parent: str | None = None  # "" или None не трогают; спец-значение "-" снимает родителя
    priority: Priority | None = None
    start_date: date | None = None
    due_date: date | None = None
    milestone_id: int | None = None
    estimate: float | None = None
    assignee_id: int | None = None  # см. права: personal может ставить только себя
    label_ids: list[int] | None = None


class TaskMove(BaseModel):
    status_id: int
    position: float | None = None


class StatusRef(BaseModel):
    id: int
    name: str
    is_done: bool

    model_config = {"from_attributes": True}


class TaskOut(BaseModel):
    id: int
    ref: str  # ATL-42
    project_id: int
    project_key: str
    number: int
    title: str
    description: str
    type: TaskType
    parent: str | None  # ref родителя
    children: list[str]  # refs прямых детей
    progress: int | None  # % завершённых прямых детей (для задач с детьми)
    status: StatusRef
    assignee: UserRef | None
    reporter: UserRef | None
    priority: Priority
    start_date: date | None
    due_date: date | None
    milestone: MilestoneRef | None
    estimate: float | None
    position: float
    labels: list[LabelRef]
    blocks: list[str]  # refs задач, которые блокирует эта
    blocked_by: list[str]  # refs задач, блокирующих эту
    relations: list["RelationRef"]
    mentioned_in_docs: list[str] = []  # названия документов, где есть [[task:REF]]
    created_at: datetime
    updated_at: datetime


class RelationRef(BaseModel):
    type: str  # relates | duplicates
    ref: str
    label: str


class DependencyIn(BaseModel):
    blocker: str  # ref или id блокирующей задачи
    blocked: str  # ref или id блокируемой задачи


class RelationIn(BaseModel):
    from_ref: str
    to_ref: str
    type: str = "relates"  # relates | duplicates


class LabelCreate(BaseModel):
    name: str
    color: str = "#4f7cff"


class LabelOut(LabelRef):
    project_id: int


class ActivityOut(BaseModel):
    id: int
    kind: str
    detail: str
    actor: UserRef | None
    created_at: datetime

    model_config = {"from_attributes": True}


class AttachmentOut(BaseModel):
    id: int
    filename: str
    content_type: str
    size: int
    created_at: datetime

    model_config = {"from_attributes": True}


TaskOut.model_rebuild()
