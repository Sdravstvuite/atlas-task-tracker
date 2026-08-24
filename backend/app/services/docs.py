"""Сервис документации: CRUD, дерево, FTS-поиск, права и «скрыто от ИИ».

Права: как у задач — чтение по видимости проектов (глобальные доки — все участники),
запись — участники проекта / админ. MCP-слой обязан пользоваться ai_safe_body():
документы с hidden_from_ai и блоки :::ai-hide ... ::: туда не попадают.
"""

from __future__ import annotations

import re

from fastapi import HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.deps import AuthPrincipal
from app.models.doc import Doc, DocLink
from app.models.project import ProjectMember
from app.schemas.doc import DocCreate, DocUpdate
from app.services.projects import visible_project_ids

# Фрагмент, скрытый от ИИ: :::ai-hide\n...\n:::
AI_HIDE_RE = re.compile(r":::ai-hide\s*\n.*?\n:::", re.DOTALL)
AI_HIDE_OPEN = re.compile(r":::ai-hide[^\n]*\n(?:(?!\n:::).)*$", re.DOTALL)

_AI_HIDE_PLACEHOLDER = "[скрыто от ИИ]"


def strip_ai_hidden(body: str) -> str:
    """Вырезать :::ai-hide-блоки. Незакрытый блок скрывается до конца документа."""
    body = AI_HIDE_RE.sub(_AI_HIDE_PLACEHOLDER, body)
    return AI_HIDE_OPEN.sub(_AI_HIDE_PLACEHOLDER, body)


def ai_safe_body(body: str) -> str:
    """Единая точка фильтрации для MCP. Сюда не должны попадать скрытые документы
    вообще — проверка hidden_from_ai делается на уровне выборки."""
    return strip_ai_hidden(body)


# --- права -------------------------------------------------------------------
def _visible_filter(db: Session, principal: AuthPrincipal):
    visible = visible_project_ids(db, principal)
    if visible is None:
        return None  # всё видно
    return Doc.project_id.in_(visible or {-1}) | Doc.project_id.is_(None)


def assert_can_edit(db: Session, principal: AuthPrincipal, doc: Doc) -> None:
    if principal.can_write_all_tasks:
        return
    if doc.project_id is not None:
        member = db.scalar(
            select(ProjectMember).where(
                ProjectMember.project_id == doc.project_id,
                ProjectMember.user_id == principal.user.id,
            )
        )
        if member is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Нет прав на документы этого проекта")


