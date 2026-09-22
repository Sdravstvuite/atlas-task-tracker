"""Шаблоны проектов: развернуть проект «под ключ» из заготовки.

Сценарий, ради которого это сделано: прилетело ТЗ на сайт → один вызов создаёт
проект, типовые задачи (сразу разложенные по ролям и срокам) и пустые «полки»
в модуле доступов (домен, хостинг, админка, репозиторий, контакты клиента),
уже открытые нужным ролям проекта.

Граница Vault не нарушена: здесь создаются только МЕТАДАННЫЕ ресурсов
(имя/тип/заметка) и гранты. Ни одного секрета тут не создаётся и не читается,
поэтому модуль не импортирует app.services.vault и не трогает шифрование —
значит этот путь безопасен и для MCP-процесса (у него нет мастер-ключа).
"""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import HTTPException, status as http
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import AuthPrincipal
from app.models.project import ProjectMember, ProjectMode, ProjectRole, Status
from app.models.template import ProjectTemplate
from app.models.vault import ProjectResource, Resource, ResourceRoleAccess
from app.schemas.project import ProjectCreate
from app.schemas.task import TaskCreate
from app.schemas.template import (
    ApplyTemplateIn,
    TemplateBody,
    TemplateCreate,
    TemplateTask,
    TemplateUpdate,
)
from app.services import projects as projects_svc
from app.services import tasks as tasks_svc
from app.services.builtin_templates import BUILTIN_TEMPLATES


# --- CRUD -------------------------------------------------------------------
def list_templates(db: Session) -> list[ProjectTemplate]:
    return list(db.scalars(select(ProjectTemplate).order_by(ProjectTemplate.name)))


def get_template(db: Session, template_id: int) -> ProjectTemplate:
    tpl = db.get(ProjectTemplate, template_id)
    if tpl is None:
        raise HTTPException(http.HTTP_404_NOT_FOUND, "Шаблон не найден")
    return tpl


def get_by_slug(db: Session, slug: str) -> ProjectTemplate:
    tpl = db.scalar(select(ProjectTemplate).where(ProjectTemplate.slug == slug.lower()))
    if tpl is None:
        raise HTTPException(http.HTTP_404_NOT_FOUND, f"Шаблон {slug} не найден")
    return tpl


def resolve_template(db: Session, ref: str | int) -> ProjectTemplate:
    """Найти шаблон по id или slug (для MCP человеко-читаемое имя удобнее)."""
    s = str(ref).strip()
    if s.isdigit():
        return get_template(db, int(s))
    return get_by_slug(db, s)


def create_template(db: Session, user_id: int | None, data: TemplateCreate) -> ProjectTemplate:
    slug = data.slug.strip().lower()
    if not slug:
        raise HTTPException(http.HTTP_400_BAD_REQUEST, "Нужен slug шаблона")
    if db.scalar(select(ProjectTemplate).where(ProjectTemplate.slug == slug)):
        raise HTTPException(http.HTTP_409_CONFLICT, "Шаблон с таким slug уже есть")
    tpl = ProjectTemplate(
        slug=slug,
        name=data.name,
        description=data.description,
        mode=data.mode.value,
        body=data.body.model_dump(mode="json"),
        created_by=user_id,
    )
    db.add(tpl)
    db.flush()
    return tpl


def update_template(db: Session, template_id: int, data: TemplateUpdate) -> ProjectTemplate:
    tpl = get_template(db, template_id)
    if data.name is not None:
        tpl.name = data.name
    if data.description is not None:
        tpl.description = data.description
    if data.mode is not None:
        tpl.mode = data.mode.value
    if data.body is not None:
        tpl.body = data.body.model_dump(mode="json")
    db.flush()
    return tpl


def delete_template(db: Session, template_id: int) -> None:
    tpl = get_template(db, template_id)
    if tpl.is_builtin:
        raise HTTPException(
            http.HTTP_400_BAD_REQUEST,
            "Встроенный шаблон удалить нельзя — его можно отредактировать или сбросить к исходному.",
        )
    db.delete(tpl)
    db.flush()


def duplicate_template(db: Session, template_id: int, user_id: int | None) -> ProjectTemplate:
    """Копия шаблона — обычный способ подстроить встроенный под себя."""
    src = get_template(db, template_id)
    base = f"{src.slug}-copy"
    slug, i = base, 2
    while db.scalar(select(ProjectTemplate).where(ProjectTemplate.slug == slug)):
        slug, i = f"{base}{i}", i + 1
    tpl = ProjectTemplate(
        slug=slug,
        name=f"{src.name} (копия)",
        description=src.description,
        mode=src.mode,
        body=dict(src.body or {}),
        created_by=user_id,
    )
    db.add(tpl)
    db.flush()
    return tpl


def reset_builtin(db: Session, template_id: int) -> ProjectTemplate:
    """Вернуть встроенный шаблон к поставочному виду (после неудачных правок)."""
    tpl = get_template(db, template_id)
    spec = next((s for s in BUILTIN_TEMPLATES if s["slug"] == tpl.slug), None)
    if not tpl.is_builtin or spec is None:
        raise HTTPException(http.HTTP_400_BAD_REQUEST, "Сбросить можно только встроенный шаблон")
    tpl.name = spec["name"]
    tpl.description = spec["description"]
    tpl.mode = spec["mode"]
    tpl.body = spec["body"]
    db.flush()
    return tpl


