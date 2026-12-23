"""MCP-сервер Atlas для ИИ (streamable-HTTP, Bearer = API-токен).

Инструменты работают ТОЛЬКО с task-доменом. Секретов Vault здесь нет.
Оптимизация токенов: списки возвращаются компактными строками (одна задача —
одна строка), полная карточка — только через get_task; целевой поиск
find_my_blocking_tasks считает граф на сервере.
"""

from __future__ import annotations

from datetime import date, datetime

from mcp.server.fastmcp import FastMCP

from app.core.config import settings
from app.mcp.auth import mcp_session, reset_current_token, set_current_token
from app.models.task import Priority, TaskType
from app.schemas.task import TaskCreate, TaskUpdate
from app.services import docs as docs_svc
from app.services import projects as projects_svc
from app.services import tasks as tasks_svc
from app.services.serialize import compact_lines

mcp = FastMCP(
    name="atlas-tasks",
    instructions=(
        "Таск-трекер Atlas. Работай экономно по токенам: сначала целевые/фильтрованные "
        "вызовы (list_tasks с фильтрами, find_my_blocking_tasks), get_task — только точечно. "
        "Идентификаторы задач вида KEY-NUMBER (например ATL-42). Права зависят от токена: "
        "personal изменяет только свои задачи, admin — любые."
    ),
    stateless_http=True,
    json_response=True,
    host="0.0.0.0",
    port=8765,
)


def _detail(exc: Exception) -> str:
    return str(getattr(exc, "detail", None) or exc)


def _full_task(db, task) -> str:
    blocks, blocked_by = tasks_svc.dependency_refs(db, task)
    rels = tasks_svc.relation_refs(db, task)
    rel_str = ", ".join(f"{r['label']} {r['ref']}" for r in rels) or "—"
    lines = [
        f"{tasks_svc.task_ref(task)}: {task.title}",
        f"статус: {task.status.name}",
        f"исполнитель: {task.assignee.name if task.assignee else '—'}",
        f"приоритет: {task.priority.value}",
        f"срок: {task.due_date.isoformat() if task.due_date else '—'}",
        f"блокирует: {', '.join(blocks) or '—'}",
        f"заблокирована: {', '.join(blocked_by) or '—'}",
        f"связи: {rel_str}",
        f"веха: {task.milestone.name if task.milestone else '—'}",
        f"оценка: {task.estimate if task.estimate is not None else '—'}",
        "описание:",
        task.description or "—",
    ]
    return "\n".join(lines)


# --- Чтение -----------------------------------------------------------------
@mcp.tool()
def whoami() -> str:
    """Кто я (пользователь и scope токена). Полезно перед изменениями."""
    with mcp_session() as (_db, principal):
        scope = principal.token_scope.value if principal.token_scope else "session"
        can_all = "все задачи" if principal.can_write_all_tasks else "только свои"
        return f"{principal.user.name} <{principal.user.email}> | scope={scope} | запись: {can_all}"


@mcp.tool()
def list_projects() -> str:
    """Список проектов с ключами и колонками статусов (нужно, чтобы знать имена статусов)."""
    with mcp_session() as (db, principal):
        out = []
        for p in projects_svc.list_projects(db, principal):
            cols = "/".join(s.name for s in p.statuses)
            out.append(f"{p.key} — {p.name} ({p.mode.value}) [{cols}]")
        return "\n".join(out) or "нет проектов"


@mcp.tool()
def list_tasks(
    project: str | None = None,
    assignee: str | None = None,
    status: str | None = None,
    text: str | None = None,
    updated_since: str | None = None,
    only_open: bool = False,
    limit: int = 50,
) -> str:
    """Компактный список задач с фильтрами (одна задача = одна строка).

    project — ключ проекта (ATL); assignee — имя/email/id; status — имя колонки;
    text — поиск по заголовку/описанию; updated_since — ISO-дата; only_open —
    только незавершённые. Сначала фильтруй, не тяни всё подряд.
    """
    with mcp_session() as (db, principal):
        try:
            project_id = projects_svc.get_project_by_key(db, project).id if project else None
            assignee_id = tasks_svc.resolve_user(db, assignee).id if assignee else None
            status_id = (
                projects_svc.resolve_status(db, project_id, status).id
                if status and project_id
                else None
            )
            since = datetime.fromisoformat(updated_since) if updated_since else None
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"
        tasks = tasks_svc.list_tasks(
            db, principal,
            project_id=project_id, assignee_id=assignee_id, status_id=status_id,
            text=text, updated_since=since, only_open=only_open, limit=min(limit, 200),
        )
        return compact_lines(db, tasks)


