"""Restricted metadata and bulk tools for Atlas MCP; never expose Vault or account administration."""
from __future__ import annotations

import json
from datetime import date
from typing import Any

from app.core.deps import require_admin_or_admin_token
from app.mcp.auth import mcp_session
from app.schemas.client import ClientUpdate
from app.schemas.doc import DocCreate, DocUpdate
from app.schemas.project import ProjectUpdate
from app.schemas.task import TaskUpdate
from app.services import clients as clients_svc, docs as docs_svc, projects as projects_svc, tasks as tasks_svc

MAX_BATCH = 100
_EDITABLE = {"title", "description", "priority", "start_date", "due_date", "assignee", "status", "estimate"}


def _error(exc: Exception) -> str:
    return f"Ошибка: {getattr(exc, 'detail', None) or exc}"


def _name(value: str) -> str:
    value = value.strip()
    if not value or len(value) > 200:
        raise ValueError("Название должно содержать 1–200 символов")
    return value


def _admin(principal) -> None:
    require_admin_or_admin_token(principal)
    if not principal.user.is_admin:
        raise ValueError("Нужны права администратора")


def _safe_doc(db, principal, doc_id: int):
    doc = docs_svc.get_doc(db, principal, doc_id)
    if doc.hidden_from_ai:
        raise ValueError("Документ недоступен для ИИ")
    return doc


def register_admin_tools(mcp) -> None:
    @mcp.tool()
    def update_project(project: str, name: str | None = None, description: str | None = None) -> str:
        """Переименовать существующий проект / изменить описание (admin). Ключ, задачи и доступы не меняются."""
        try:
            with mcp_session() as (db, principal):
                _admin(principal)
                p = projects_svc.get_project_by_key(db, project)
                result = projects_svc.update_project(
                    db, p.id, ProjectUpdate(name=_name(name) if name is not None else None, description=description)
                )
                return f"{result.key}: {result.name}"
        except Exception as exc:
            return _error(exc)

    @mcp.tool()
    def update_client(client: str, name: str | None = None, contact_person: str | None = None,
                      phone: str | None = None, telegram: str | None = None,
                      email: str | None = None, notes: str | None = None) -> str:
        """Изменить несекретные поля карточки клиента (admin). Не трогает Vault; пустая строка очищает контакты."""
        try:
            with mcp_session() as (db, principal):
                _admin(principal)
                c = clients_svc.resolve_client(db, principal, client)
                out = clients_svc.update_client(db, c.id, ClientUpdate(
                    name=_name(name) if name is not None else None, contact_person=contact_person,
                    phone=phone, telegram=telegram, email=email, notes=notes))
                return f"клиент {out.id}: {out.name}"
        except Exception as exc:
            return _error(exc)

    @mcp.tool()
    def rename_current_user(name: str) -> str:
        """Изменить только отображаемое имя владельца текущего admin-токена. Не меняет логин, пароль, роль или токен."""
        try:
            with mcp_session() as (db, principal):
                _admin(principal)
                principal.user.name = _name(name)
                db.flush()
                return f"текущее имя: {principal.user.name}"
        except Exception as exc:
            return _error(exc)

    @mcp.tool()
    def list_project_members(project: str) -> str:
        """Список участников проекта: имя и роль; admin. Без email, токенов или паролей."""
        try:
            with mcp_session() as (db, principal):
                _admin(principal)
                p = projects_svc.get_project_by_key(db, project)
                return "\n".join(f"{u.name} | {role.value}" for u, role in projects_svc.list_members(db, p.id)) or "нет участников"
        except Exception as exc:
            return _error(exc)

    @mcp.tool()
    def create_doc(project: str, title: str, body: str = "") -> str:
        """Создать видимый ИИ документ проекта (admin); Markdown. Не заполнять секретами."""
        try:
            with mcp_session() as (db, principal):
                _admin(principal)
                if ":::ai-hide" in body:
                    raise ValueError("Скрытые фрагменты создаются только человеком")
                p = projects_svc.get_project_by_key(db, project)
                d = docs_svc.create_doc(db, principal, DocCreate(project_id=p.id, title=_name(title), body=body))
                docs_svc.update_fts(db, d)
                return f"документ #{d.id}: {d.title}"
        except Exception as exc:
            return _error(exc)

    @mcp.tool()
    def update_doc(doc_id: int, title: str | None = None, body: str | None = None) -> str:
        """Изменить видимый ИИ документ (admin). Нельзя менять скрытые документы или заменять тело со скрытыми блоками."""
        try:
            with mcp_session() as (db, principal):
                _admin(principal)
                d = _safe_doc(db, principal, doc_id)
                if body is not None and (":::ai-hide" in d.body or ":::ai-hide" in body):
                    raise ValueError("Тело со скрытыми AI-блоками меняет только человек")
                out = docs_svc.update_doc(db, principal, doc_id, DocUpdate(
                    title=_name(title) if title is not None else None, body=body))
                return f"документ #{out.id}: {out.title}"
        except Exception as exc:
            return _error(exc)

    @mcp.tool()
    def bulk_update_tasks(project: str, updates: str | list[dict[str, Any]], dry_run: bool = True) -> str:
        """Пакетно изменить до 100 существующих задач одного проекта (admin).
        updates: массив {ref,title?,description?,priority?,assignee?,status?,start_date?,due_date?,estimate?}.
        null очищает assignee/даты/estimate; пропущенное поле сохраняется.
        dry_run=true проверяет план и откатывает изменения; затем покажи результат и получи подтверждение.
        dry_run=false применяет весь пакет одной транзакцией; ошибка любой строки откатывает весь пакет.
        """
        try:
            with mcp_session() as (db, principal):
                _admin(principal)
                rows = json.loads(updates) if isinstance(updates, str) else updates
                if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_BATCH:
                    raise ValueError("Нужен массив из 1–100 изменений")
                p = projects_svc.get_project_by_key(db, project)
                seen = set()
                refs = []
                for item in rows:
                    if not isinstance(item, dict) or set(item) - _EDITABLE - {"ref"}:
                        raise ValueError("Неизвестные поля в строке пакета")
                    ref = item.get("ref")
                    if not isinstance(ref, str) or not ref.strip() or len(item) < 2:
                        raise ValueError("В каждой строке нужны ref и изменяемые поля")
                    t = tasks_svc.resolve_task(db, ref)
                    if t.project_id != p.id or t.id in seen:
                        raise ValueError("Повтор задачи или задача из другого проекта")
                    seen.add(t.id)
                    fields = {k: v for k, v in item.items() if k not in {"ref", "assignee", "status"}}
                    if "title" in fields:
                        fields["title"] = _name(fields["title"])
                    for key in ("start_date", "due_date"):
                        if key in fields and fields[key] is not None:
                            fields[key] = date.fromisoformat(fields[key])
                    if "assignee" in item:
                        fields["assignee_id"] = tasks_svc.resolve_user(db, item["assignee"]).id if item["assignee"] is not None else None
                    if fields:
                        tasks_svc.update_task(db, principal, ref, TaskUpdate(**fields))
                    if "status" in item:
                        st = projects_svc.resolve_status(db, p.id, item["status"])
                        tasks_svc.move_task(db, principal, ref, st.id, None)
                    refs.append(tasks_svc.task_ref(t))
                db.flush()
                if dry_run:
                    db.rollback()
                return ("предпросмотр (не сохранено)" if dry_run else "обновлено") + f": {len(refs)} задач — " + ", ".join(refs)
        except Exception as exc:
            return _error(exc)