def ensure_builtin_templates(db: Session) -> int:
    """Идемпотентно создать встроенные шаблоны. Существующие НЕ перезаписываются:
    пользователь мог их отредактировать под себя (для отката есть reset_builtin)."""
    created = 0
    for spec in BUILTIN_TEMPLATES:
        if db.scalar(select(ProjectTemplate).where(ProjectTemplate.slug == spec["slug"])):
            continue
        db.add(
            ProjectTemplate(
                slug=spec["slug"],
                name=spec["name"],
                description=spec["description"],
                mode=spec["mode"],
                body=spec["body"],
                is_builtin=True,
            )
        )
        created += 1
    if created:
        db.flush()
    return created


def body_of(tpl: ProjectTemplate) -> TemplateBody:
    return TemplateBody.model_validate(tpl.body or {})


# --- применение -------------------------------------------------------------
def _fmt(text: str, project_name: str, project_key: str) -> str:
    return text.replace("{project}", project_name).replace("{key}", project_key)


def apply_template(
    db: Session, principal: AuthPrincipal, tpl: ProjectTemplate, data: ApplyTemplateIn
) -> dict:
    # Права дублируются здесь, а не только в зависимости роутера: этот же путь
    # вызывает MCP, и проверка должна работать в обоих случаях.
    if not principal.can_write_all_tasks:
        raise HTTPException(
            http.HTTP_403_FORBIDDEN,
            "Создавать проекты может администратор или токен со scope admin.",
        )
    body = body_of(tpl)
    mode = data.mode or ProjectMode(tpl.mode)

    # заказчик: берём существующего или заводим карточку по имени прямо здесь —
    # в потоке «прилетело ТЗ» новый клиент появляется вместе с первым его сайтом
    client_id = data.client_id
    if client_id is None and data.client_name and data.client_name.strip():
        from app.schemas.client import ClientCreate
        from app.services import clients as clients_svc

        name = data.client_name.strip()
        existing = clients_svc.find_by_name(db, name)
        client_id = (
            existing.id
            if existing
            else clients_svc.create_client(db, principal.user.id, ClientCreate(name=name)).id
        )

    project = projects_svc.create_project(
        db,
        ProjectCreate(
            key=data.key,
            name=data.name,
            description=data.description,
            mode=mode,
            client_id=client_id,
        ),
    )
    # свои колонки шаблона заменяют дефолтные (задач ещё нет — замена безопасна)
    if body.statuses:
        for st in list(project.statuses):
            db.delete(st)
        project.statuses = []
        db.flush()
        for i, st in enumerate(body.statuses):
            db.add(Status(project_id=project.id, name=st.name, order=i, is_done=st.is_done))
        db.flush()
        db.refresh(project)

    # участники с ролями; создатель проекта попадает туда же как менеджер
    by_role: dict[ProjectRole, int] = {}
    seen: set[int] = set()
    for m in data.members:
        db.add(ProjectMember(project_id=project.id, user_id=m.user_id, role=m.role))
        seen.add(m.user_id)
        by_role.setdefault(m.role, m.user_id)
    if principal.user.id not in seen:
        db.add(
            ProjectMember(project_id=project.id, user_id=principal.user.id, role=ProjectRole.manager)
        )
        by_role.setdefault(ProjectRole.manager, principal.user.id)
    db.flush()

    start = data.start_date or date.today()
    task_refs: list[str] = []

    def make(node: TemplateTask, parent_ref: str | None) -> None:
        status_id = None
        if node.status:
            try:
                status_id = projects_svc.resolve_status(db, project.id, node.status).id
            except HTTPException:
                status_id = None  # колонку переименовали в шаблоне — кладём в первую
        task = tasks_svc.create_task(
            db,
            principal,
            TaskCreate(
                project_id=project.id,
                title=_fmt(node.title, project.name, project.key),
                description=_fmt(node.description, project.name, project.key),
                type=node.type,
                parent=parent_ref,
                status_id=status_id,
                assignee_id=by_role.get(node.role) if node.role else None,
                priority=node.priority,
                start_date=(
                    start + timedelta(days=node.start_offset_days)
                    if node.start_offset_days is not None
                    else None
                ),
                due_date=(
                    start + timedelta(days=node.due_offset_days)
                    if node.due_offset_days is not None
                    else None
                ),
                estimate=node.estimate if mode == ProjectMode.pro else None,
            ),
        )
        ref = tasks_svc.task_ref(task)
        task_refs.append(ref)
        for child in node.children:
            make(child, ref)

    if data.with_tasks:
        for node in body.tasks:
            make(node, None)

    resources: list[dict] = []
    if data.with_resources:
        for spec in body.resources:
            res = Resource(
                type=spec.type,
                name=_fmt(spec.name, project.name, project.key),
                notes=_fmt(spec.notes, project.name, project.key),
                created_by=principal.user.id,
            )
            db.add(res)
            db.flush()
            db.add(ProjectResource(project_id=project.id, resource_id=res.id))
            roles: list[ProjectRole | None] = list(spec.roles) or [None]
            for role in roles:
                db.add(
                    ResourceRoleAccess(
                        resource_id=res.id,
                        project_id=project.id,
                        role=role,
                        permission=spec.permission,
                    )
                )
            resources.append({"id": res.id, "name": res.name, "type": res.type})
        db.flush()

    # ТЗ клиента сразу ложится в проект документом — чтобы не искать его в почте
    brief_doc_id = None
    if data.brief and data.brief.strip():
        from app.schemas.doc import DocCreate
        from app.services import docs as docs_svc

        doc = docs_svc.create_doc(
            db,
            principal,
            DocCreate(
                title="Техническое задание",
                body=data.brief.strip(),
                project_id=project.id,
            ),
        )
        docs_svc.update_fts(db, doc)
        brief_doc_id = doc.id

    return {
        "project_id": project.id,
        "project_key": project.key,
        "client_id": client_id,
        "task_refs": task_refs,
        "resources": resources,
        "brief_doc_id": brief_doc_id,
    }
