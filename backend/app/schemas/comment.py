from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.schemas.task import UserRef


class CommentCreate(BaseModel):
    body: str


class CommentOut(BaseModel):
    id: int
    body: str
    author: UserRef | None
    created_at: datetime


class NotificationOut(BaseModel):
    id: int
    kind: str
    task_ref: str | None
    actor: UserRef | None
    text: str
    is_read: bool
    created_at: datetime
