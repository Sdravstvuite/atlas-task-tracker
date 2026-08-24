from __future__ import annotations

import asyncio

from app.models.user import UserRole


def _text(result) -> str:
    """Извлечь текст из результата call_tool (Sequence[ContentBlock] | dict)."""
    if isinstance(result, tuple):
        result = result[0]
    if isinstance(result, dict):
        return str(result)
    parts = []
    for block in result:
        t = getattr(block, "text", None)
        if t:
            parts.append(t)
    return "\n".join(parts)


def _call(name: str, args: dict) -> str:
    from app.mcp.server import mcp

    return _text(asyncio.run(mcp.call_tool(name, args)))


def _setup(client, make_user, login, db):
    from app.models.user import User
    from app.schemas.token import TokenCreate
    from app.services import tokens as tokens_svc

    pavel = make_user("pavel@example.com", "Павел", UserRole.admin)
    petya = make_user("petya@example.com", "Петя")
    admin_h = login("pavel@example.com")
    p = client.post("/api/projects", headers=admin_h, json={"key": "ATL", "name": "Atlas"}).json()
    prj, todo = p["id"], p["statuses"][0]["id"]

    t1 = client.post("/api/tasks", headers=admin_h,
                     json={"project_id": prj, "title": "auth API", "assignee_id": pavel["id"], "status_id": todo}).json()
    t4 = client.post("/api/tasks", headers=admin_h,
                     json={"project_id": prj, "title": "фронт", "assignee_id": petya["id"], "status_id": todo}).json()
    client.post("/api/tasks/dependencies", headers=admin_h, json={"blocker": t1["ref"], "blocked": t4["ref"]})

    _, pavel_token = tokens_svc.create_token(db, db.get(User, pavel["id"]), TokenCreate(name="pavel"))
    _, petya_token = tokens_svc.create_token(db, db.get(User, petya["id"]), TokenCreate(name="petya"))
    db.commit()
    return pavel_token, petya_token, t1, t4


def test_mcp_find_blocking_and_move(client, make_user, login, db):
    from app.mcp.auth import reset_current_token, set_current_token

    pavel_token, _petya_token, t1, _t4 = _setup(client, make_user, login, db)

    tok = set_current_token(pavel_token)
    try:
        out = _call("find_my_blocking_tasks", {"colleague": "Петя"})
        assert t1["ref"] in out
        # Павел (personal) двигает свою — ок
        moved = _call("move_task", {"ref": t1["ref"], "status": "Готово"})
        assert "Готово" in moved and "Ошибка" not in moved
    finally:
        reset_current_token(tok)


def test_mcp_personal_cannot_touch_others(client, make_user, login, db):
    from app.mcp.auth import reset_current_token, set_current_token

    _pavel_token, petya_token, t1, _t4 = _setup(client, make_user, login, db)

    tok = set_current_token(petya_token)
    try:
        # Петя пытается двигать задачу Павла (t1) — отказ
        out = _call("move_task", {"ref": t1["ref"], "status": "Готово"})
        assert "Ошибка" in out and "прав" in out
    finally:
        reset_current_token(tok)


def test_mcp_requires_token(client, make_user, login, db):
    _setup(client, make_user, login, db)
    # без токена: инструмент должен отказать (текстом об ошибке или исключением)
    try:
        out = _call("whoami", {})
        assert "токен" in out.lower() or "ошибка" in out.lower()
    except Exception as exc:
        assert "токен" in str(exc).lower() or "authorization" in str(exc).lower()