@mcp.tool()
def get_task(ref: str) -> str:
    """Полная карточка одной задачи по ref (ATL-42). Вызывай точечно, не пачками."""
    with mcp_session() as (db, _principal):
        try:
            return _full_task(db, tasks_svc.resolve_task(db, ref))
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"


@mcp.tool()
def get_subtree(ref: str) -> str:
    """Дерево задачи с потомками (отступами). Полезно для эпиков — увидеть всю ветку."""
    with mcp_session() as (db, _principal):
        try:
            root = tasks_svc.resolve_task(db, ref)
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"
        lines: list[str] = []

        def walk(task, depth: int) -> None:
            prog = tasks_svc.progress(db, task)
            tail = f" ({prog}%)" if prog is not None else ""
            done = " ✓" if task.status.is_done else ""
            lines.append(f"{'  ' * depth}{tasks_svc.task_ref(task)} [{task.status.name}]{done} {task.title}{tail}")
            for child_ref in tasks_svc.children_refs(db, task):
                walk(tasks_svc.resolve_task(db, child_ref), depth + 1)

        walk(root, 0)
        return "\n".join(lines)


@mcp.tool()
def find_my_blocking_tasks(colleague: str, project: str | None = None) -> str:
    """Мои открытые задачи, которые блокируют открытые задачи коллеги.

    Целевой инструмент: весь граф зависимостей считается на сервере, возвращается
    минимальный набор. colleague — имя/email/id; project — необязательный ключ.
    """
    with mcp_session() as (db, principal):
        try:
            project_id = projects_svc.get_project_by_key(db, project).id if project else None
            tasks = tasks_svc.find_my_blocking_tasks(db, principal, colleague, project_id)
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"
        return compact_lines(db, tasks)


# --- Изменение --------------------------------------------------------------
@mcp.tool()
def create_task(
    project: str,
    title: str,
    description: str = "",
    type: str = "task",
    parent: str | None = None,
    assignee: str | None = None,
    status: str | None = None,
    priority: str = "medium",
    start_date: str | None = None,
    due_date: str | None = None,
    milestone: str | None = None,
    estimate: float | None = None,
) -> str:
    """Создать задачу. project — ключ; type — epic/task/subtask; parent — ref родителя;
    assignee — имя/email/id; milestone — имя вехи; estimate — оценка (story points).
    Для «плана → дерева»: создай epic, затем задачи с parent=<ref эпика>."""
    from app.services import milestones as ms_svc

    with mcp_session() as (db, principal):
        try:
            proj = projects_svc.get_project_by_key(db, project)
            assignee_id = tasks_svc.resolve_user(db, assignee).id if assignee else None
            status_id = projects_svc.resolve_status(db, proj.id, status).id if status else None
            ms = ms_svc.resolve_by_name(db, proj.id, milestone) if milestone else None
            data = TaskCreate(
                project_id=proj.id, title=title, description=description,
                type=TaskType(type), parent=parent,
                status_id=status_id, assignee_id=assignee_id,
                priority=Priority(priority),
                start_date=date.fromisoformat(start_date) if start_date else None,
                due_date=date.fromisoformat(due_date) if due_date else None,
                milestone_id=ms.id if ms else None,
                estimate=estimate,
            )
            task = tasks_svc.create_task(db, principal, data)
            return f"создано {tasks_svc.task_ref(task)}: {task.title}"
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"


