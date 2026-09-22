"""Клиенты (заказчики): карточка, связь с проектами, видимость, MCP."""

from __future__ import annotations

import asyncio

from app.models.user import UserRole


def _setup(client, make_user, login, db):
    from app.services.templates import ensure_builtin_templates

    ensure_builtin_templates(db)
    db.commit()
    admin = make_user("pm@example.com", "Менеджер", UserRole.admin)
    dev = make_user("dev@example.com", "Разработчик")
    return admin, dev, login("pm@example.com")


def _website_id(client, h) -> int:
    return next(t["id"] for t in client.get("/api/templates", headers=h).json() if t["slug"] == "website")


def test_client_crud_and_project_link(client, make_user, login, db):
    _admin, _dev, h = _setup(client, make_user, login, db)

    r = client.post(
        "/api/clients",
        headers=h,
        json={
            "name": "Пекарня Колосок",
            "contact_person": "Ирина, директор",
            "phone": "+7 900 000-00-00",
            "telegram": "@kolosok",
            "email": "irina@kolosok.ru",
            "notes": "Платит по счёту, согласование через телеграм.",
        },
    )
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    assert r.json()["contact_person"] == "Ирина, директор"

    # второй клиент с тем же названием — конфликт
    assert client.post("/api/clients", headers=h, json={"name": "пекарня колосок"}).status_code == 409

    # проект привязывается к клиенту
    p = client.post(
        "/api/projects", headers=h, json={"key": "KOLOS", "name": "Сайт пекарни", "client_id": cid}
    ).json()
    assert p["client_id"] == cid
    assert [x["key"] for x in client.get(f"/api/clients/{cid}/projects", headers=h).json()] == ["KOLOS"]

    # правка карточки
    r = client.patch(f"/api/clients/{cid}", headers=h, json={"phone": "+7 900 111-11-11"})
    assert r.json()["phone"] == "+7 900 111-11-11"

    # отвязать проект от клиента (client_id = -1)
    assert client.patch(f"/api/projects/{p['id']}", headers=h, json={"client_id": -1}).json()["client_id"] is None
    assert client.get(f"/api/clients/{cid}/projects", headers=h).json() == []


def test_client_stats_counts_sites_and_overdue(client, make_user, login, db):
    _admin, _dev, h = _setup(client, make_user, login, db)
    cid = client.post("/api/clients", headers=h, json={"name": "Клиника Здоровье"}).json()["id"]
    p1 = client.post(
        "/api/projects", headers=h, json={"key": "MED1", "name": "Сайт", "client_id": cid}
    ).json()
    client.post(
        "/api/projects", headers=h, json={"key": "MED2", "name": "Лендинг", "client_id": cid}
    )
    client.post("/api/tasks", headers=h, json={"project_id": p1["id"], "title": "Вёрстка"})
    client.post(
        "/api/tasks",
        headers=h,
        json={"project_id": p1["id"], "title": "Просрочка", "due_date": "2020-01-01"},
    )

    row = next(c for c in client.get("/api/clients", headers=h).json() if c["id"] == cid)
    assert row["projects_count"] == 2
    assert row["open_tasks"] == 2
    assert row["overdue_tasks"] == 1


def test_client_visibility_follows_projects(client, make_user, login, db):
    """Участник видит только тех заказчиков, чьи проекты ему доступны."""
    _admin, dev, h = _setup(client, make_user, login, db)
    mine = client.post("/api/clients", headers=h, json={"name": "Мой клиент"}).json()["id"]
    other = client.post("/api/clients", headers=h, json={"name": "Чужой клиент"}).json()["id"]
    p = client.post(
        "/api/projects", headers=h, json={"key": "MINE", "name": "Сайт", "client_id": mine}
    ).json()
    client.post(
        "/api/projects", headers=h, json={"key": "OTHER", "name": "Сайт 2", "client_id": other}
    )
    client.post(f"/api/projects/{p['id']}/members", headers=h, json={"user_id": dev["id"], "role": "developer"})

    dev_h = login("dev@example.com")
    visible = [c["name"] for c in client.get("/api/clients", headers=dev_h).json()]
    assert visible == ["Мой клиент"]
    assert client.get(f"/api/clients/{other}", headers=dev_h).status_code == 403
    assert client.get(f"/api/clients/{mine}", headers=dev_h).status_code == 200
    # менять карточки может только админ
    assert client.patch(f"/api/clients/{mine}", headers=dev_h, json={"phone": "1"}).status_code == 403


