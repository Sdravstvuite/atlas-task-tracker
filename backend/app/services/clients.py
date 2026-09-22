"""Сервис клиентов (заказчиков).

Видимость: админ видит всех; обычный участник — только тех клиентов, чьи проекты
ему доступны (иначе список заказчиков студии стал бы общедоступным справочником).
"""

from __future__ import annotations

from datetime import date

from fastapi import HTTPException, status as http
from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session

from app.core.deps import AuthPrincipal
from app.models.client import Client
from app.models.project import Project, Status
from app.models.task import Task
from app.schemas.client import ClientCreate, ClientUpdate
from app.services.projects import visible_project_ids


def _visible_client_ids(db: Session, principal: AuthPrincipal) -> set[int] | None:
    """None == все (админ/admin-токен)."""
    visible_projects = visible_project_ids(db, principal)
    if visible_projects is None:
        return None
    rows = db.scalars(
        select(Project.client_id).where(
            Project.id.in_(visible_projects or {-1}), Project.client_id.is_not(None)
        )
    )
    return set(rows)


def list_clients(db: Session, principal: AuthPrincipal) -> list[Client]:
    stmt = select(Client).order_by(Client.name)
    visible = _visible_client_ids(db, principal)
    if visible is not None:
        stmt = stmt.where(Client.id.in_(visible or {-1}))
    return list(db.scalars(stmt))


def get_client(db: Session, principal: AuthPrincipal, client_id: int) -> Client:
    client = db.get(Client, client_id)
    if client is None:
        raise HTTPException(http.HTTP_404_NOT_FOUND, "Клиент не найден")
    visible = _visible_client_ids(db, principal)
    if visible is not None and client_id not in visible:
        raise HTTPException(http.HTTP_403_FORBIDDEN, "Нет доступа к этому клиенту")
    return client


def resolve_client(db: Session, principal: AuthPrincipal, ref: str | int) -> Client:
    """Клиент по id или (частичному) имени — для MCP, где удобнее имя."""
    s = str(ref).strip()
    if s.isdigit():
        return get_client(db, principal, int(s))
    candidates = [c for c in list_clients(db, principal) if c.name.casefold() == s.casefold()]
    if not candidates:
        candidates = [c for c in list_clients(db, principal) if s.casefold() in c.name.casefold()]
    if not candidates:
        raise HTTPException(http.HTTP_404_NOT_FOUND, f"Клиент {ref} не найден")
    if len(candidates) > 1:
        names = ", ".join(c.name for c in candidates[:5])
        raise HTTPException(http.HTTP_400_BAD_REQUEST, f"Под «{ref}» подходит несколько: {names}")
    return candidates[0]


def stats(db: Session, principal: AuthPrincipal) -> dict[int, dict]:
    """{client_id: {projects, open_tasks, overdue_tasks}} — одним запросом на список."""
    today = date.today()
    visible_projects = visible_project_ids(db, principal)

    proj_stmt = select(Project.client_id, func.count(Project.id)).where(
        Project.client_id.is_not(None), Project.is_archived.is_(False)
    )
    task_stmt = (
        select(
            Project.client_id,
            func.sum(case((Status.is_done.is_(False), 1), else_=0)),
            func.sum(
                case(
                    (
                        (Status.is_done.is_(False))
                        & (Task.due_date.is_not(None))
                        & (Task.due_date < today),
                        1,
                    ),
                    else_=0,
                )
            ),
        )
        .join(Task, Task.project_id == Project.id)
        .join(Status, Task.status_id == Status.id)
        .where(Project.client_id.is_not(None))
    )
    if visible_projects is not None:
        proj_stmt = proj_stmt.where(Project.id.in_(visible_projects or {-1}))
        task_stmt = task_stmt.where(Project.id.in_(visible_projects or {-1}))

    out: dict[int, dict] = {}
    for cid, count in db.execute(proj_stmt.group_by(Project.client_id)).all():
        out[cid] = {"projects": count or 0, "open_tasks": 0, "overdue_tasks": 0}
    for cid, open_tasks, overdue in db.execute(task_stmt.group_by(Project.client_id)).all():
        row = out.setdefault(cid, {"projects": 0, "open_tasks": 0, "overdue_tasks": 0})
        row["open_tasks"] = int(open_tasks or 0)
        row["overdue_tasks"] = int(overdue or 0)
    return out


def projects_of(db: Session, principal: AuthPrincipal, client_id: int) -> list[Project]:
    get_client(db, principal, client_id)
    stmt = select(Project).where(Project.client_id == client_id).order_by(Project.key)
    visible = visible_project_ids(db, principal)
    if visible is not None:
        stmt = stmt.where(Project.id.in_(visible or {-1}))
    return list(db.scalars(stmt))


def find_by_name(db: Session, name: str) -> Client | None:
    """Поиск по имени без учёта регистра.

    Сравнение в Python: SQL lower() не понижает кириллицу в SQLite (те же грабли,
    что и с именами статусов).
    """
    target = name.strip().casefold()
    for c in db.scalars(select(Client)):
        if c.name.casefold() == target:
            return c
    return None


def create_client(db: Session, user_id: int | None, data: ClientCreate) -> Client:
    name = data.name.strip()
    if not name:
        raise HTTPException(http.HTTP_400_BAD_REQUEST, "Нужно название клиента")
    if find_by_name(db, name):
        raise HTTPException(http.HTTP_409_CONFLICT, "Клиент с таким названием уже есть")
    client = Client(
        name=name,
        contact_person=data.contact_person,
        phone=data.phone,
        telegram=data.telegram,
        email=data.email,
        notes=data.notes,
        created_by=user_id,
    )
    db.add(client)
    db.flush()
    return client


def update_client(db: Session, client_id: int, data: ClientUpdate) -> Client:
    client = db.get(Client, client_id)
    if client is None:
        raise HTTPException(http.HTTP_404_NOT_FOUND, "Клиент не найден")
    for field in ("name", "contact_person", "phone", "telegram", "email", "notes", "is_archived"):
        value = getattr(data, field)
        if value is not None:
            setattr(client, field, value)
    db.flush()
    return client


def delete_client(db: Session, client_id: int) -> None:
    """Удалить карточку клиента. Проекты остаются, просто теряют заказчика."""
    client = db.get(Client, client_id)
    if client is None:
        raise HTTPException(http.HTTP_404_NOT_FOUND, "Клиент не найден")
    # отвязываем явно: на SQLite (тесты) FK-каскады могут быть выключены
    db.execute(update(Project).where(Project.client_id == client_id).values(client_id=None))
    db.delete(client)
    db.flush()