@mcp.tool()
def create_task_tree(project: str, tree_json: str | list | dict) -> str:
    """КАПСТОУН «план → дерево»: создать дерево задач ОДНИМ вызовом из JSON-плана.

    tree_json — JSON-массив узлов. Узел:
      {"title": str, "description"?: str, "type"?: "epic"|"task"|"subtask",
       "assignee"?: str, "status"?: str, "priority"?: str, "start_date"?: "YYYY-MM-DD",
       "due_date"?: "YYYY-MM-DD", "milestone"?: str, "estimate"?: number,
       "children"?: [ ...узлы... ]}
    Родительские связи проставляются автоматически по вложенности children.
    Для SIMPLE-проекта используй плоский список без type/estimate/milestone.
    Перед вызовом покажи план человеку и дождись подтверждения.
    """
    import json as _json

    from app.services import milestones as ms_svc

    with mcp_session() as (db, principal):
        try:
            proj = projects_svc.get_project_by_key(db, project)
            nodes = _json.loads(tree_json) if isinstance(tree_json, str) else tree_json
            if isinstance(nodes, dict):
                nodes = [nodes]
            created: list[tuple[str, str, int]] = []

            def make(node: dict, parent_ref: str | None, depth: int) -> None:
                assignee = node.get("assignee")
                stat = node.get("status")
                ms_name = node.get("milestone")
                ms = ms_svc.resolve_by_name(db, proj.id, ms_name) if ms_name else None
                data = TaskCreate(
                    project_id=proj.id,
                    title=node["title"],
                    description=node.get("description", ""),
                    type=TaskType(node.get("type", "task")),
                    parent=parent_ref,
                    status_id=projects_svc.resolve_status(db, proj.id, stat).id if stat else None,
                    assignee_id=tasks_svc.resolve_user(db, assignee).id if assignee else None,
                    priority=Priority(node.get("priority", "medium")),
                    start_date=date.fromisoformat(node["start_date"]) if node.get("start_date") else None,
                    due_date=date.fromisoformat(node["due_date"]) if node.get("due_date") else None,
                    milestone_id=ms.id if ms else None,
                    estimate=node.get("estimate"),
                )
                task = tasks_svc.create_task(db, principal, data)
                ref = tasks_svc.task_ref(task)
                created.append((ref, task.title, depth))
                for child in node.get("children") or []:
                    make(child, ref, depth + 1)

            for n in nodes:
                make(n, None, 0)

            lines = [f"создано {len(created)} задач:"]
            for ref, title, depth in created:
                lines.append(f"{'  ' * depth}{ref} {title}")
            return "\n".join(lines)
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"


@mcp.tool()
def update_task(
    ref: str,
    title: str | None = None,
    description: str | None = None,
    type: str | None = None,
    parent: str | None = None,
    assignee: str | None = None,
    priority: str | None = None,
    start_date: str | None = None,
    due_date: str | None = None,
    milestone: str | None = None,
    estimate: float | None = None,
) -> str:
    """Обновить заданные поля задачи (в рамках прав токена). Передавай только то, что
    меняешь. parent="-" снимает родителя; milestone — имя вехи; estimate — оценка."""
    from app.services import milestones as ms_svc

    with mcp_session() as (db, principal):
        try:
            # собираем только реально переданные поля, чтобы не обнулять остальное
            kwargs: dict = {}
            if title is not None:
                kwargs["title"] = title
            if description is not None:
                kwargs["description"] = description
            if type is not None:
                kwargs["type"] = TaskType(type)
            if parent is not None:
                kwargs["parent"] = parent
            if assignee is not None:
                kwargs["assignee_id"] = tasks_svc.resolve_user(db, assignee).id
            if priority is not None:
                kwargs["priority"] = Priority(priority)
            if start_date is not None:
                kwargs["start_date"] = date.fromisoformat(start_date)
            if due_date is not None:
                kwargs["due_date"] = date.fromisoformat(due_date)
            if estimate is not None:
                kwargs["estimate"] = estimate
            if milestone is not None:
                task0 = tasks_svc.resolve_task(db, ref)
                ms = ms_svc.resolve_by_name(db, task0.project_id, milestone)
                if ms is None:
                    return f"Ошибка: веха '{milestone}' не найдена в проекте"
                kwargs["milestone_id"] = ms.id
            task = tasks_svc.update_task(db, principal, ref, TaskUpdate(**kwargs))
            return f"обновлено {tasks_svc.task_ref(task)}"
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"


