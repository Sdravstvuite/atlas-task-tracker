from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.notification import Notification, NotificationKind


def notify(
    db: Session,
    user_id: int,
    kind: NotificationKind,
    text: str,
    task_id: int | None = None,
    actor_id: int | None = None,
) -> None:
    """Создать уведомление. Себе не шлём (actor == получатель)."""
    if actor_id is not None and actor_id == user_id:
        return
    db.add(
        Notification(user_id=user_id, kind=kind, text=text[:500], task_id=task_id, actor_id=actor_id)
    )


def list_for(db: Session, user_id: int, limit: int = 50) -> list[Notification]:
    return list(
        db.scalars(
            select(Notification)
            .where(Notification.user_id == user_id)
            .order_by(Notification.is_read, Notification.created_at.desc(), Notification.id.desc())
            .limit(limit)
        )
    )


def unread_count(db: Session, user_id: int) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user_id, Notification.is_read.is_(False))
        )
        or 0
    )


def mark_read(db: Session, user_id: int, notification_id: int) -> None:
    db.execute(
        update(Notification)
        .where(Notification.id == notification_id, Notification.user_id == user_id)
        .values(is_read=True)
    )


def mark_all_read(db: Session, user_id: int) -> None:
    db.execute(
        update(Notification).where(Notification.user_id == user_id).values(is_read=True)
    )
