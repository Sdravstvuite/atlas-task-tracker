from __future__ import annotations

from app.models.user import UserRole


def _admin_and_token(client, make_user, login, db):
    from app.models.user import User
    from app.schemas.token import TokenCreate, TokenScope
    from app.services import tokens as tokens_svc

    admin = make_user("admin@example.com", "Админ", UserRole.admin)
    admin_h = login("admin@example.com")
    # admin-scope токен — даже он не должен пускать в Vault
    _, admin_token = tokens_svc.create_token(
        db, db.get(User, admin["id"]), TokenCreate(name="a", scope=TokenScope.admin)
    )
    db.commit()
    return admin, admin_h, {"Authorization": f"Bearer {admin_token}"}


def test_api_token_forbidden_in_vault(client, make_user, login, db):
    """Ключевая граница: любой API-токен (даже admin-scope) получает 403 в Vault."""
    _admin, admin_h, token_h = _admin_and_token(client, make_user, login, db)

    # создать ресурс сессией админа — ок
    r = client.post("/api/vault/resources", headers=admin_h,
                    json={"type": "server", "name": "prod-1"})
    assert r.status_code == 201, r.text
    rid = r.json()["id"]

    # тот же admin-scope API-ТОКЕН — 403 на всех vault-эндпоинтах
    assert client.get("/api/vault/resources", headers=token_h).status_code == 403
    assert client.get(f"/api/vault/resources/{rid}", headers=token_h).status_code == 403
    assert client.post(f"/api/vault/resources/{rid}/credentials", headers=token_h,
                       json={"label": "x", "secret": {"p": "1"}}).status_code == 403


def test_encrypt_roundtrip_and_reveal(client, make_user, login, db):
    _admin, admin_h, _token_h = _admin_and_token(client, make_user, login, db)
    rid = client.post("/api/vault/resources", headers=admin_h,
                      json={"type": "server", "name": "prod-1"}).json()["id"]

    secret = {"host": "10.0.0.5", "user": "root", "password": "s3cr3t", "ssh_key": "AAAA"}
    cred = client.post(f"/api/vault/resources/{rid}/credentials", headers=admin_h,
                       json={"label": "root SSH", "secret": secret})
    assert cred.status_code == 201
    cid = cred.json()["id"]
    # в метаданных секрета нет
    assert "secret" not in cred.json()

    # проверим, что в БД лежит зашифрованное, а не открытый текст
    from app.models.vault import Credential
    row = db.get(Credential, cid)
    assert "s3cr3t" not in row.encrypted_payload
    assert "password" not in row.encrypted_payload

    # reveal под сессией админа возвращает исходный секрет
    rev = client.get(f"/api/vault/credentials/{cid}/reveal", headers=admin_h)
    assert rev.status_code == 200
    assert rev.json()["secret"] == secret


def test_member_access_by_grant(client, make_user, login, db):
    _admin, admin_h, _token_h = _admin_and_token(client, make_user, login, db)
    member = make_user("bob@example.com", "Боб")
    member_h = login("bob@example.com")

    rid = client.post("/api/vault/resources", headers=admin_h,
                      json={"type": "domain", "name": "example.com"}).json()["id"]
    cid = client.post(f"/api/vault/resources/{rid}/credentials", headers=admin_h,
                      json={"label": "registrar", "secret": {"login": "a", "password": "b"}}).json()["id"]

    # без гранта — не видит ресурс и не может раскрыть секрет
    assert client.get(f"/api/vault/resources/{rid}", headers=member_h).status_code == 403
    assert client.get(f"/api/vault/credentials/{cid}/reveal", headers=member_h).status_code == 403
    assert client.get("/api/vault/resources", headers=member_h).json() == []

    # админ выдаёт грант read
    g = client.post(f"/api/access/resources/{rid}/grants", headers=admin_h,
                    json={"user_id": member["id"], "permission": "read"})
    assert g.status_code == 201

    # теперь видит и раскрывает
    assert client.get(f"/api/vault/resources/{rid}", headers=member_h).status_code == 200
    rev = client.get(f"/api/vault/credentials/{cid}/reveal", headers=member_h)
    assert rev.status_code == 200 and rev.json()["secret"]["login"] == "a"

    # member не может выдавать гранты (не админ)
    assert client.post(f"/api/access/resources/{rid}/grants", headers=member_h,
                       json={"user_id": member["id"], "permission": "manage"}).status_code == 403