@mcp.tool()
def move_task(ref: str, status: str) -> str:
    """Передвинуть задачу в колонку status (имя статуса) — в рамках прав токена."""
    with mcp_session() as (db, principal):
        try:
            task = tasks_svc.resolve_task(db, ref)
            st = projects_svc.resolve_status(db, task.project_id, status)
            task = tasks_svc.move_task(db, principal, ref, st.id, None)
            return f"{tasks_svc.task_ref(task)} → {st.name}"
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"


@mcp.tool()
def assign_task(ref: str, assignee: str) -> str:
    """Назначить исполнителя (personal может только себя)."""
    with mcp_session() as (db, principal):
        try:
            uid = tasks_svc.resolve_user(db, assignee).id
            task = tasks_svc.update_task(db, principal, ref, TaskUpdate(assignee_id=uid))
            return f"{tasks_svc.task_ref(task)} назначена на {task.assignee.name}"
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"


@mcp.tool()
def add_dependency(blocker: str, blocked: str) -> str:
    """Добавить зависимость: blocker блокирует blocked (refs задач)."""
    with mcp_session() as (db, principal):
        try:
            tasks_svc.add_dependency(db, principal, blocker, blocked)
            return f"{blocker} теперь блокирует {blocked}"
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"


@mcp.tool()
def add_relation(from_ref: str, to_ref: str, type: str = "relates") -> str:
    """Связать задачи: type=relates (симметрично) или duplicates (from дублирует to)."""
    from app.models.task import RelationType

    with mcp_session() as (db, principal):
        try:
            tasks_svc.add_relation(db, principal, from_ref, to_ref, RelationType(type))
            return f"{from_ref} {type} {to_ref}"
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"


@mcp.tool()
def list_milestones(project: str) -> str:
    """Вехи проекта с прогрессом (задачи и story points: сделано/всего)."""
    from app.services import milestones as ms_svc

    with mcp_session() as (db, _principal):
        try:
            proj = projects_svc.get_project_by_key(db, project)
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"
        rows = ms_svc.list_milestones(db, proj.id)
        if not rows:
            return "вех нет"
        out = []
        for m in rows:
            o = ms_svc.build_out(db, m)
            due = f" до {m.due_date.isoformat()}" if m.due_date else ""
            state = "закрыта" if m.is_closed else "открыта"
            out.append(
                f"{m.name}{due} [{state}] — задачи {o.done_tasks}/{o.total_tasks}, "
                f"points {o.done_points:g}/{o.total_points:g}"
            )
        return "\n".join(out)


@mcp.tool()
def create_milestone(project: str, name: str, due_date: str | None = None) -> str:
    """Создать веху в проекте (project — ключ, due_date — ISO-дата)."""
    from app.schemas.milestone import MilestoneCreate
    from app.services import milestones as ms_svc

    with mcp_session() as (db, _principal):
        try:
            proj = projects_svc.get_project_by_key(db, project)
            m = ms_svc.create_milestone(
                db, proj.id,
                MilestoneCreate(name=name, due_date=date.fromisoformat(due_date) if due_date else None),
            )
            return f"создана веха «{m.name}» в {proj.key}"
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"


@mcp.tool()
def add_comment(ref: str, body: str) -> str:
    """Добавить комментарий к задаче (markdown, поддерживает @упоминания). Полезно, чтобы
    ИИ отчитался о проделанном. Упомянутые получат уведомление."""
    from app.services import comments as comments_svc

    with mcp_session() as (db, principal):
        try:
            task = tasks_svc.resolve_task(db, ref)
            comments_svc.create_comment(db, task, principal.user, body)
            return f"комментарий добавлен к {tasks_svc.task_ref(task)}"
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"