def test_delete_client_keeps_projects(client, make_user, login, db):
    _admin, _dev, h = _setup(client, make_user, login, db)
    cid = client.post("/api/clients", headers=h, json={"name": "Бывший клиент"}).json()["id"]
    p = client.post(
        "/api/projects", headers=h, json={"key": "OLD", "name": "Сайт", "client_id": cid}
    ).json()

    assert client.delete(f"/api/clients/{cid}", headers=h).status_code == 204
    assert client.get(f"/api/clients/{cid}", headers=h).status_code == 404
    # проект остался, просто без заказчика
    assert client.get(f"/api/projects/{p['id']}", headers=h).json()["client_id"] is None


def test_apply_template_creates_client_by_name(client, make_user, login, db):
    """В потоке «прилетело ТЗ» карточка клиента заводится вместе с первым сайтом."""
    _admin, _dev, h = _setup(client, make_user, login, db)
    tid = _website_id(client, h)

    out = client.post(
        f"/api/templates/{tid}/apply",
        headers=h,
        json={"key": "TUR1", "name": "Сайт турагентства", "client_name": "Турагентство Вокруг света"},
    ).json()
    assert out["client_id"]
    clients = client.get("/api/clients", headers=h).json()
    assert any(c["name"] == "Турагентство Вокруг света" for c in clients)

    # второй сайт того же клиента — карточка не дублируется
    out2 = client.post(
        f"/api/templates/{tid}/apply",
        headers=h,
        json={"key": "TUR2", "name": "Лендинг тура", "client_name": "турагентство вокруг света"},
    ).json()
    assert out2["client_id"] == out["client_id"]
    assert len(client.get(f"/api/clients/{out['client_id']}/projects", headers=h).json()) == 2


def test_mcp_client_tools(client, make_user, login, db):
    from app.mcp.auth import reset_current_token, set_current_token
    from app.models.user import User
    from app.schemas.token import TokenCreate, TokenScope
    from app.services import tokens as tokens_svc

    admin, _dev, h = _setup(client, make_user, login, db)
    _, token = tokens_svc.create_token(
        db, db.get(User, admin["id"]), TokenCreate(name="ai", scope=TokenScope.admin)
    )
    db.commit()
    tid = _website_id(client, h)

    def call(name, args):
        from app.mcp.server import mcp

        result = asyncio.run(mcp.call_tool(name, args))
        if isinstance(result, tuple):
            result = result[0]
        if isinstance(result, dict):
            return str(result)
        return "\n".join(getattr(b, "text", "") or "" for b in result)

    tok = set_current_token(token)
    try:
        created = call(
            "create_project_from_template",
            {
                "template": "website",
                "key": "CAFE",
                "name": "Сайт кофейни",
                "client": "Кофейня На углу",
            },
        )
        assert "CAFE" in created

        listing = call("list_clients", {})
        assert "Кофейня На углу" in listing

        card = call("get_client", {"client": "Кофейня"})
        assert "CAFE" in card and "Сайт кофейни" in card

        # второй сайт тому же клиенту — по имени находится существующая карточка
        call(
            "create_project_from_template",
            {"template": "landing", "key": "CAFE2", "name": "Лендинг завтраков", "client": "Кофейня На углу"},
        )
        card = call("get_client", {"client": "Кофейня На углу"})
        assert "CAFE" in card and "CAFE2" in card
        assert len(client.get("/api/clients", headers=h).json()) == 1
    finally:
        reset_current_token(tok)
