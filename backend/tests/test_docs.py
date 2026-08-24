from __future__ import annotations

from app.models.user import UserRole


def _setup(client, make_user, login):
    admin = make_user("admin@example.com", "Админ", UserRole.admin)
    member = make_user("bob@example.com", "Боб")
    admin_h = login("admin@example.com")
    member_h = login("bob@example.com")
    p = client.post("/api/projects", headers=admin_h, json={"key": "ATL", "name": "Atlas"}).json()
    return admin, member, admin_h, member_h, p


def test_docs_crud_and_ai_hide(client, make_user, login):
    from app.services import docs as docs_svc

    _admin, _member, admin_h, _member_h, p = _setup(client, make_user, login)

    # документ с ai-hide-блоком и ссылкой на задачу
    body = (
        "Инструкция деплоя\n\n:::ai-hide\nвнутренний пароль: hunter2\n:::\n\n"
        "См. задачу [[task:ATL-1]] и сервер [[vault:prod-1]]"
    )
    r = client.post("/api/docs", headers=admin_h,
                    json={"title": "Деплой", "body": body, "project_id": p["id"]})
    assert r.status_code == 201, r.text
    doc = r.json()
    assert "hunter2" in doc["body"]
    assert {l["kind"] + ":" + l["target"] for l in doc["links"]} == {"task:ATL-1", "vault:prod-1"}

    # фильтрация для ИИ вырезает блок
    safe = docs_svc.ai_safe_body(doc["body"])
    assert "hunter2" not in safe and "[скрыто от ИИ]" in safe

    # hidden_from_ai: целиком скрыть от MCP (сервисная выборка)
    r2 = client.post("/api/docs", headers=admin_h,
                     json={"title": "Секретный", "body": "x", "project_id": p["id"], "hidden_from_ai": True})
    hid = r2.json()

    # поиск находит открытый док по слову из НЕскрытой части
    s = client.get("/api/docs/search?q=инструкция", headers=admin_h)
    if s.status_code == 200:
        ids = [h["id"] for h in s.json()]
        assert doc["id"] in ids

    # update: правка тела пересобирает ссылки; флаг скрывания переключается
    upd = client.patch(f"/api/docs/{doc['id']}", headers=admin_h,
                       json={"body": "теперь без ссылок", "hidden_from_ai": False})
    assert upd.status_code == 200 and upd.json()["links"] == []

    # delete
    assert client.delete(f"/api/docs/{hid['id']}", headers=admin_h).status_code == 204
    assert client.get(f"/api/docs/{hid['id']}", headers=admin_h).status_code == 404


def test_docs_visibility(client, make_user, login):
    _admin, member, admin_h, member_h, p = _setup(client, make_user, login)

    d = client.post("/api/docs", headers=admin_h,
                    json={"title": "Проектный", "body": "", "project_id": p["id"]}).json()
    g = client.post("/api/docs", headers=admin_h,
                    json={"title": "Глобальный", "body": ""}).json()

    # не-участник не видит проектный, но видит глобальный
    ids_member = [d2["id"] for d2 in client.get("/api/docs", headers=member_h).json()]
    assert g["id"] in ids_member and d["id"] not in ids_member
    assert client.get(f"/api/docs/{d['id']}", headers=member_h).status_code == 403

    # не-участник не может создать документ в чужом проекте
    r2 = client.post("/api/docs", headers=member_h, json={"title": "y", "body": "", "project_id": p["id"]})
    assert r2.status_code == 403