@mcp.tool()
def get_task_activity(ref: str, limit: int = 20) -> str:
    """История активности по задаче (последние события): кто, что, когда."""
    from app.services import activity as activity_svc

    with mcp_session() as (db, _principal):
        try:
            task = tasks_svc.resolve_task(db, ref)
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"
        rows = activity_svc.list_activity(db, task.id, limit=limit)
        if not rows:
            return "нет активности"
        out = []
        for a in rows:
            who = a.actor.name if a.actor else "—"
            when = a.created_at.strftime("%Y-%m-%d %H:%M")
            out.append(f"{when} · {who} · {a.kind.value}: {a.detail}")
        return "\n".join(out)


@mcp.tool()
def list_docs(project: str | None = None) -> str:
    """Оглавление документации: только id + заголовок (+ флаг «скрыто от ИИ» не показан —
    такие документы в список вообще не попадают). project — ключ проекта (ATL);
    без project — глобальные документы. Тело читай точечно через get_doc."""
    with mcp_session() as (db, principal):
        try:
            project_id = projects_svc.get_project_by_key(db, project).id if project else None
            docs_ = docs_svc.list_docs(db, principal, project_id)
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"
        # глобальные (project_id is None) видны всем; скрытые от ИИ исключены
        rows = [d for d in docs_ if not d.hidden_from_ai and (project or d.project_id is None or project_id)]
        if project:
            rows = [d for d in rows if d.project_id == project_id]
        else:
            rows = [d for d in rows if d.project_id is None]
        if not rows:
            return "нет документов"
        return "\n".join(f"{d.id}: {d.title}" for d in rows)


@mcp.tool()
def search_docs(query: str, project: str | None = None) -> str:
    """Полнотекстовый поиск по документации. Возвращает сниппеты, НЕ целые документы.
    Документы с пометкой «скрыто от ИИ» и блоки :::ai-hide в выдачу не попадают.
    Найдя нужный, открой его через get_doc(id)."""
    with mcp_session() as (db, principal):
        try:
            project_id = projects_svc.get_project_by_key(db, project).id if project else None
            hits = docs_svc.search_docs(db, principal, query, project_id)
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"
        # страховка: исключаем hidden_from_ai даже если попали в индекс
        visible = []
        for h in hits:
            d = _get_doc_raw(db, principal, h["id"])
            if d is not None and not d.hidden_from_ai:
                visible.append(h)
        if not visible:
            return "ничего не найдено"
        return "\n---\n".join(f"[{h['id']}] {h['title']}\n{h['snippet'][:300]}" for h in visible)


def _get_doc_raw(db, principal, doc_id):
    from app.models.doc import Doc

    d = db.get(Doc, doc_id)
    return d


@mcp.tool()
def get_doc(doc_id: int) -> str:
    """Тело одного документа (markdown). Блоки :::ai-hide вырезаны — их содержимое
    недоступно ИИ by design. Ссылки [[task:ATL-42]] / [[vault:имя]] указывают на задачи
    и ресурсы доступов (без секретов)."""
    with mcp_session() as (db, principal):
        try:
            d = docs_svc.get_doc(db, principal, doc_id)
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"
        if d.hidden_from_ai:
            return "Документ скрыт от ИИ."
        links = ", ".join(f"[[{l['kind']}:{l['target']}]]" for l in docs_svc.links_of(db, d)) or "—"
        body = docs_svc.ai_safe_body(d.body)
        return f"{d.title}\n\n{body}\n\nссылки: {links}"


# --- Клиенты (заказчики) ----------------------------------------------------
@mcp.tool()
def list_clients() -> str:
    """Заказчики студии: сколько у каждого активных сайтов и сколько задач в работе.

    Карточка клиента несекретна (имя, контактное лицо, телефон/телеграм/почта).
    Пароли клиента лежат в модуле доступов, и туда у тебя доступа нет.
    """
    from app.services import clients as clients_svc

    with mcp_session() as (db, principal):
        stats = clients_svc.stats(db, principal)
        out = []
        for c in clients_svc.list_clients(db, principal):
            row = stats.get(c.id, {})
            flag = " [архив]" if c.is_archived else ""
            out.append(
                f"{c.id}: {c.name}{flag} | сайтов: {row.get('projects', 0)}, "
                f"открытых задач: {row.get('open_tasks', 0)}, "
                f"просрочено: {row.get('overdue_tasks', 0)}"
            )
        return "\n".join(out) or "клиентов нет"