def test_manage_grant_can_edit_credentials(client, make_user, login, db):
    """manage-грант: добавление/правка/удаление секретов своего ресурса; read — нет."""
    from app.models.user import UserRole

    admin = make_user("admin2@example.com", "Админ2", UserRole.admin)
    mgr = make_user("mgr@example.com", "Менеджер")
    admin_h = login("admin2@example.com")
    mgr_h = login("mgr@example.com")

    rid = client.post("/api/vault/resources", headers=admin_h,
                      json={"type": "server", "name": "mng-1"}).json()["id"]
    cid = client.post(f"/api/vault/resources/{rid}/credentials", headers=admin_h,
                      json={"label": "ssh", "secret": {"user": "root", "password": "a"}}).json()["id"]

    # без гранта manage не может ни добавить, ни править
    assert client.post(f"/api/vault/resources/{rid}/credentials", headers=mgr_h,
                       json={"label": "x", "secret": {}}).status_code == 403
    assert client.patch(f"/api/vault/credentials/{cid}", headers=mgr_h,
                        json={"label": "y"}).status_code == 403

    # read-грант тоже не даёт записи
    client.post(f"/api/access/resources/{rid}/grants", headers=admin_h,
                json={"user_id": mgr["id"], "permission": "read"})
    assert client.patch(f"/api/vault/credentials/{cid}", headers=mgr_h,
                        json={"label": "y"}).status_code == 403

    # manage-грант: может всё с секретами ресурса, но не удалить сам ресурс
    client.post(f"/api/access/resources/{rid}/grants", headers=admin_h,
                json={"user_id": mgr["id"], "permission": "manage"})
    assert client.post(f"/api/vault/resources/{rid}/credentials", headers=mgr_h,
                       json={"label": "db", "secret": {"p": "1"}}).status_code == 201
    assert client.patch(f"/api/vault/credentials/{cid}", headers=mgr_h,
                        json={"secret": {"user": "root", "password": "b"}}).status_code == 200
    assert client.delete(f"/api/vault/credentials/{cid}", headers=mgr_h).status_code == 204
    assert client.delete(f"/api/vault/resources/{rid}", headers=mgr_h).status_code == 403


def test_update_and_delete(client, make_user, login, db):
    _admin, admin_h, token_h = _admin_and_token(client, make_user, login, db)
    rid = client.post("/api/vault/resources", headers=admin_h,
                      json={"type": "server", "name": "tmp-1"}).json()["id"]
    cid = client.post(f"/api/vault/resources/{rid}/credentials", headers=admin_h,
                      json={"label": "ssh", "secret": {"user": "root", "password": "old"}}).json()["id"]

    # PATCH секрета: перешифровка payload
    r = client.patch(f"/api/vault/credentials/{cid}", headers=admin_h,
                     json={"secret": {"user": "root", "password": "new"}})
    assert r.status_code == 200
    assert client.get(f"/api/vault/credentials/{cid}/reveal", headers=admin_h).json()["secret"]["password"] == "new"
    # PATCH только метки
    assert client.patch(f"/api/vault/credentials/{cid}", headers=admin_h,
                        json={"label": "ssh-2"}).status_code == 200

    # DELETE: API-токен 403, сессия админа — ок
    assert client.delete(f"/api/vault/credentials/{cid}", headers=token_h).status_code == 403
    assert client.delete(f"/api/vault/credentials/{cid}", headers=admin_h).status_code == 204

    # DELETE ресурса каскадно уносит секреты и гранты
    client.post(f"/api/vault/resources/{rid}/credentials", headers=admin_h,
                json={"label": "x", "secret": {"p": "1"}})
    assert client.delete(f"/api/vault/resources/{rid}", headers=token_h).status_code == 403
    assert client.delete(f"/api/vault/resources/{rid}", headers=admin_h).status_code == 204
    assert client.get(f"/api/vault/resources/{rid}", headers=admin_h).status_code == 404
    from app.models.vault import Credential
    assert db.query(Credential).filter_by(resource_id=rid).count() == 0
