from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.milestone import Milestone
from app.models.project import Status
from app.models.task import Task
from app.schemas.milestone import MilestoneCreate, MilestoneOut, MilestoneUpdate


def list_milestones(db: Session, project_id: int) -> list[Milestone]:
    return list(
        db.scalars(
            select(Milestone).where(Milestone.project_id == project_id).order_by(Milestone.order, Milestone.id)
        )
    )


def resolve_by_name(db: Session, project_id: int, name: str) -> Milestone | None:
    return db.scalar(
        select(Milestone).where(
            Milestone.project_id == project_id, func.lower(Milestone.name) == name.strip().lower()
        )
    )


def get_milestone(db: Session, milestone_id: int) -> Milestone:
    m = db.get(Milestone, milestone_id)
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Веха не найдена")
    return m


def create_milestone(db: Session, project_id: int, data: MilestoneCreate) -> Milestone:
    mx = db.scalar(select(func.max(Milestone.order)).where(Milestone.project_id == project_id)) or 0
    m = Milestone(
        project_id=project_id, name=data.name, description=data.description,
        due_date=data.due_date, order=mx + 1,
    )
    db.add(m)
    db.flush()
    return m


def update_milestone(db: Session, milestone_id: int, data: MilestoneUpdate) -> Milestone:
    m = get_milestone(db, milestone_id)
    fields = data.model_fields_set
    if "name" in fields and data.name is not None:
        m.name = data.name
    if "description" in fields and data.description is not None:
        m.description = data.description
    if "due_date" in fields:
        m.due_date = data.due_date
    if "is_closed" in fields and data.is_closed is not None:
        m.is_closed = data.is_closed
    db.flush()
    return m


def delete_milestone(db: Session, milestone_id: int) -> None:
    m = db.get(Milestone, milestone_id)
    if m:
        db.delete(m)
        db.flush()


def _progress(db: Session, milestone_id: int) -> tuple[int, int, float, float]:
    total_tasks = db.scalar(
        select(func.count()).select_from(Task).where(Task.milestone_id == milestone_id)
    ) or 0
    done_tasks = (
        db.scalar(
            select(func.count())
            .select_from(Task)
            .join(Status, Task.status_id == Status.id)
            .where(Task.milestone_id == milestone_id, Status.is_done.is_(True))
        )
        or 0
    )
    total_points = db.scalar(
        select(func.coalesce(func.sum(Task.estimate), 0.0)).where(Task.milestone_id == milestone_id)
    ) or 0.0
    done_points = (
        db.scalar(
            select(func.coalesce(func.sum(Task.estimate), 0.0))
            .select_from(Task)
            .join(Status, Task.status_id == Status.id)
            .where(Task.milestone_id == milestone_id, Status.is_done.is_(True))
        )
        or 0.0
    )
    return total_tasks, done_tasks, float(total_points), float(done_points)


def build_out(db: Session, m: Milestone) -> MilestoneOut:
    total_tasks, done_tasks, total_points, done_points = _progress(db, m.id)
    return MilestoneOut(
        id=m.id, project_id=m.project_id, name=m.name, description=m.description,
        due_date=m.due_date, is_closed=m.is_closed, created_at=m.created_at,
        total_tasks=total_tasks, done_tasks=done_tasks,
        total_points=total_points, done_points=done_points,
    )
