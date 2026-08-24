from __future__ import annotations

from app.models.user import UserRole


def test_petya_scenario(client, make_user, login, db):
    from app.models.user import User

    pavel = make_user("pavel@example.com", "Павел", UserRole.admin)
    petya = make_user("petya@example.com", "Петя")
    admin_h = login("pavel@example.com")

    p = client.post("/api/projects", headers=admin_h, json={"key": "ATL", "name": "Atlas"}).json()
    prj, todo = p["id"], p["statuses"][0]["id"]

    # задачи Павла
    t1 = client.post(
        "/api/tasks", headers=admin_h,
        json={"project_id": prj, "title": "auth API", "assignee_id": pavel["id"], "status_id": todo},
    ).json()
    t2 = client.post(
        "/api/tasks", headers=admin_h,
        json={"project_id": prj, "title": "схема БД", "assignee_id": pavel["id"], "status_id": todo},
    ).json()
    # задача Пети
    t4 = client.post(
        "/api/tasks", headers=admin_h,
        json={"project_id": prj, "title": "фронт auth", "assignee_id": petya["id"], "status_id": todo},
    ).json()

    # t1 блокирует t4
    r = client.post("/api/tasks/dependencies", headers=admin_h,
                    json={"blocker": t1["ref"], "blocked": t4["ref"]})
    assert r.status_code == 204, r.text

    # проверим через сервис find_my_blocking_tasks под personal-принципалом Павла
    from app.core.deps import AuthPrincipal
    from app.models.token import TokenScope
    from app.services import tasks as tasks_svc

    principal = AuthPrincipal(user=db.get(User, pavel["id"]), auth_type="token",
                              token_scope=TokenScope.personal)
    blocking = tasks_svc.find_my_blocking_tasks(db, principal, "Петя")
    refs = {tasks_svc.task_ref(t) for t in blocking}
    assert refs == {t1["ref"]}  # только t1 блокирует открытую задачу Пети
    assert t2["ref"] not in refs


def test_delete_task(client, make_user, login):
    pavel = make_user("pavel@example.com", "Павел", UserRole.admin)
    petya = make_user("petya@example.com", "Петя")
    admin_h = login("pavel@example.com")
    petya_h = login("petya@example.com")

    p = client.post("/api/projects", headers=admin_h, json={"key": "ATL", "name": "Atlas"}).json()
    t = client.post("/api/tasks", headers=admin_h,
                    json={"project_id": p["id"], "title": "на удаление", "assignee_id": petya["id"]}).json()
    sub = client.post("/api/tasks", headers=admin_h,
                      json={"project_id": p["id"], "title": "подзадача", "parent": t["ref"]}).json()

    # не-админ не может удалить
    r = client.delete(f"/api/tasks/{t['ref']}", headers=petya_h)
    assert r.status_code == 403, r.text

    # админ удаляет; подзадача остаётся, отвязавшись от родителя
    assert client.delete(f"/api/tasks/{t['ref']}", headers=admin_h).status_code == 204
    assert client.get(f"/api/tasks/{t['ref']}", headers=admin_h).status_code == 404
    sub_after = client.get(f"/api/tasks/{sub['ref']}", headers=admin_h).json()
    assert sub_after["parent"] is None


def test_personal_cannot_move_others_task(client, make_user, login, db):
    from app.services import tokens as tokens_svc
    from app.schemas.token import TokenCreate
    from app.models.user import User

    pavel = make_user("pavel@example.com", "Павел", UserRole.admin)
    petya = make_user("petya@example.com", "Петя")
    admin_h = login("pavel@example.com")
    p = client.post("/api/projects", headers=admin_h, json={"key": "ATL", "name": "Atlas"}).json()
    prj = p["id"]
    todo, inprog = p["statuses"][0]["id"], p["statuses"][1]["id"]

    # задача Пети
    t = client.post("/api/tasks", headers=admin_h,
                    json={"project_id": prj, "title": "чужая", "assignee_id": petya["id"], "status_id": todo}).json()

    # personal-токен Пети
    _, petya_token = tokens_svc.create_token(db, db.get(User, petya["id"]), TokenCreate(name="p"))
    db.commit()
    petya_h = {"Authorization": f"Bearer {petya_token}"}

    # Петя двигает свою — ок
    ok = client.post(f"/api/tasks/{t['ref']}/move", headers=petya_h, json={"status_id": inprog})
    assert ok.status_code == 200

    # задача Павла
    tp = client.post("/api/tasks", headers=admin_h,
                     json={"project_id": prj, "title": "Павлова", "assignee_id": pavel["id"], "status_id": todo}).json()
    # Петя пытается двигать чужую — 403
    denied = client.post(f"/api/tasks/{tp['ref']}/move", headers=petya_h, json={"status_id": inprog})
    assert denied.status_code == 403


