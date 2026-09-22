from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import case, delete, func, select
from sqlalchemy.orm import Session

from app.core.deps import AuthPrincipal
from app.models.project import Project, ProjectMember, ProjectMode, ProjectRole, Status
from app.schemas.project import ProjectCreate, ProjectUpdate

# Простой режим — дружелюбные колонки без жаргона
SIMPLE_STATUSES = [
    ("To Do", 0, False),
    ("В работе", 1, False),
    ("Готово", 2, True),
]
# Профессиональный режим — расширенный набор
PRO_STATUSES = [
    ("Todo", 0, False),
    ("In Progress", 1, False),
    ("Blocked", 2, False),
    ("Done", 3, True),
]


def visible_project_ids(db: Session, principal: AuthPrincipal) -> set[int] | None:
    """ID проектов, видимых принципалу. None == все (админ/admin-токен)."""
    if principal.can_write_all_tasks or principal.is_session and principal.user.is_admin:
        return None
    rows = db.scalars(
        select(ProjectMember.project_id).where(ProjectMember.user_id == principal.user.id)
    )
    return set(rows)


def list_projects(db: Session, principal: AuthPrincipal) -> list[Project]:
    visible = visible_project_ids(db, principal)
    stmt = select(Project).order_by(Project.key)
    if visible is not None:
        stmt = stmt.where(Project.id.in_(visible))
    return list(db.scalars(stmt))


def project_stats(db: Session, principal: AuthPrincipal) -> dict[int, dict]:
    """Сводка по каждому видимому проекту: всего / сделано / просрочено.

    Считается одним запросом — на главной проектов-заказов бывает много.
    """
    from datetime import date

    from app.models.task import Task

    today = date.today()
    stmt = (
        select(
            Task.project_id,
            func.count(Task.id),
            func.sum(case((Status.is_done.is_(True), 1), else_=0)),
            func.sum(
                case(
                    (
                        (Status.is_done.is_(False)) & (Task.due_date.is_not(None))
                        & (Task.due_date < today),
                        1,
                    ),
                    else_=0,
                )
            ),
        )
        .join(Status, Task.status_id == Status.id)
        .group_by(Task.project_id)
    )
    visible = visible_project_ids(db, principal)
    if visible is not None:
        stmt = stmt.where(Task.project_id.in_(visible or {-1}))
    return {
        pid: {"total": total or 0, "done": done or 0, "overdue": overdue or 0}
        for pid, total, done, overdue in db.execute(stmt).all()
    }


def get_project(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Проект не найден")
    return project


def get_project_by_key(db: Session, key: str) -> Project:
    project = db.scalar(select(Project).where(Project.key == key.upper()))
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Проект '{key}' не найден")
    return project


def resolve_status(db: Session, project_id: int, name_or_id: str | int) -> Status:
    """Найти колонку проекта по имени (регистронезависимо, Unicode) или id."""
    s = str(name_or_id).strip()
    if s.isdigit():
        st = db.get(Status, int(s))
        if st and st.project_id == project_id:
            return st
    # Сравнение в Python: SQL lower() не понижает кириллицу в SQLite.
    cols = list(db.scalars(select(Status).where(Status.project_id == project_id)))
    for st in cols:
        if st.name == s:
            return st
    for st in cols:
        if st.name.casefold() == s.casefold():
            return st
    raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Статус '{name_or_id}' не найден в проекте")


def create_project(db: Session, data: ProjectCreate) -> Project:
    if db.scalar(select(Project).where(Project.key == data.key.upper())):
        raise HTTPException(status.HTTP_409_CONFLICT, "Проект с таким ключом уже есть")
    project = Project(
        key=data.key.upper(),
        name=data.name,
        description=data.description,
        mode=data.mode,
        client_id=data.client_id,
    )
    columns = SIMPLE_STATUSES if data.mode == ProjectMode.simple else PRO_STATUSES
    for name, order, is_done in columns:
        project.statuses.append(Status(name=name, order=order, is_done=is_done))
    db.add(project)
    db.flush()
    return project


def update_project(db: Session, project_id: int, data: ProjectUpdate) -> Project:
    project = get_project(db, project_id)
    if data.name is not None:
        project.name = data.name
    if data.description is not None:
        project.description = data.description
    if data.mode is not None:
        project.mode = data.mode  # переключение режима не трогает данные, только UI-профиль
    if data.is_archived is not None:
        project.is_archived = data.is_archived
    if data.client_id is not None:
        project.client_id = None if data.client_id < 0 else data.client_id
    db.flush()
    return project


def delete_project(db: Session, project_id: int) -> None:
    """Удалить проект со всем содержимым. Необратимо — обычно нужен архив.

    Задачи удаляются явно: statuses ссылаются на них через RESTRICT, и при
    каскадном удалении проекта порядок в БД не гарантирован.
    """
    from app.models.task import Task

    project = get_project(db, project_id)
    db.execute(delete(Task).where(Task.project_id == project_id))
    db.flush()
    db.delete(project)  # статусы, метки, вехи, доки, участники, связи — каскадом
    db.flush()


def list_members(db: Session, project_id: int) -> list[tuple]:
    """[(User, ProjectRole)] — роль в проекте нужна и UI, и шаблонам, и Vault."""
    from app.models.user import User

    get_project(db, project_id)
    rows = db.execute(
        select(User, ProjectMember.role)
        .join(ProjectMember, ProjectMember.user_id == User.id)
        .where(ProjectMember.project_id == project_id)
        .order_by(User.name)
    ).all()
    return [(u, role) for u, role in rows]


def _member(db: Session, project_id: int, user_id: int) -> ProjectMember | None:
    return db.scalar(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id, ProjectMember.user_id == user_id
        )
    )


def add_member(
    db: Session, project_id: int, user_id: int, role: ProjectRole = ProjectRole.member
) -> None:
    get_project(db, project_id)
    existing = _member(db, project_id, user_id)
    if existing:
        existing.role = role  # повторное добавление = смена роли
    else:
        db.add(ProjectMember(project_id=project_id, user_id=user_id, role=role))
    db.flush()


def set_member_role(db: Session, project_id: int, user_id: int, role: ProjectRole) -> None:
    member = _member(db, project_id, user_id)
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не участник проекта")
    member.role = role
    db.flush()


def remove_member(db: Session, project_id: int, user_id: int) -> None:
    member = _member(db, project_id, user_id)
    if member is not None:
        db.delete(member)
        db.flush()
