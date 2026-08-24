from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.comment import Comment
from app.models.notification import NotificationKind
from app.models.task import Task
from app.models.user import User
from app.services import notifications as notif_svc
from app.services import tasks as tasks_svc

_MENTION_RE = re.compile(r"@([\w.\-]+)", re.UNICODE)


def list_comments(db: Session, task_id: int) -> list[Comment]:
    return list(
        db.scalars(
            select(Comment).where(Comment.task_id == task_id).order_by(Comment.created_at, Comment.id)
        )
    )


def _mentioned_user_ids(db: Session, task: Task, body: str) -> set[int]:
    tokens = {t.casefold() for t in _MENTION_RE.findall(body)}
    if not tokens:
        return set()
    ids: set[int] = set()
    for u in db.scalars(select(User)):
        name = (u.name or "").casefold()
        local = (u.email or "").split("@")[0].casefold()
        if name in tokens or local in tokens or name.replace(" ", "") in tokens:
            ids.add(u.id)
    return ids


def create_comment(db: Session, task: Task, author: User, body: str) -> Comment:
    comment = Comment(task_id=task.id, author_id=author.id, body=body)
    db.add(comment)
    db.flush()

    ref = tasks_svc.task_ref(task)
    snippet = body.strip().replace("\n", " ")[:80]

    # 1) @упоминания
    mentioned = _mentioned_user_ids(db, task, body)
    for uid in mentioned:
        notif_svc.notify(
            db, uid, NotificationKind.mentioned, f"{author.name} упомянул вас в {ref}: {snippet}",
            task_id=task.id, actor_id=author.id,
        )
    # 2) участники задачи (исполнитель/репортёр), если не автор и не уже упомянуты
    for uid in {task.assignee_id, task.reporter_id}:
        if uid and uid != author.id and uid not in mentioned:
            notif_svc.notify(
                db, uid, NotificationKind.commented, f"{author.name} прокомментировал {ref}: {snippet}",
                task_id=task.id, actor_id=author.id,
            )
    db.flush()
    return comment


def delete_comment(db: Session, comment_id: int) -> Comment | None:
    c = db.get(Comment, comment_id)
    if c:
        db.delete(c)
        db.flush()
    return c
