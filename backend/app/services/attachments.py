from __future__ import annotations

import os
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.activity import ActivityKind
from app.models.attachment import Attachment
from app.services import activity as activity_svc


def _storage_dir() -> str:
    os.makedirs(settings.attachments_dir, exist_ok=True)
    return settings.attachments_dir


def list_attachments(db: Session, task_id: int) -> list[Attachment]:
    return list(
        db.scalars(
            select(Attachment).where(Attachment.task_id == task_id).order_by(Attachment.id.desc())
        )
    )


def save_attachment(
    db: Session, task_id: int, actor_id: int | None, filename: str, content_type: str, data: bytes
) -> Attachment:
    if len(data) > settings.max_attachment_mb * 1024 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Файл слишком большой")
    key = uuid.uuid4().hex
    path = os.path.join(_storage_dir(), key)
    with open(path, "wb") as f:
        f.write(data)
    att = Attachment(
        task_id=task_id,
        filename=filename[:500],
        content_type=content_type or "application/octet-stream",
        size=len(data),
        storage_key=key,
        uploaded_by=actor_id,
    )
    db.add(att)
    activity_svc.log(db, task_id, actor_id, ActivityKind.attachment, filename[:200])
    db.flush()
    return att


def get_attachment(db: Session, attachment_id: int) -> tuple[Attachment, str]:
    att = db.get(Attachment, attachment_id)
    if att is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Файл не найден")
    path = os.path.join(_storage_dir(), att.storage_key)
    if not os.path.exists(path):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Файл отсутствует в хранилище")
    return att, path


def delete_attachment(db: Session, attachment_id: int) -> None:
    att = db.get(Attachment, attachment_id)
    if att is None:
        return
    path = os.path.join(_storage_dir(), att.storage_key)
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        pass
    db.delete(att)
    db.flush()
