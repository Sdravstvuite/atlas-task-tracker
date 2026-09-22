"""Жизненный цикл проекта: архив и удаление (сайтов-заказов становится много)."""

from __future__ import annotations

from app.models.user import UserRole


def _admin(client, make_user, login):
    make_user("boss@example.com", "Босс", UserRole.admin)
    return login("boss@example.com")


def _project(client, h, key="SITE"):
    r = client.post("/api/projects", headers=h, json={"key": key, "name": "Сайт клиента"})
    assert r.status_code == 201, r.text
    return r.json()


def test_archive_hides_project_but_keeps_data(client, make_user, login, db):
    h = _admin(client, make_user, login)
    p = _project(client, h)
    client.post(
        "/api/tasks", headers=h, json={"project_id": p["id"], "title": "Сверстать главную"}
    )

    r = client.patch(f"/api/projects/{p['id']}", headers=h, json={"is_archived": True})
    assert r.status_code == 200
    assert r.json()["is_archived"] is True

    # проект и его задачи никуда не делись — только помечены
    assert client.get(f"/api/projects/{p['id']}", headers=h).json()["is_archived"] is True
    assert len(client.get(f"/api/tasks?project_id={p['id']}", headers=h).json()) == 1

    r = client.patch(f"/api/projects/{p['id']}", headers=h, json={"is_archived": False})
    assert r.json()["is_archived"] is False


def test_delete_project_removes_tasks(client, make_user, login, db):
    h = _admin(client, make_user, login)
    p = _project(client, h)
    client.post("/api/tasks", headers=h, json={"project_id": p["id"], "title": "Задача 1"})
    client.post("/api/tasks", headers=h, json={"project_id": p["id"], "title": "Задача 2"})

    assert client.delete(f"/api/projects/{p['id']}", headers=h).status_code == 204
    assert client.get(f"/api/projects/{p['id']}", headers=h).status_code == 404
    assert client.get(f"/api/tasks?project_id={p['id']}", headers=h).json() == []
    assert all(x["key"] != "SITE" for x in client.get("/api/projects", headers=h).json())


def test_delete_project_admin_only(client, make_user, login, db):
    h = _admin(client, make_user, login)
    p = _project(client, h)
    make_user("dev@example.com", "Разработчик")
    dev_h = login("dev@example.com")
    assert client.delete(f"/api/projects/{p['id']}", headers=dev_h).status_code == 403
    assert client.get(f"/api/projects/{p['id']}", headers=h).status_code == 200


def test_project_stats(client, make_user, login, db):
    h = _admin(client, make_user, login)
    p = _project(client, h)
    done_col = next(s for s in p["statuses"] if s["is_done"])
    client.post("/api/tasks", headers=h, json={"project_id": p["id"], "title": "Открытая"})
    client.post(
        "/api/tasks",
        headers=h,
        json={"project_id": p["id"], "title": "Просроченная", "due_date": "2020-01-01"},
    )
    client.post(
        "/api/tasks",
        headers=h,
        json={"project_id": p["id"], "title": "Готовая", "status_id": done_col["id"]},
    )

    stats = client.get("/api/projects/stats", headers=h).json()
    assert stats[str(p["id"])] == {"total": 3, "done": 1, "overdue": 1}
