from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import AuthPrincipal, require_auth
from app.models.task import RelationType
from app.schemas.task import (
    ActivityOut,
    AttachmentOut,
    DependencyIn,
    RelationIn,
    TaskCreate,
    TaskMove,
    TaskOut,
    TaskUpdate,
)
from app.schemas.auth import UserOut
from app.services import activity as activity_svc
from app.services import attachments as attachments_svc
from app.services import tasks as tasks_svc
from app.services.serialize import build_task_out

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=list[TaskOut])
def list_tasks(
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
    project_id: int | None = None,
    assignee_id: int | None = None,
    status_id: int | None = None,
    text: str | None = None,
    updated_since: datetime | None = None,
    only_open: bool = False,
    limit: int = Query(100, le=500),
    offset: int = 0,
) -> list[TaskOut]:
    tasks = tasks_svc.list_tasks(
        db,
        principal,
        project_id=project_id,
        assignee_id=assignee_id,
        status_id=status_id,
        text=text,
        updated_since=updated_since,
        only_open=only_open,
        limit=limit,
        offset=offset,
    )
    return [build_task_out(db, t) for t in tasks]


@router.post("", response_model=TaskOut, status_code=201)
def create_task(
    data: TaskCreate,
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> TaskOut:
    return build_task_out(db, tasks_svc.create_task(db, principal, data))


@router.get("/{ref}", response_model=TaskOut)
def get_task(
    ref: str, _: AuthPrincipal = Depends(require_auth), db: Session = Depends(get_db)
) -> TaskOut:
    return build_task_out(db, tasks_svc.resolve_task(db, ref))


@router.patch("/{ref}", response_model=TaskOut)
def update_task(
    ref: str,
    data: TaskUpdate,
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> TaskOut:
    return build_task_out(db, tasks_svc.update_task(db, principal, ref, data))


@router.delete("/{ref}", status_code=204)
def delete_task(
    ref: str,
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> None:
    tasks_svc.delete_task(db, principal, ref)


@router.post("/{ref}/move", response_model=TaskOut)
def move_task(
    ref: str,
    data: TaskMove,
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> TaskOut:
    return build_task_out(db, tasks_svc.move_task(db, principal, ref, data.status_id, data.position))


@router.post("/dependencies", status_code=204)
def add_dependency(
    data: DependencyIn,
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> None:
    tasks_svc.add_dependency(db, principal, data.blocker, data.blocked)


@router.delete("/dependencies", status_code=204)
def remove_dependency(
    data: DependencyIn,
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> None:
    tasks_svc.remove_dependency(db, principal, data.blocker, data.blocked)


# --- Связи relates/duplicates ----------------------------------------------
@router.post("/relations", status_code=204)
def add_relation(
    data: RelationIn,
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> None:
    tasks_svc.add_relation(db, principal, data.from_ref, data.to_ref, RelationType(data.type))


@router.delete("/relations", status_code=204)
def remove_relation(
    data: RelationIn,
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> None:
    tasks_svc.remove_relation(db, principal, data.from_ref, data.to_ref, RelationType(data.type))


# --- Активность -------------------------------------------------------------
@router.get("/{ref}/activity", response_model=list[ActivityOut])
def task_activity(
    ref: str, _: AuthPrincipal = Depends(require_auth), db: Session = Depends(get_db)
) -> list[ActivityOut]:
    task = tasks_svc.resolve_task(db, ref)
    out: list[ActivityOut] = []
    for a in activity_svc.list_activity(db, task.id):
        actor = UserOut.model_validate(a.actor) if a.actor else None
        out.append(
            ActivityOut(
                id=a.id,
                kind=a.kind.value,
                detail=a.detail,
                actor={"id": actor.id, "name": actor.name} if actor else None,
                created_at=a.created_at,
            )
        )
    return out


# --- Вложения ---------------------------------------------------------------
@router.get("/{ref}/attachments", response_model=list[AttachmentOut])
def list_attachments(
    ref: str, _: AuthPrincipal = Depends(require_auth), db: Session = Depends(get_db)
) -> list[AttachmentOut]:
    task = tasks_svc.resolve_task(db, ref)
    return [AttachmentOut.model_validate(a) for a in attachments_svc.list_attachments(db, task.id)]


@router.post("/{ref}/attachments", response_model=AttachmentOut, status_code=201)
async def upload_attachment(
    ref: str,
    file: UploadFile = File(...),
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> AttachmentOut:
    task = tasks_svc.resolve_task(db, ref)
    tasks_svc.assert_can_write(principal, task)
    data = await file.read()
    att = attachments_svc.save_attachment(
        db, task.id, principal.user.id, file.filename or "file", file.content_type or "", data
    )
    return AttachmentOut.model_validate(att)