# --- CRUD --------------------------------------------------------------------
def get_doc(db: Session, principal: AuthPrincipal, doc_id: int) -> Doc:
    doc = db.get(Doc, doc_id)
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Документ не найден")
    flt = _visible_filter(db, principal)
    if flt is not None and not db.scalar(select(Doc.id).where(Doc.id == doc.id, flt)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нет доступа к этому документу")
    return doc


def list_docs(db: Session, principal: AuthPrincipal, project_id: int | None = None) -> list[Doc]:
    stmt = select(Doc).order_by(Doc.title)
    flt = _visible_filter(db, principal)
    if flt is not None:
        stmt = stmt.where(flt)
    if project_id is not None:
        stmt = stmt.where(Doc.project_id == project_id)
    return list(db.scalars(stmt))


def create_doc(db: Session, principal: AuthPrincipal, data: DocCreate) -> Doc:
    if data.parent_id is not None:
        parent = db.get(Doc, data.parent_id)
        if parent is None or (
            data.project_id is not None and parent.project_id != data.project_id
        ):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Родительский документ не найден")
    doc = Doc(
        project_id=data.project_id,
        parent_id=data.parent_id,
        title=data.title,
        body=data.body,
        hidden_from_ai=data.hidden_from_ai,
        created_by=principal.user.id,
    )
    db.add(doc)
    db.flush()
    sync_links(db, doc, data.body)
    db.refresh(doc)
    return doc


def update_doc(db: Session, principal: AuthPrincipal, doc_id: int, data: DocUpdate) -> Doc:
    doc = get_doc(db, principal, doc_id)
    assert_can_edit(db, principal, doc)
    fields = data.model_fields_set
    if "parent_id" in fields and data.parent_id != doc.parent_id:
        if data.parent_id == doc.id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Документ не может быть своим родителем")
        if data.parent_id is not None:
            parent = db.get(Doc, data.parent_id)
            if parent is None or parent.project_id != doc.project_id:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Родитель в другом проекте")
            # цикл: новый предок не должен быть потомком
            cur = parent.parent_id
            while cur is not None:
                if cur == doc.id:
                    raise HTTPException(status.HTTP_400_BAD_REQUEST, "Перемещение создаёт цикл")
                cur = db.scalar(select(Doc.parent_id).where(Doc.id == cur))
        doc.parent_id = data.parent_id
    if "title" in fields and data.title is not None:
        doc.title = data.title
    if "body" in fields and data.body is not None:
        doc.body = data.body
        sync_links(db, doc, data.body)
    if "hidden_from_ai" in fields and data.hidden_from_ai is not None:
        doc.hidden_from_ai = data.hidden_from_ai
    db.flush()
    update_fts(db, doc)
    db.refresh(doc)
    return doc


def delete_doc(db: Session, principal: AuthPrincipal, doc_id: int) -> None:
    doc = get_doc(db, principal, doc_id)
    assert_can_edit(db, principal, doc)
    db.delete(doc)
    db.flush()


# --- ссылки ([[ATL-42]], [[vault:name]]) --------------------------------------
_LINK_RE = re.compile(r"\[\[(task|vault|doc):([^\]]+)\]\]", re.IGNORECASE)


def sync_links(db: Session, doc: Doc, body: str) -> None:
    """Пересобрать DocLink из тела документа."""
    doc.links.clear()
    seen: set[tuple[str, str]] = set()
    for m in _LINK_RE.finditer(body or ""):
        key = (m.group(1).lower(), m.group(2).strip())
        if key in seen:
            continue
        seen.add(key)
        db.add(DocLink(doc_id=doc.id, kind=key[0], target=key[1]))
    db.flush()


def links_of(db: Session, doc: Doc) -> list[dict]:
    return [{"kind": l.kind, "target": l.target} for l in sorted(doc.links, key=lambda x: x.id)]


def backlinks_for_task(db: Session, task_ref: str) -> list[str]:
    rows = db.scalars(select(DocLink).where(DocLink.kind == "task", DocLink.target.ilike(task_ref)))
    ids = [l.doc_id for l in rows]
    if not ids:
        return []
    docs = db.scalars(select(Doc).where(Doc.id.in_(ids)))
    return [d.title for d in docs]


# --- FTS ----------------------------------------------------------------------
def update_fts(db: Session, doc: Doc) -> None:
    """Обновить tsvector. Конфиг 'simple' корректен для кириллицы/латиницы."""
    if db.bind.dialect.name != "postgresql":
        return
    hidden = "" if doc.hidden_from_ai else strip_ai_hidden(doc.body)
    db.execute(
        text(
            "UPDATE docs SET fts = to_tsvector('simple', coalesce(:t,'') || ' ' || coalesce(:b,'')) "
            "WHERE id = :id"
        ),
        {"t": doc.title, "b": hidden, "id": doc.id},
    )


def search_docs(
    db: Session, principal: AuthPrincipal, query: str, project_id: int | None = None, limit: int = 20
) -> list[dict]:
    """FTS-поиск; скрытые от ИИ документы исключены из индексации (fts пустой),
    но для людей ищем по title ILIKE тоже (fts может быть ещё не построен)."""
    flt = _visible_filter(db, principal)
    results: list[dict] = []

    if db.bind.dialect.name == "postgresql" and query.strip():
        tsq = " & ".join(w for w in query.split() if w)[:200]
        stmt = text(
            """
            SELECT id, title, project_id,
                   ts_headline('simple', coalesce(title,'') || ' ' || coalesce(body,''),
                               to_tsquery('simple', :q),
                               'StartSel=<<,StopSel=>>,MaxFragments=2,MaxWords=20,MinWords=6') AS snippet,
                   ts_rank(fts, to_tsquery('simple', :q)) AS rank
            FROM docs
            WHERE fts @@ to_tsquery('simple', :q)
            ORDER BY rank DESC
            LIMIT :lim
            """
        ).bindparams(q=tsq, lim=limit)
        rows = db.execute(stmt).all()
        for r in rows:
            d = db.get(Doc, r.id)
            if d is None:
                continue
            flt_ok = True if flt is None else bool(db.scalar(select(Doc.id).where(Doc.id == d.id, flt)))
            if not flt_ok:
                continue
            if project_id is not None and d.project_id != project_id:
                continue
            snippet = strip_ai_hidden(r.snippet.replace("<<", "").replace(">>", ""))
            results.append({"id": d.id, "title": d.title, "project_id": d.project_id, "snippet": snippet})
        return results

    # SQLite (тесты): LIKE без регистрозависимости (sqlite lower() не знает кириллицу,
    # поэтому ищем подстрокой в Python — объёмы тестовые)
    results = []
    stmt = select(Doc)
    if flt is not None:
        stmt = stmt.where(flt)
    if project_id is not None:
        stmt = stmt.where(Doc.project_id == project_id)
    q_low = query.lower()
    for d in db.scalars(stmt):
        if q_low in d.title.lower() or q_low in (d.body or "").lower():
            idx = max(d.body.lower().find(q_low) - 60, 0)
            snip = d.body[idx : idx + 160].replace(":::ai-hide", "")
            results.append({"id": d.id, "title": d.title, "project_id": d.project_id, "snippet": snip})
    return results
