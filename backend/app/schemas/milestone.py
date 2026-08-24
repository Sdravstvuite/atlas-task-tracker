from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel


class MilestoneCreate(BaseModel):
    name: str
    description: str = ""
    due_date: date | None = None


class MilestoneUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    due_date: date | None = None
    is_closed: bool | None = None


class MilestoneOut(BaseModel):
    id: int
    project_id: int
    name: str
    description: str
    due_date: date | None
    is_closed: bool
    created_at: datetime
    # прогресс
    total_tasks: int
    done_tasks: int
    total_points: float
    done_points: float
