"""Роутеры документации (/docs). Сессия или API-токен; «скрыто от ИИ» фильтруется
только в MCP-слое (через services.docs.ai_safe_body), REST отдаёт всё по правам."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status as http_status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import AuthPrincipal, require_auth
from app.schemas.doc import DocCreate, DocFull, DocOut, DocSearchHit, DocUpdate
from app.services import docs as docs_svc

router = APIRouter(prefix="/docs", tags=["docs"])


def _full(db: Session, doc) -> DocFull:
    return DocFull(
        id=doc.id,
        project_id=doc.project_id,
        parent_id=doc.parent_id,
        title=doc.title,
        hidden_from_ai=doc.hidden_from_ai,
        updated_at=doc.updated_at,
        body=doc.body,
        links=docs_svc.links_of(db, doc),
    )


@router.get("", response_model=list[DocOut])
def list_docs(
    project_id: int | None = None,
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> list[DocOut]:
    return [DocOut.model_validate(d) for d in docs_svc.list_docs(db, principal, project_id)]


@router.get("/search", response_model=list[DocSearchHit])
def search(
    q: str,
    project_id: int | None = None,
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> list[DocSearchHit]:
    return [DocSearchHit.model_validate(r) for r in docs_svc.search_docs(db, principal, q, project_id)]


@router.post("", response_model=DocFull, status_code=201)
def create_doc(
    data: DocCreate,
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> DocFull:
    if data.project_id is not None:
        # право на создание — членство в проекте (или админ)
        from app.models.project import ProjectMember

        if not principal.can_write_all_tasks:
            member = db.scalar(
                select(ProjectMember).where(  # noqa: F821
                    ProjectMember.project_id == data.project_id,
                    ProjectMember.user_id == principal.user.id,
                )
            )
            if member is None:
                raise HTTPException(http_status.HTTP_403_FORBIDDEN, "Нет доступа к проекту")
    doc = docs_svc.create_doc(db, principal, data)
    docs_svc.update_fts(db, doc)
    db.commit()
    return _full(db, doc)


@router.get("/{doc_id}", response_model=DocFull)
def get_doc(
    doc_id: int,
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> DocFull:
    return _full(db, docs_svc.get_doc(db, principal, doc_id))


@router.patch("/{doc_id}", response_model=DocFull)
def update_doc(
    doc_id: int,
    data: DocUpdate,
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> DocFull:
    doc = docs_svc.update_doc(db, principal, doc_id, data)
    db.commit()
    return _full(db, doc)


@router.delete("/{doc_id}", status_code=204)
def delete_doc(
    doc_id: int,
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> None:
    docs_svc.delete_doc(db, principal, doc_id)