def test_hierarchy_progress_and_labels(client, make_user, login):
    make_user("pavel@example.com", "Павел", UserRole.admin)
    admin_h = login("pavel@example.com")
    p = client.post("/api/projects", headers=admin_h, json={"key": "ATL", "name": "Atlas"}).json()
    prj = p["id"]
    todo = p["statuses"][0]["id"]
    done = next(s["id"] for s in p["statuses"] if s["is_done"])

    epic = client.post("/api/tasks", headers=admin_h,
                       json={"project_id": prj, "title": "Эпик", "type": "epic", "status_id": todo}).json()
    assert epic["type"] == "epic"

    c1 = client.post("/api/tasks", headers=admin_h,
                     json={"project_id": prj, "title": "child1", "parent": epic["ref"], "status_id": todo}).json()
    c2 = client.post("/api/tasks", headers=admin_h,
                     json={"project_id": prj, "title": "child2", "parent": epic["ref"], "status_id": todo}).json()
    assert c1["parent"] == epic["ref"]

    client.post(f"/api/tasks/{c1['ref']}/move", headers=admin_h, json={"status_id": done})
    epic2 = client.get(f"/api/tasks/{epic['ref']}", headers=admin_h).json()
    assert set(epic2["children"]) == {c1["ref"], c2["ref"]}
    assert epic2["progress"] == 50

    bad = client.patch(f"/api/tasks/{epic['ref']}", headers=admin_h, json={"parent": c1["ref"]})
    assert bad.status_code == 400

    lab = client.post(f"/api/projects/{prj}/labels", headers=admin_h, json={"name": "backend"}).json()
    upd = client.patch(f"/api/tasks/{c2['ref']}", headers=admin_h, json={"label_ids": [lab["id"]]}).json()
    assert [l["name"] for l in upd["labels"]] == ["backend"]


def test_relations_activity_attachments(client, make_user, login):
    make_user("pavel@example.com", "Павел", UserRole.admin)
    admin_h = login("pavel@example.com")
    p = client.post("/api/projects", headers=admin_h, json={"key": "ATL", "name": "Atlas"}).json()
    prj, todo = p["id"], p["statuses"][0]["id"]

    a = client.post("/api/tasks", headers=admin_h, json={"project_id": prj, "title": "A", "status_id": todo}).json()
    b = client.post("/api/tasks", headers=admin_h, json={"project_id": prj, "title": "B", "status_id": todo}).json()

    # связь relates
    r = client.post("/api/tasks/relations", headers=admin_h,
                    json={"from_ref": a["ref"], "to_ref": b["ref"], "type": "relates"})
    assert r.status_code == 204
    ares = client.get(f"/api/tasks/{a['ref']}", headers=admin_h).json()
    assert any(rel["ref"] == b["ref"] for rel in ares["relations"])

    # активность: создание + связь
    act = client.get(f"/api/tasks/{a['ref']}/activity", headers=admin_h).json()
    kinds = {e["kind"] for e in act}
    assert "created" in kinds and "relation" in kinds

    # move -> активность moved
    inprog = p["statuses"][1]["id"]
    client.post(f"/api/tasks/{a['ref']}/move", headers=admin_h, json={"status_id": inprog})
    act2 = client.get(f"/api/tasks/{a['ref']}/activity", headers=admin_h).json()
    assert "moved" in {e["kind"] for e in act2}

    # вложение: upload + list + download
    up = client.post(f"/api/tasks/{a['ref']}/attachments", headers=admin_h,
                     files={"file": ("note.txt", b"hello world", "text/plain")})
    assert up.status_code == 201, up.text
    att_id = up.json()["id"]
    lst = client.get(f"/api/tasks/{a['ref']}/attachments", headers=admin_h).json()
    assert any(x["filename"] == "note.txt" for x in lst)
    dl = client.get(f"/api/attachments/{att_id}", headers=admin_h)
    assert dl.status_code == 200 and dl.content == b"hello world"


