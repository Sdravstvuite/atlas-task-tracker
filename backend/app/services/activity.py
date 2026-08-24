from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.activity import Activity, ActivityKind


def log(db: Session, task_id: int, actor_id: int | None, kind: ActivityKind, detail: str = "") -> None:
    db.add(Activity(task_id=task_id, actor_id=actor_id, kind=kind, detail=detail[:500]))


def list_activity(db: Session, task_id: int, limit: int = 100) -> list[Activity]:
    return list(
        db.scalars(
            select(Activity)
            .where(Activity.task_id == task_id)
            .order_by(Activity.created_at.desc(), Activity.id.desc())
            .limit(limit)
        )
    )
