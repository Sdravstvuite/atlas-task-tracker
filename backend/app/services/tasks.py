"""Сервис задач: CRUD, права (personal/admin), граф зависимостей,
целевой поиск блокирующих задач и компактная сериализация для ИИ.

Правила прав (единые для REST и MCP):
- Чтение: админ/admin-токен — все задачи; иначе — задачи проектов, где юзер участник.
- Запись (create/update/move/assign): админ/admin-токен — любые; personal — только
  задачи, где юзер assignee или reporter; назначить можно только на себя.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException, status as http
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased, joinedload

from app.core.deps import AuthPrincipal
from app.models.activity import ActivityKind
from app.models.project import Project, Status
from app.models.task import Label, RelationType, Task, TaskDependency, TaskRelation
from app.models.notification import NotificationKind
from app.models.user import User
from app.schemas.task import TaskCreate, TaskUpdate
from app.services import activity as activity_svc
from app.services import notifications as notif_svc
from app.services.projects import visible_project_ids


# --- ссылки/резолвинг -------------------------------------------------------
def task_ref(task: Task) -> str:
    return f"{task.project.key}-{task.number}"


def resolve_task(db: Session, ref_or_id: str | int) -> Task:
    """Найти задачу по 'ATL-42' или по числовому id."""
    stmt = select(Task).options(joinedload(Task.project), joinedload(Task.status))
    s = str(ref_or_id).strip()
    if "-" in s and not s.lstrip("-").isdigit():
        key, _, num = s.rpartition("-")
        task = db.scalar(
            stmt.join(Project, Task.project_id == Project.id).where(
                func.upper(Project.key) == key.upper(), Task.number == int(num)
            )
        )
    else:
        task = db.get(Task, int(s))
    if task is None:
        raise HTTPException(http.HTTP_404_NOT_FOUND, f"Задача {ref_or_id} не найдена")
    return task


# --- права ------------------------------------------------------------------
def can_write(principal: AuthPrincipal, task: Task) -> bool:
    if principal.can_write_all_tasks:
        return True
    uid = principal.user.id
    return task.assignee_id == uid or task.reporter_id == uid


def assert_can_write(principal: AuthPrincipal, task: Task) -> None:
    if not can_write(principal, task):
        raise HTTPException(
            http.HTTP_403_FORBIDDEN,
            f"Недостаточно прав для изменения задачи {task_ref(task)} "
            "(personal-токен может менять только свои задачи).",
        )


def assert_can_assign(principal: AuthPrincipal, assignee_id: int | None) -> None:
    if assignee_id is None:
        return
    if not principal.can_write_all_tasks and assignee_id != principal.user.id:
        raise HTTPException(
            http.HTTP_403_FORBIDDEN,
            "personal-токен может назначать задачи только на себя.",
        )


# --- выборки ----------------------------------------------------------------
def list_tasks(
    db: Session,
    principal: AuthPrincipal,
    *,
    project_id: int | None = None,
    assignee_id: int | None = None,
    status_id: int | None = None,
    text: str | None = None,
    updated_since: datetime | None = None,
    only_open: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> list[Task]:
    stmt = (
        select(Task)
        .options(joinedload(Task.project), joinedload(Task.status), joinedload(Task.assignee))
        .join(Status, Task.status_id == Status.id)
        .order_by(Task.project_id, Task.number)
    )
    visible = visible_project_ids(db, principal)
    if visible is not None:
        stmt = stmt.where(Task.project_id.in_(visible or {-1}))
    if project_id is not None:
        stmt = stmt.where(Task.project_id == project_id)
    if assignee_id is not None:
        stmt = stmt.where(Task.assignee_id == assignee_id)
    if status_id is not None:
        stmt = stmt.where(Task.status_id == status_id)
    if only_open:
        stmt = stmt.where(Status.is_done.is_(False))
    if text:
        like = f"%{text}%"
        stmt = stmt.where(or_(Task.title.ilike(like), Task.description.ilike(like)))
    if updated_since is not None:
        stmt = stmt.where(Task.updated_at >= updated_since)
    return list(db.scalars(stmt.limit(limit).offset(offset)))


def resolve_user(db: Session, identifier: str | int) -> User:
    """Найти пользователя по id, email или (частично) имени."""
    s = str(identifier).strip()
    if s.isdigit():
        user = db.get(User, int(s))
        if user:
            return user
    user = db.scalar(select(User).where(User.email == s))
    if user:
        return user
    like = f"%{s}%"
    matches = list(db.scalars(select(User).where(User.name.ilike(like))))
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise HTTPException(http.HTTP_404_NOT_FOUND, f"Пользователь '{identifier}' не найден")
    raise HTTPException(
        http.HTTP_409_CONFLICT,
        f"Неоднозначно: под '{identifier}' подходит несколько пользователей: "
        + ", ".join(f"{u.name} ({u.email})" for u in matches),
    )


def find_my_blocking_tasks(
    db: Session,
    principal: AuthPrincipal,
    colleague: str | int,
    project_id: int | None = None,
) -> list[Task]:
    """Открытые задачи, назначенные МНЕ, которые блокируют открытые задачи коллеги.

    Целевой запрос под сценарий «сделай мои задачи, что скоро помешают Пете» —
    весь граф считается в SQL, ИИ получает минимальный набор.
    """
    colleague_user = resolve_user(db, colleague)

    blocker_status = aliased(Status)
    blocked_task = aliased(Task)
    blocked_status = aliased(Status)

    stmt = (
        select(Task)
        .options(joinedload(Task.project), joinedload(Task.status), joinedload(Task.assignee))
        .distinct()
        .join(TaskDependency, TaskDependency.blocker_task_id == Task.id)
        .join(blocker_status, Task.status_id == blocker_status.id)
        .join(blocked_task, TaskDependency.blocked_task_id == blocked_task.id)
        .join(blocked_status, blocked_task.status_id == blocked_status.id)
        .where(
            Task.assignee_id == principal.user.id,
            blocker_status.is_done.is_(False),
            blocked_task.assignee_id == colleague_user.id,
            blocked_status.is_done.is_(False),
        )
        .order_by(Task.project_id, Task.number)
    )
    if project_id is not None:
        stmt = stmt.where(Task.project_id == project_id)
    return list(db.scalars(stmt))


# --- мутации ----------------------------------------------------------------
def create_task(db: Session, principal: AuthPrincipal, data: TaskCreate) -> Task:
    project = db.get(Project, data.project_id)
    if project is None:
        raise HTTPException(http.HTTP_404_NOT_FOUND, "Проект не найден")

    assignee_id = data.assignee_id
    # personal по умолчанию назначает на себя
    if assignee_id is None and not principal.can_write_all_tasks:
        assignee_id = principal.user.id
    assert_can_assign(principal, assignee_id)

    if data.status_id is not None:
        status_obj = db.get(Status, data.status_id)
        if status_obj is None or status_obj.project_id != project.id:
            raise HTTPException(http.HTTP_400_BAD_REQUEST, "Статус не принадлежит проекту")
    else:
        status_obj = project.statuses[0]

    parent = _resolve_parent(db, project.id, data.parent)

    project.task_seq += 1
    task = Task(
        project_id=project.id,
        number=project.task_seq,
        title=data.title,
        description=data.description,
        type=data.type,
        parent_id=parent.id if parent else None,
        status_id=status_obj.id,
        assignee_id=assignee_id,
        reporter_id=principal.user.id,
        priority=data.priority,
        start_date=data.start_date,
        due_date=data.due_date,
        milestone_id=_valid_milestone(db, project.id, data.milestone_id),
        estimate=data.estimate,
        position=_next_position(db, project.id, status_obj.id),
    )
    db.add(task)
    db.flush()
    if data.label_ids is not None:
        _set_labels(db, task, data.label_ids)
    activity_svc.log(db, task.id, principal.user.id, ActivityKind.created, task.title)
    if assignee_id and assignee_id != principal.user.id:
        notif_svc.notify(
            db, assignee_id, NotificationKind.assigned,
            f"{principal.user.name} назначил вам {task_ref(task)}: {task.title}",
            task_id=task.id, actor_id=principal.user.id,
        )
    db.refresh(task)
    return task


def update_task(db: Session, principal: AuthPrincipal, ref_or_id: str | int, data: TaskUpdate) -> Task:
    task = resolve_task(db, ref_or_id)
    assert_can_write(principal, task)
    actor = principal.user.id
    fields = data.model_fields_set  # какие поля реально переданы (в т.ч. как null → очистка)
    changed: list[str] = []
    if "assignee_id" in fields and data.assignee_id != task.assignee_id:
        assert_can_assign(principal, data.assignee_id)
        task.assignee_id = data.assignee_id
        who = db.get(User, data.assignee_id) if data.assignee_id else None
        activity_svc.log(db, task.id, actor, ActivityKind.assigned, who.name if who else "снят")
        if data.assignee_id and data.assignee_id != actor:
            notif_svc.notify(
                db, data.assignee_id, NotificationKind.assigned,
                f"{principal.user.name} назначил вам {task_ref(task)}: {task.title}",
                task_id=task.id, actor_id=actor,
            )
    if "title" in fields and data.title is not None and data.title != task.title:
        task.title = data.title
        changed.append("заголовок")
    if "description" in fields and data.description is not None and data.description != task.description:
        task.description = data.description
        changed.append("описание")
    if "priority" in fields and data.priority is not None and data.priority != task.priority:
        task.priority = data.priority
        changed.append(f"приоритет→{data.priority.value}")
    if "start_date" in fields and data.start_date != task.start_date:
        task.start_date = data.start_date
        changed.append("начало")
    if "due_date" in fields and data.due_date != task.due_date:
        task.due_date = data.due_date
        changed.append("срок")
    if "milestone_id" in fields and data.milestone_id != task.milestone_id:
        task.milestone_id = _valid_milestone(db, task.project_id, data.milestone_id)
        changed.append("веха")
    if "estimate" in fields and data.estimate != task.estimate:
        task.estimate = data.estimate
        changed.append("оценка")
    if "type" in fields and data.type is not None and data.type != task.type:
        task.type = data.type
        changed.append(f"тип→{data.type.value}")
    if data.parent is not None:
        if data.parent == "-":  # снять родителя
            task.parent_id = None
        else:
            parent = _resolve_parent(db, task.project_id, data.parent, child_id=task.id)
            task.parent_id = parent.id if parent else None
        activity_svc.log(db, task.id, actor, ActivityKind.parent_changed, str(data.parent))
    if data.label_ids is not None:
        _set_labels(db, task, data.label_ids)
        changed.append("метки")
    if changed:
        activity_svc.log(db, task.id, actor, ActivityKind.updated, ", ".join(changed))
    db.flush()
    return task


def delete_task(db: Session, principal: AuthPrincipal, ref_or_id: str | int) -> None:
    """Удалить задачу. Только админ/admin-токен.

    Связи (активность, вложения, комментарии, зависимости, уведомления) каскадируются
    на уровне БД; дочерние подзадачи отвязываются (parent_id → SET NULL).
    """
    task = resolve_task(db, ref_or_id)
    if not principal.can_write_all_tasks:
        raise HTTPException(http.HTTP_403_FORBIDDEN, "Удалять задачи может только администратор")
    db.delete(task)
    db.flush()


def move_task(
    db: Session, principal: AuthPrincipal, ref_or_id: str | int, status_id: int, position: float | None
) -> Task:
    task = resolve_task(db, ref_or_id)
    assert_can_write(principal, task)
    status_obj = db.get(Status, status_id)
    if status_obj is None or status_obj.project_id != task.project_id:
        raise HTTPException(http.HTTP_400_BAD_REQUEST, "Статус не принадлежит проекту задачи")
    prev_status = task.status.name if task.status else ""
    task.status_id = status_id
    task.position = position if position is not None else _next_position(db, task.project_id, status_id)
    if prev_status != status_obj.name:
        activity_svc.log(
            db, task.id, principal.user.id, ActivityKind.moved, f"{prev_status} → {status_obj.name}"
        )
    db.flush()
    return task


def add_dependency(db: Session, principal: AuthPrincipal, blocker: str | int, blocked: str | int) -> None:
    b1 = resolve_task(db, blocker)
    b2 = resolve_task(db, blocked)
    if b1.id == b2.id:
        raise HTTPException(http.HTTP_400_BAD_REQUEST, "Задача не может блокировать себя")
    # право нужно хотя бы на одну из связанных задач (обычно на блокирующую — свою)
    if not (can_write(principal, b1) or can_write(principal, b2)):
        raise HTTPException(http.HTTP_403_FORBIDDEN, "Недостаточно прав для изменения зависимостей")
    exists = db.scalar(
        select(TaskDependency).where(
            TaskDependency.blocker_task_id == b1.id, TaskDependency.blocked_task_id == b2.id
        )
    )
    if exists:
        return
    if _creates_cycle(db, b1.id, b2.id):
        raise HTTPException(http.HTTP_400_BAD_REQUEST, "Зависимость создаёт цикл")
    db.add(TaskDependency(blocker_task_id=b1.id, blocked_task_id=b2.id))
    activity_svc.log(db, b1.id, principal.user.id, ActivityKind.dependency, f"блокирует {task_ref(b2)}")
    activity_svc.log(db, b2.id, principal.user.id, ActivityKind.dependency, f"заблокирована {task_ref(b1)}")
    db.flush()


def add_relation(
    db: Session, principal: AuthPrincipal, from_ref: str | int, to_ref: str | int, rtype: RelationType
) -> None:
    a = resolve_task(db, from_ref)
    b = resolve_task(db, to_ref)
    if a.id == b.id:
        raise HTTPException(http.HTTP_400_BAD_REQUEST, "Нельзя связать задачу с собой")
    if not (can_write(principal, a) or can_write(principal, b)):
        raise HTTPException(http.HTTP_403_FORBIDDEN, "Недостаточно прав для изменения связей")
    exists = db.scalar(
        select(TaskRelation).where(
            TaskRelation.from_task_id == a.id, TaskRelation.to_task_id == b.id, TaskRelation.type == rtype
        )
    )
    if exists:
        return
    db.add(TaskRelation(from_task_id=a.id, to_task_id=b.id, type=rtype))
    activity_svc.log(db, a.id, principal.user.id, ActivityKind.relation, f"{rtype.value} {task_ref(b)}")
    activity_svc.log(db, b.id, principal.user.id, ActivityKind.relation, f"{rtype.value} {task_ref(a)}")
    db.flush()


def remove_relation(
    db: Session, principal: AuthPrincipal, from_ref: str | int, to_ref: str | int, rtype: RelationType
) -> None:
    a = resolve_task(db, from_ref)
    b = resolve_task(db, to_ref)
    if not (can_write(principal, a) or can_write(principal, b)):
        raise HTTPException(http.HTTP_403_FORBIDDEN, "Недостаточно прав для изменения связей")
    rel = db.scalar(
        select(TaskRelation).where(
            TaskRelation.from_task_id == a.id, TaskRelation.to_task_id == b.id, TaskRelation.type == rtype
        )
    )
    if rel:
        db.delete(rel)
        db.flush()


def relation_refs(db: Session, task: Task) -> list[dict]:
    """Список связей задачи: [{type, ref, label}]. relates — симметрично,
    duplicates — направленно (дублирует / дубликат)."""
    out: list[dict] = []
    outgoing = db.scalars(select(TaskRelation).where(TaskRelation.from_task_id == task.id))
    incoming = db.scalars(select(TaskRelation).where(TaskRelation.to_task_id == task.id))
    for rel in outgoing:
        other = db.get(Task, rel.to_task_id)
        if other is None:
            continue
        label = "дублирует" if rel.type == RelationType.duplicates else "связана с"
        out.append({"type": rel.type.value, "ref": task_ref(other), "label": label})
    for rel in incoming:
        other = db.get(Task, rel.from_task_id)
        if other is None:
            continue
        label = "дубликат" if rel.type == RelationType.duplicates else "связана с"
        out.append({"type": rel.type.value, "ref": task_ref(other), "label": label})
    return out


def remove_dependency(db: Session, principal: AuthPrincipal, blocker: str | int, blocked: str | int) -> None:
    b1 = resolve_task(db, blocker)
    b2 = resolve_task(db, blocked)
    if not (can_write(principal, b1) or can_write(principal, b2)):
        raise HTTPException(http.HTTP_403_FORBIDDEN, "Недостаточно прав для изменения зависимостей")
    dep = db.scalar(
        select(TaskDependency).where(
            TaskDependency.blocker_task_id == b1.id, TaskDependency.blocked_task_id == b2.id
        )
    )
    if dep:
        db.delete(dep)
        db.flush()


# --- вспомогательное --------------------------------------------------------
def _next_position(db: Session, project_id: int, status_id: int) -> float:
    mx = db.scalar(
        select(func.max(Task.position)).where(
            Task.project_id == project_id, Task.status_id == status_id
        )
    )
    return (mx or 0.0) + 1.0


def _creates_cycle(db: Session, blocker_id: int, blocked_id: int) -> bool:
    """Добавление blocker->blocked создаст цикл, если blocker достижим из blocked."""
    seen: set[int] = set()
    stack = [blocked_id]
    while stack:
        cur = stack.pop()
        if cur == blocker_id:
            return True
        if cur in seen:
            continue
        seen.add(cur)
        nxt = db.scalars(
            select(TaskDependency.blocked_task_id).where(TaskDependency.blocker_task_id == cur)
        )
        stack.extend(nxt)
    return False


# --- вехи/оценки ------------------------------------------------------------
def _valid_milestone(db: Session, project_id: int, milestone_id: int | None) -> int | None:
    if milestone_id is None:
        return None
    from app.models.milestone import Milestone

    m = db.get(Milestone, milestone_id)
    if m is None or m.project_id != project_id:
        raise HTTPException(http.HTTP_400_BAD_REQUEST, "Веха не принадлежит проекту задачи")
    return milestone_id


# --- иерархия и метки -------------------------------------------------------
def _resolve_parent(db: Session, project_id: int, parent_ref, child_id: int | None = None) -> Task | None:
    if parent_ref in (None, "", "-"):
        return None
    parent = resolve_task(db, parent_ref)
    if parent.project_id != project_id:
        raise HTTPException(http.HTTP_400_BAD_REQUEST, "Родитель должен быть в том же проекте")
    if child_id is not None:
        if parent.id == child_id:
            raise HTTPException(http.HTTP_400_BAD_REQUEST, "Задача не может быть своим родителем")
        # цикл: child не должен быть предком parent
        cur = parent.parent_id
        while cur is not None:
            if cur == child_id:
                raise HTTPException(http.HTTP_400_BAD_REQUEST, "Родитель создаёт цикл в иерархии")
            cur = db.scalar(select(Task.parent_id).where(Task.id == cur))
    return parent


def _set_labels(db: Session, task: Task, label_ids: list[int]) -> None:
    labels = list(
        db.scalars(
            select(Label).where(Label.id.in_(label_ids or []), Label.project_id == task.project_id)
        )
    )
    task.labels = labels


def children_refs(db: Session, task: Task) -> list[str]:
    kids = db.scalars(
        select(Task).options(joinedload(Task.project)).where(Task.parent_id == task.id).order_by(Task.number)
    )
    return [task_ref(t) for t in kids]


def progress(db: Session, task: Task) -> int | None:
    """% завершённых прямых детей. None, если детей нет."""
    total = db.scalar(select(func.count()).select_from(Task).where(Task.parent_id == task.id)) or 0
    if total == 0:
        return None
    done = (
        db.scalar(
            select(func.count())
            .select_from(Task)
            .join(Status, Task.status_id == Status.id)
            .where(Task.parent_id == task.id, Status.is_done.is_(True))
        )
        or 0
    )
    return round(done * 100 / total)


def list_labels(db: Session, project_id: int) -> list[Label]:
    return list(db.scalars(select(Label).where(Label.project_id == project_id).order_by(Label.name)))


def create_label(db: Session, project_id: int, name: str, color: str) -> Label:
    existing = db.scalar(select(Label).where(Label.project_id == project_id, Label.name == name))
    if existing:
        return existing
    label = Label(project_id=project_id, name=name, color=color)
    db.add(label)
    db.flush()
    return label


def dependency_refs(db: Session, task: Task) -> tuple[list[str], list[str]]:
    """(blocks, blocked_by) как списки строковых ref."""
    blocks_ids = db.scalars(
        select(TaskDependency.blocked_task_id).where(TaskDependency.blocker_task_id == task.id)
    )
    blocked_by_ids = db.scalars(
        select(TaskDependency.blocker_task_id).where(TaskDependency.blocked_task_id == task.id)
    )
    blocks = [task_ref(t) for t in _load_tasks(db, list(blocks_ids))]
    blocked_by = [task_ref(t) for t in _load_tasks(db, list(blocked_by_ids))]
    return blocks, blocked_by


def _load_tasks(db: Session, ids: list[int]) -> list[Task]:
    if not ids:
        return []
    return list(
        db.scalars(select(Task).options(joinedload(Task.project)).where(Task.id.in_(ids)))
    )


def dep_counts(db: Session, task_ids: list[int]) -> dict[int, tuple[int, int]]:
    """Массово: {task_id: (кол-во_блокирует, кол-во_заблокирована)} без N+1."""
    if not task_ids:
        return {}
    blocks = dict(
        db.execute(
            select(TaskDependency.blocker_task_id, func.count())
            .where(TaskDependency.blocker_task_id.in_(task_ids))
            .group_by(TaskDependency.blocker_task_id)
        ).all()
    )
    blocked = dict(
        db.execute(
            select(TaskDependency.blocked_task_id, func.count())
            .where(TaskDependency.blocked_task_id.in_(task_ids))
            .group_by(TaskDependency.blocked_task_id)
        ).all()
    )
    return {tid: (blocks.get(tid, 0), blocked.get(tid, 0)) for tid in task_ids}