@mcp.tool()
def get_client(client: str) -> str:
    """Карточка клиента (id или имя): контакты и все его проекты с прогрессом."""
    from app.services import clients as clients_svc

    with mcp_session() as (db, principal):
        try:
            c = clients_svc.resolve_client(db, principal, client)
            projects = clients_svc.projects_of(db, principal, c.id)
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"
        pstats = projects_svc.project_stats(db, principal)
        lines = [f"{c.name}" + (" [архив]" if c.is_archived else "")]
        contacts = [
            ("контакт", c.contact_person), ("телефон", c.phone),
            ("телеграм", c.telegram), ("почта", c.email),
        ]
        lines += [f"{label}: {value}" for label, value in contacts if value]
        if c.notes:
            lines.append(f"заметки: {c.notes}")
        lines.append("проекты:")
        for p in projects:
            st = pstats.get(p.id, {})
            done, total = st.get("done", 0), st.get("total", 0)
            over = st.get("overdue", 0)
            suffix = f", просрочено {over}" if over else ""
            arch = " [архив]" if p.is_archived else ""
            lines.append(f"- {p.key} {p.name}{arch}: {done}/{total} готово{suffix}")
        if not projects:
            lines.append("- пока ни одного")
        return "\n".join(lines)


# --- Шаблоны проектов («прилетело ТЗ → развернули проект») ------------------
@mcp.tool()
def list_project_templates() -> str:
    """Шаблоны проектов: slug, название, режим, сколько задач и полок под доступы.

    Шаблон — заготовка под типовой заказ (например «Сайт на заказ»): колонки доски,
    список задач с ролями и сроками, и пустые «полки» в модуле доступов
    (домен/хостинг/админка/репозиторий/контакты) — секретов в них нет.
    """
    from app.services import templates as tpl_svc

    with mcp_session() as (db, _principal):
        out = []
        for t in tpl_svc.list_templates(db):
            body = tpl_svc.body_of(t)
            n_tasks = _count_tasks(body.tasks)
            out.append(
                f"{t.slug} — {t.name} ({t.mode}) | задач: {n_tasks}, доступов: {len(body.resources)}"
            )
        return "\n".join(out) or "шаблонов нет"


def _count_tasks(nodes) -> int:
    return sum(1 + _count_tasks(n.children) for n in nodes)


@mcp.tool()
def get_project_template(template: str) -> str:
    """Содержимое шаблона (slug или id): колонки, задачи с ролями и сроками, доступы.

    Показывай это человеку как предпросмотр ПЕРЕД create_project_from_template.
    Смещения сроков (+N) считаются от даты старта проекта.
    """
    from app.services import templates as tpl_svc

    with mcp_session() as (db, _principal):
        try:
            tpl = tpl_svc.resolve_template(db, template)
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"
        body = tpl_svc.body_of(tpl)
        lines = [f"{tpl.slug} — {tpl.name} ({tpl.mode})", tpl.description or "", "колонки: "
                 + " / ".join(st.name for st in body.statuses)]

        def walk(nodes, depth=0):
            for n in nodes:
                role = f" [{n.role.value}]" if n.role else ""
                due = f" +{n.due_offset_days}д" if n.due_offset_days is not None else ""
                lines.append(f"{'  ' * depth}- {n.title}{role}{due}")
                walk(n.children, depth + 1)

        lines.append("задачи:")
        walk(body.tasks)
        if body.resources:
            lines.append("доступы (пустые полки):")
            for r in body.resources:
                roles = ", ".join(x.value for x in r.roles) or "все участники"
                lines.append(f"- {r.name} ({r.type.value}) → {roles}")
        return "\n".join(x for x in lines if x)


