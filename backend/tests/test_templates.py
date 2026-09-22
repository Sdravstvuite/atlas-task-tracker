"""Шаблоны проектов: применение, редактирование, роли и доступы по ролям."""

from __future__ import annotations

import asyncio

from app.models.user import UserRole


def _seed_templates(db):
    from app.services.templates import ensure_builtin_templates

    ensure_builtin_templates(db)
    db.commit()


def _team(client, make_user, login, db):
    _seed_templates(db)
    admin = make_user("pm@example.com", "Менеджер", UserRole.admin)
    dev = make_user("dev@example.com", "Разработчик")
    designer = make_user("des@example.com", "Дизайнер")
    return admin, dev, designer, login("pm@example.com")


def _website_id(client, headers) -> int:
    tpls = client.get("/api/templates", headers=headers).json()
    return next(t["id"] for t in tpls if t["slug"] == "website")


def test_builtin_templates_available(client, make_user, login, db):
    _admin, _dev, _des, h = _team(client, make_user, login, db)
    tpls = client.get("/api/templates", headers=h).json()
    slugs = {t["slug"] for t in tpls}
    assert {"website", "landing", "support"} <= slugs
    website = next(t for t in tpls if t["slug"] == "website")
    assert website["is_builtin"] is True
    assert website["mode"] == "simple"  # simple-first: заказные сайты не требуют pro
    assert len(website["body"]["tasks"]) > 10
    assert website["body"]["resources"]


def test_apply_template_creates_tasks_roles_and_resources(client, make_user, login, db):
    admin, dev, designer, h = _team(client, make_user, login, db)
    tid = _website_id(client, h)

    r = client.post(
        f"/api/templates/{tid}/apply",
        headers=h,
        json={
            "key": "SITE1",
            "name": "Сайт пекарни",
            "start_date": "2026-01-01",
            "members": [
                {"user_id": dev["id"], "role": "developer"},
                {"user_id": designer["id"], "role": "designer"},
            ],
        },
    )
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["project_key"] == "SITE1"
    assert len(out["task_refs"]) > 10
    assert len(out["resources"]) == 5

    # колонки из шаблона, а не дефолтные
    project = client.get(f"/api/projects/{out['project_id']}", headers=h).json()
    assert [s["name"] for s in project["statuses"]] == [
        "To Do",
        "В работе",
        "На согласовании",
        "Готово",
    ]

    tasks = client.get(f"/api/tasks?project_id={out['project_id']}&limit=200", headers=h).json()
    by_assignee: dict[str, list[str]] = {}
    for t in tasks:
        by_assignee.setdefault(t["assignee"]["name"] if t["assignee"] else "—", []).append(t["title"])
    # задачи разошлись по ролям: дизайн — дизайнеру, вёрстка — разработчику
    assert any("макет" in x.lower() for x in by_assignee.get("Дизайнер", []))
    assert any("вёрстка" in x.lower() for x in by_assignee.get("Разработчик", []))
    # менеджером стал создатель проекта
    assert any("договор" in x.lower() for x in by_assignee.get("Менеджер", []))

    # сроки посчитаны от даты старта
    smeta = next(t for t in tasks if t["title"].startswith("Согласовать смету"))
    assert smeta["due_date"] == "2026-01-03"

    # участники с ролями видны в API
    members = client.get(f"/api/projects/{out['project_id']}/members", headers=h).json()
    roles = {m["name"]: m["project_role"] for m in members}
    assert roles == {"Менеджер": "manager", "Разработчик": "developer", "Дизайнер": "designer"}


def test_brief_is_saved_as_project_doc(client, make_user, login, db):
    """Текст ТЗ не теряется в почте — ложится документом в проект."""
    _admin, _dev, _des, h = _team(client, make_user, login, db)
    tid = _website_id(client, h)
    out = client.post(
        f"/api/templates/{tid}/apply",
        headers=h,
        json={
            "key": "SITE9",
            "name": "Сайт турагентства",
            "brief": "# ТЗ\n\nНужен сайт на 5 страниц, форма заявки, интеграция с CRM.",
        },
    ).json()
    assert out["brief_doc_id"]
    doc = client.get(f"/api/docs/{out['brief_doc_id']}", headers=h).json()
    assert doc["title"] == "Техническое задание"
    assert "интеграция с CRM" in doc["body"]
    assert doc["project_id"] == out["project_id"]


