from app.models.user import User
from app.models.token import TokenScope
from app.schemas.token import TokenCreate
from app.services import tokens as tokens_svc
from app.mcp.auth import set_current_token, reset_current_token
from test_mcp import _call, _setup


def _admin_token(db):
    user = db.query(User).filter_by(email="pavel@example.com").one()
    _, raw = tokens_svc.create_token(db, user, TokenCreate(name="admin", scope=TokenScope.admin))
    db.commit()
    return raw


def test_admin_metadata_and_safe_docs(client, make_user, login, db):
    personal, _, _, _ = _setup(client, make_user, login, db)
    h = login("pavel@example.com")
    c = client.post("/api/clients", headers=h, json={"name":"Before"}).json()
    assert c["id"]
    raw = _admin_token(db)
    tok = set_current_token(personal)
    try:
        assert "Ошибка" in _call("update_project", {"project":"ATL","name":"Denied"})
        assert "Ошибка" in _call("rename_current_user", {"name":"Denied"})
    finally:
        reset_current_token(tok)
    tok = set_current_token(raw)
    try:
        assert "New project" in _call("update_project", {"project":"ATL","name":"New project"})
        assert "New client" in _call("update_client", {"client":str(c["id"]),"name":"New client"})
        assert "Demo admin" in _call("rename_current_user", {"name":"Demo admin"})
        assert "Demo admin" in _call("whoami", {})
        assert "Ошибка" not in _call("create_doc", {"project":"ATL","title":"Brief","body":"Demo"})
        p = client.get("/api/projects", headers=h).json()[0]
        d = client.post("/api/docs", headers=h, json={"project_id":p["id"],"title":"Protected","body":"Visible\n:::ai-hide\nsecret\n:::"}).json()
        assert "Ошибка" in _call("update_doc", {"doc_id":d["id"],"body":"overwrite"})
        assert "secret" in client.get(f"/api/docs/{d['id']}",headers=h).json()["body"]
        d2 = client.post("/api/docs", headers=h, json={"project_id":p["id"],"title":"Hidden","hidden_from_ai":True}).json()
        assert "Ошибка" in _call("update_doc", {"doc_id":d2["id"],"title":"No"})
        d3 = client.post("/api/docs", headers=h, json={"project_id":p["id"],"title":"Normal"}).json()
        assert "Updated" in _call("update_doc", {"doc_id":d3["id"],"title":"Updated","body":"New text"})
        assert client.get(f"/api/docs/{d3['id']}",headers=h).json()["body"] == "New text"
    finally:
        reset_current_token(tok)


def test_bulk_atomic_preview_and_permissions(client, make_user, login, db):
    personal, _, t1, t4 = _setup(client, make_user, login, db)
    raw = _admin_token(db)
    h = login("pavel@example.com")
    ref = t1["ref"]
    def title():
        return client.get(f"/api/tasks/{ref}", headers=h).json()["title"]
    rows = [{"ref":ref,"title":"Updated"}, {"ref":t4["ref"],"status":"Готово"}]
    tok = set_current_token(personal)
    try:
        assert "Ошибка" in _call("bulk_update_tasks", {"project":"ATL","updates":rows,"dry_run":False})
    finally:
        reset_current_token(tok)
    tok = set_current_token(raw)
    try:
        assert "не сохранено" in _call("bulk_update_tasks", {"project":"ATL","updates":rows})
        assert title() == t1["title"]
        bad = rows + [{"ref":"ATL-999","title":"Missing"}]
        assert "Ошибка" in _call("bulk_update_tasks", {"project":"ATL","updates":bad,"dry_run":False})
        assert title() == t1["title"]
        assert "обновлено: 2" in _call("bulk_update_tasks", {"project":"ATL","updates":rows,"dry_run":False})
        assert title() == "Updated"
    finally:
        reset_current_token(tok)