@mcp.tool()
def create_project_from_template(
    template: str,
    key: str,
    name: str,
    description: str = "",
    start_date: str | None = None,
    members_json: str | list | None = None,
    with_tasks: bool = True,
    with_resources: bool = True,
    mode: str | None = None,
    brief: str | None = None,
    client: str | None = None,
) -> str:
    """Создать проект по шаблону: задачи по ролям и срокам + полки под доступы.

    Нужен токен со scope admin. Аргументы: template — slug или id шаблона;
    key — ключ проекта (SITE42); name — название (обычно имя клиента/сайта);
    start_date — ISO-дата старта, от неё считаются сроки (по умолчанию сегодня);
    members_json — JSON вида [{"user": "Аня", "role": "designer"}] (роли:
    manager/designer/developer/content/member), по ним раздаются задачи;
    mode — simple|pro, по умолчанию режим шаблона; brief — текст ТЗ, он ляжет
    в проект документом «Техническое задание» (полезно: потом его же читаешь get_doc);
    client — заказчик: имя существующего клиента или нового (карточка заведётся сама).

    ВАЖНО: сначала покажи человеку предпросмотр (get_project_template) и дождись
    подтверждения — инструмент сразу создаёт проект и задачи.
    Секреты не создаются и не видны: полки доступов пустые, их заполняет человек.
    """
    import json as _json

    from app.schemas.template import ApplyTemplateIn, MemberRoleIn
    from app.services import templates as tpl_svc

    with mcp_session() as (db, principal):
        try:
            tpl = tpl_svc.resolve_template(db, template)
            raw_members = members_json
            if isinstance(raw_members, str):
                raw_members = _json.loads(raw_members)
            members = []
            for item in raw_members or []:
                user = tasks_svc.resolve_user(db, item.get("user") or item.get("user_id"))
                members.append(MemberRoleIn(user_id=user.id, role=item.get("role", "member")))
            client_id = None
            if client:
                from app.services import clients as clients_svc

                try:
                    client_id = clients_svc.resolve_client(db, principal, client).id
                except Exception:
                    client_id = None  # такого нет — создадим по имени ниже
            data = ApplyTemplateIn(
                key=key,
                name=name,
                description=description,
                mode=mode,
                start_date=date.fromisoformat(start_date) if start_date else None,
                members=members,
                with_tasks=with_tasks,
                with_resources=with_resources,
                brief=brief,
                client_id=client_id,
                client_name=None if client_id else client,
            )
            res = tpl_svc.apply_template(db, principal, tpl, data)
        except Exception as exc:
            return f"Ошибка: {_detail(exc)}"
        lines = [
            f"проект {res['project_key']} создан по шаблону «{tpl.name}»",
            f"задач: {len(res['task_refs'])} ({', '.join(res['task_refs'][:5])}"
            + (", ..." if len(res["task_refs"]) > 5 else "")
            + ")",
        ]
        if res["resources"]:
            lines.append(
                "полки под доступы (заполнит человек): "
                + ", ".join(r["name"] for r in res["resources"])
            )
        if res.get("brief_doc_id"):
            lines.append(f"ТЗ сохранено документом #{res['brief_doc_id']} в проекте")
        return "\n".join(lines)


from app.mcp.admin_tools import register_admin_tools

register_admin_tools(mcp)


# --- ASGI middleware: Bearer -> ContextVar ----------------------------------
def _with_bearer(app):
    async def wrapper(scope, receive, send):
        if scope["type"] == "http":
            token = None
            for k, v in scope.get("headers", []):
                if k == b"authorization":
                    val = v.decode("latin-1")
                    if val.lower().startswith("bearer "):
                        token = val[7:].strip()
                    break
            tok = set_current_token(token)
            try:
                await app(scope, receive, send)
            finally:
                reset_current_token(tok)
        else:
            await app(scope, receive, send)

    return wrapper


def build_asgi_app():
    return _with_bearer(mcp.streamable_http_app())


app = build_asgi_app()


def main() -> None:
    import uvicorn

    print(f"[{settings.app_name}] MCP-сервер (streamable-HTTP) на http://0.0.0.0:8765/mcp")
    uvicorn.run(app, host="0.0.0.0", port=8765)


if __name__ == "__main__":
    main()