def test_milestones_and_estimates(client, make_user, login):
    make_user("pavel@example.com", "Павел", UserRole.admin)
    admin_h = login("pavel@example.com")
    p = client.post("/api/projects", headers=admin_h, json={"key": "ATL", "name": "Atlas"}).json()
    prj = p["id"]
    todo = p["statuses"][0]["id"]
    done = next(s["id"] for s in p["statuses"] if s["is_done"])

    ms = client.post(f"/api/projects/{prj}/milestones", headers=admin_h,
                     json={"name": "MVP", "due_date": "2026-09-01"}).json()
    assert ms["total_tasks"] == 0

    a = client.post("/api/tasks", headers=admin_h,
                    json={"project_id": prj, "title": "A", "status_id": todo,
                          "milestone_id": ms["id"], "estimate": 5}).json()
    b = client.post("/api/tasks", headers=admin_h,
                    json={"project_id": prj, "title": "B", "status_id": done,
                          "milestone_id": ms["id"], "estimate": 3}).json()
    assert a["milestone"]["name"] == "MVP" and a["estimate"] == 5

    lst = client.get(f"/api/projects/{prj}/milestones", headers=admin_h).json()
    m0 = lst[0]
    assert m0["total_tasks"] == 2 and m0["done_tasks"] == 1
    assert m0["total_points"] == 8 and m0["done_points"] == 3

    # снять веху (передаём null явно)
    upd = client.patch(f"/api/tasks/{a['ref']}", headers=admin_h, json={"milestone_id": None}).json()
    assert upd["milestone"] is None
    _ = b


def test_comments_and_notifications(client, make_user, login):
    make_user("pavel@example.com", "Павел", UserRole.admin)
    petya = make_user("petya@example.com", "Петя")
    admin_h = login("pavel@example.com")
    petya_h = login("petya@example.com")
    p = client.post("/api/projects", headers=admin_h, json={"key": "ATL", "name": "Atlas"}).json()
    prj, todo = p["id"], p["statuses"][0]["id"]

    # Павел создаёт задачу и назначает Петю -> Петя получает уведомление assigned
    t = client.post("/api/tasks", headers=admin_h,
                    json={"project_id": prj, "title": "A", "status_id": todo, "assignee_id": petya["id"]}).json()
    n = client.get("/api/notifications", headers=petya_h).json()
    assert any(x["kind"] == "assigned" and x["task_ref"] == t["ref"] for x in n)

    # Петя комментирует с @упоминанием Павла -> Павел получает mentioned
    c = client.post(f"/api/tasks/{t['ref']}/comments", headers=petya_h, json={"body": "готово, @Павел глянь"})
    assert c.status_code == 201
    cl = client.get(f"/api/tasks/{t['ref']}/comments", headers=admin_h).json()
    assert cl[0]["body"].startswith("готово")
    pn = client.get("/api/notifications", headers=admin_h).json()
    assert any(x["kind"] == "mentioned" for x in pn)

    # непрочитанные
    cnt = client.get("/api/notifications/unread_count", headers=petya_h).json()["count"]
    assert cnt >= 1
    client.post("/api/notifications/read_all", headers=petya_h)
    assert client.get("/api/notifications/unread_count", headers=petya_h).json()["count"] == 0


def test_issue_api_token_endpoint(client, make_user, login):
    make_user("pavel@example.com", "Павел", UserRole.admin)
    h = login("pavel@example.com")
    r = client.post("/api/tokens", headers=h, json={"name": "cli", "scope": "personal"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["token"].startswith("atk_") and body["scope"] == "personal"
    assert client.get("/api/tokens", headers=h).json()[0]["name"] == "cli"
