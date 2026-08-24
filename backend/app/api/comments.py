from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import AuthPrincipal, require_auth
from app.models.comment import Comment
from app.schemas.comment import CommentCreate, CommentOut
from app.schemas.task import UserRef
from app.services import comments as comments_svc
from app.services import tasks as tasks_svc

router = APIRouter(tags=["comments"])


def _out(c: Comment) -> CommentOut:
    return CommentOut(
        id=c.id,
        body=c.body,
        author=UserRef.model_validate(c.author) if c.author else None,
        created_at=c.created_at,
    )


@router.get("/tasks/{ref}/comments", response_model=list[CommentOut])
def list_comments(
    ref: str, _: AuthPrincipal = Depends(require_auth), db: Session = Depends(get_db)
) -> list[CommentOut]:
    task = tasks_svc.resolve_task(db, ref)
    return [_out(c) for c in comments_svc.list_comments(db, task.id)]


@router.post("/tasks/{ref}/comments", response_model=CommentOut, status_code=201)
def add_comment(
    ref: str,
    data: CommentCreate,
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> CommentOut:
    task = tasks_svc.resolve_task(db, ref)
    return _out(comments_svc.create_comment(db, task, principal.user, data.body))


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(
    comment_id: int,
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> None:
    c = db.get(Comment, comment_id)
    if c is None:
        return
    if c.author_id != principal.user.id and not principal.user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Можно удалять только свои комментарии")
    comments_svc.delete_comment(db, comment_id)