def test_role_grants_open_vault_to_project_members(client, make_user, login, db):
    """Ресурс проекта виден участнику по роли — без персонального гранта."""
    admin, dev, designer, h = _team(client, make_user, login, db)
    tid = _website_id(client, h)
    out = client.post(
        f"/api/templates/{tid}/apply",
        headers=h,
        json={
            "key": "SITE2",
            "name": "Сайт клиники",
            "members": [
                {"user_id": dev["id"], "role": "developer"},
                {"user_id": designer["id"], "role": "designer"},
            ],
        },
    ).json()

    dev_h = login("dev@example.com")
    des_h = login("des@example.com")
    dev_res = {r["name"] for r in client.get("/api/vault/resources", headers=dev_h).json()}
    des_res = {r["name"] for r in client.get("/api/vault/resources", headers=des_h).json()}

    # «все участники» — видно обоим; «только developer» — лишь разработчику
    assert "Домен — Сайт клиники" in dev_res
    assert "Домен — Сайт клиники" in des_res
    assert "Git-репозиторий — Сайт клиники" in dev_res
    assert "Git-репозиторий — Сайт клиники" not in des_res
    assert "Хостинг / сервер — Сайт клиники" not in des_res

    # и в разрезе проекта то же самое
    proj_res = client.get(
        f"/api/vault/projects/{out['project_id']}/resources", headers=des_h
    ).json()
    assert all("Git-репозиторий" not in r["name"] for r in proj_res)


def test_role_grant_follows_role_change(client, make_user, login, db):
    """Сменили человеку роль в проекте — доступы поменялись сами."""
    _admin, dev, designer, h = _team(client, make_user, login, db)
    tid = _website_id(client, h)
    out = client.post(
        f"/api/templates/{tid}/apply",
        headers=h,
        json={
            "key": "SITE3",
            "name": "Сайт студии",
            "members": [{"user_id": designer["id"], "role": "designer"}],
        },
    ).json()
    des_h = login("des@example.com")
    assert all(
        "Git-репозиторий" not in r["name"]
        for r in client.get("/api/vault/resources", headers=des_h).json()
    )

    r = client.patch(
        f"/api/projects/{out['project_id']}/members/{designer['id']}",
        headers=h,
        json={"role": "developer"},
    )
    assert r.status_code == 204, r.text
    assert any(
        "Git-репозиторий" in x["name"]
        for x in client.get("/api/vault/resources", headers=des_h).json()
    )

    # исключили из проекта — доступ пропал
    client.delete(f"/api/projects/{out['project_id']}/members/{designer['id']}", headers=h)
    assert client.get("/api/vault/resources", headers=des_h).json() == []


def test_vault_boundary_still_holds_for_tokens(client, make_user, login, db):
    """Шаблоны создают полки доступов, но ИИ-токен по-прежнему не видит Vault."""
    from app.models.user import User
    from app.schemas.token import TokenCreate, TokenScope
    from app.services import tokens as tokens_svc

    admin, _dev, _des, h = _team(client, make_user, login, db)
    _, token = tokens_svc.create_token(
        db, db.get(User, admin["id"]), TokenCreate(name="ai", scope=TokenScope.admin)
    )
    db.commit()
    token_h = {"Authorization": f"Bearer {token}"}
    tid = _website_id(client, h)

    # admin-токен МОЖЕТ развернуть проект по шаблону (это task-домен)
    r = client.post(
        f"/api/templates/{tid}/apply", headers=token_h, json={"key": "SITE4", "name": "Сайт кафе"}
    )
    assert r.status_code == 201, r.text
    # ...но в Vault ему по-прежнему 403, секретов он не увидит
    assert client.get("/api/vault/resources", headers=token_h).status_code == 403
    rid = r.json()["resources"][0]["id"]
    assert client.get(f"/api/vault/resources/{rid}/credentials", headers=token_h).status_code == 403


def test_personal_token_cannot_create_project(client, make_user, login, db):
    from app.models.user import User
    from app.schemas.token import TokenCreate
    from app.services import tokens as tokens_svc

    _admin, dev, _des, h = _team(client, make_user, login, db)
    _, token = tokens_svc.create_token(db, db.get(User, dev["id"]), TokenCreate(name="p"))
    db.commit()
    tid = _website_id(client, h)
    r = client.post(
        f"/api/templates/{tid}/apply",
        headers={"Authorization": f"Bearer {token}"},
        json={"key": "SITE5", "name": "Нельзя"},
    )
    assert r.status_code == 403


