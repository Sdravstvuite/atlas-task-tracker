"""Сериализация задач: полная (REST) и компактная (MCP, экономия токенов)."""

from __future__ import annotations

from app.models.task import Task
from app.schemas.task import LabelRef, MilestoneRef, RelationRef, StatusRef, TaskOut, UserRef
from app.services import tasks as tasks_svc
from sqlalchemy.orm import Session


def doc_backlinks(db: Session, task_ref: str) -> list[str]:
    """Названия документов, ссылающихся на задачу ([[task:REF]])."""
    from app.models.doc import Doc, DocLink
    from sqlalchemy import select

    link_ids = db.scalars(
        select(DocLink.doc_id).where(DocLink.kind == "task", DocLink.target.ilike(task_ref))
    )
    ids = list(link_ids)
    if not ids:
        return []
    docs = db.scalars(select(Doc).where(Doc.id.in_(ids)))
    return [d.title for d in docs]


def build_task_out(db: Session, task: Task) -> TaskOut:
    blocks, blocked_by = tasks_svc.dependency_refs(db, task)
    parent_ref = tasks_svc.task_ref(task.parent) if task.parent else None
    return TaskOut(
        id=task.id,
        ref=tasks_svc.task_ref(task),
        project_id=task.project_id,
        project_key=task.project.key,
        number=task.number,
        title=task.title,
        description=task.description,
        type=task.type,
        parent=parent_ref,
        children=tasks_svc.children_refs(db, task),
        progress=tasks_svc.progress(db, task),
        status=StatusRef.model_validate(task.status),
        assignee=UserRef.model_validate(task.assignee) if task.assignee else None,
        reporter=UserRef.model_validate(task.reporter) if task.reporter else None,
        priority=task.priority,
        start_date=task.start_date,
        due_date=task.due_date,
        milestone=MilestoneRef.model_validate(task.milestone) if task.milestone else None,
        estimate=task.estimate,
        position=task.position,
        labels=[LabelRef.model_validate(label) for label in task.labels],
        blocks=blocks,
        blocked_by=blocked_by,
        relations=[RelationRef(**r) for r in tasks_svc.relation_refs(db, task)],
        mentioned_in_docs=doc_backlinks(db, tasks_svc.task_ref(task)),
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def compact_lines(db: Session, tasks: list[Task]) -> str:
    """Одна задача = одна строка. Минимум токенов, максимум полезного.

    Формат: REF [status] @assignee P:prio due:DATE blk:N bby:M — Title
    (пустые поля опускаются). Первая строка — легенда.
    """
    if not tasks:
        return "нет задач"
    counts = tasks_svc.dep_counts(db, [t.id for t in tasks])
    lines = ["# REF (type) [status] @assignee P:prio due bl:blocks bb:blocked_by prog:% — title"]
    for t in tasks:
        blocks_n, blocked_n = counts.get(t.id, (0, 0))
        parts = [tasks_svc.task_ref(t)]
        if t.type.value != "task":
            parts.append(f"({t.type.value})")
        parts.append(f"[{t.status.name}]")
        if t.assignee:
            parts.append(f"@{t.assignee.name}")
        parts.append(f"P:{t.priority.value}")
        if t.due_date:
            parts.append(f"due:{t.due_date.isoformat()}")
        if blocks_n:
            parts.append(f"bl:{blocks_n}")
        if blocked_n:
            parts.append(f"bb:{blocked_n}")
        prog = tasks_svc.progress(db, t)
        if prog is not None:
            parts.append(f"prog:{prog}%")
        parts.append(f"— {t.title}")
        lines.append(" ".join(parts))
    return "\n".join(lines)
