from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import AuthPrincipal, require_session
from app.models.task import Task
from app.schemas.comment import NotificationOut
from app.schemas.task import UserRef
from app.services import notifications as notif_svc

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationOut])
def list_notifications(
    principal: AuthPrincipal = Depends(require_session), db: Session = Depends(get_db)
) -> list[NotificationOut]:
    out: list[NotificationOut] = []
    for n in notif_svc.list_for(db, principal.user.id):
        ref = None
        if n.task_id:
            t = db.get(Task, n.task_id)
            ref = f"{t.project.key}-{t.number}" if t else None
        out.append(
            NotificationOut(
                id=n.id,
                kind=n.kind.value,
                task_ref=ref,
                actor=UserRef.model_validate(n.actor) if n.actor else None,
                text=n.text,
                is_read=n.is_read,
                created_at=n.created_at,
            )
        )
    return out


@router.get("/unread_count")
def unread_count(
    principal: AuthPrincipal = Depends(require_session), db: Session = Depends(get_db)
) -> dict:
    return {"count": notif_svc.unread_count(db, principal.user.id)}


@router.post("/{notification_id}/read", status_code=204)
def mark_read(
    notification_id: int,
    principal: AuthPrincipal = Depends(require_session),
    db: Session = Depends(get_db),
) -> None:
    notif_svc.mark_read(db, principal.user.id, notification_id)


@router.post("/read_all", status_code=204)
def mark_all_read(
    principal: AuthPrincipal = Depends(require_session), db: Session = Depends(get_db)
) -> None:
    notif_svc.mark_all_read(db, principal.user.id)