def test_template_editing(client, make_user, login, db):
    """Главное для менеджера: шаблон можно править, копировать и сбрасывать."""
    _admin, _dev, _des, h = _team(client, make_user, login, db)
    tid = _website_id(client, h)

    # правка тела
    body = {
        "statuses": [{"name": "Новые", "is_done": False}, {"name": "Сделано", "is_done": True}],
        "tasks": [{"title": "Позвонить клиенту", "role": "manager", "due_offset_days": 1}],
        "resources": [{"type": "domain", "name": "Домен {project}", "roles": ["developer"]}],
    }
    r = client.patch(f"/api/templates/{tid}", headers=h, json={"body": body, "name": "Наш сайт"})
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Наш сайт"

    out = client.post(
        f"/api/templates/{tid}/apply", headers=h, json={"key": "SITE6", "name": "Магазин"}
    ).json()
    assert len(out["task_refs"]) == 1
    project = client.get(f"/api/projects/{out['project_id']}", headers=h).json()
    assert [s["name"] for s in project["statuses"]] == ["Новые", "Сделано"]

    # встроенный шаблон не удаляется, но сбрасывается к исходному
    assert client.delete(f"/api/templates/{tid}", headers=h).status_code == 400
    reset = client.post(f"/api/templates/{tid}/reset", headers=h)
    assert reset.status_code == 200
    assert reset.json()["name"] == "Сайт на заказ"
    assert len(reset.json()["body"]["tasks"]) > 10

    # копия — отдельный шаблон, её можно удалять
    copy = client.post(f"/api/templates/{tid}/duplicate", headers=h)
    assert copy.status_code == 201
    assert copy.json()["slug"] == "website-copy"
    assert copy.json()["is_builtin"] is False
    assert client.delete(f"/api/templates/{copy.json()['id']}", headers=h).status_code == 204


def test_custom_template_from_scratch(client, make_user, login, db):
    _admin, _dev, _des, h = _team(client, make_user, login, db)
    r = client.post(
        "/api/templates",
        headers=h,
        json={
            "slug": "audit",
            "name": "Аудит сайта",
            "description": "Проверка чужого сайта",
            "body": {
                "statuses": [{"name": "To Do"}, {"name": "Готово", "is_done": True}],
                "tasks": [
                    {
                        "title": "Проверить скорость",
                        "role": "developer",
                        "children": [{"title": "Замерить LCP"}],
                    }
                ],
                "resources": [],
            },
        },
    )
    assert r.status_code == 201, r.text
    out = client.post(
        f"/api/templates/{r.json()['id']}/apply",
        headers=h,
        json={"key": "AUD1", "name": "Аудит пекарни", "with_resources": False},
    ).json()
    assert len(out["task_refs"]) == 2
    assert out["resources"] == []
    tasks = client.get(f"/api/tasks?project_id={out['project_id']}", headers=h).json()
    child = next(t for t in tasks if t["title"] == "Замерить LCP")
    assert child["parent"] == out["task_refs"][0]


def test_mcp_template_tools(client, make_user, login, db):
    """ИИ видит шаблоны и разворачивает проект по ТЗ — но только с admin-токеном."""
    from app.mcp.auth import reset_current_token, set_current_token
    from app.models.user import User
    from app.schemas.token import TokenCreate, TokenScope
    from app.services import tokens as tokens_svc

    admin, dev, _des, _h = _team(client, make_user, login, db)
    _, admin_token = tokens_svc.create_token(
        db, db.get(User, admin["id"]), TokenCreate(name="ai", scope=TokenScope.admin)
    )
    _, personal_token = tokens_svc.create_token(db, db.get(User, dev["id"]), TokenCreate(name="p"))
    db.commit()

    def call(name, args):
        from app.mcp.server import mcp

        result = asyncio.run(mcp.call_tool(name, args))
        if isinstance(result, tuple):
            result = result[0]
        if isinstance(result, dict):
            return str(result)
        return "\n".join(getattr(b, "text", "") or "" for b in result)

    tok = set_current_token(admin_token)
    try:
        listing = call("list_project_templates", {})
        assert "website" in listing and "Сайт на заказ" in listing

        preview = call("get_project_template", {"template": "website"})
        assert "Вёрстка страниц по макетам" in preview
        assert "[developer]" in preview

        created = call(
            "create_project_from_template",
            {
                "template": "website",
                "key": "SITE7",
                "name": "Сайт автосервиса",
                "start_date": "2026-03-01",
                "members_json": '[{"user": "Разработчик", "role": "developer"}]',
            },
        )
        assert "SITE7" in created and "задач:" in created
    finally:
        reset_current_token(tok)

    tok = set_current_token(personal_token)
    try:
        denied = call(
            "create_project_from_template",
            {"template": "website", "key": "SITE8", "name": "Нельзя"},
        )
        assert "Ошибка" in denied
    finally:
        reset_current_token(tok)
