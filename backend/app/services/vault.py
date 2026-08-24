"""Сервис модуля доступов (Vault). Расшифровка секретов — ТОЛЬКО здесь и только
под сессией человека с правом доступа. В task-домен/MCP этот модуль не импортируется.
"""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import crypto
from app.models.user import User
from app.models.vault import (
    AccessPermission,
    Credential,
    ProjectResource,
    Resource,
    ResourceAccess,
)
from app.schemas.vault import CredentialCreate, ResourceCreate


# --- доступ -----------------------------------------------------------------
def _grant(db: Session, user_id: int, resource_id: int) -> ResourceAccess | None:
    return db.scalar(
        select(ResourceAccess).where(
            ResourceAccess.resource_id == resource_id, ResourceAccess.user_id == user_id
        )
    )


def can_read(db: Session, user: User, resource_id: int) -> bool:
    if user.is_admin:
        return True
    return _grant(db, user.id, resource_id) is not None


def can_manage(db: Session, user: User, resource_id: int) -> bool:
    if user.is_admin:
        return True
    g = _grant(db, user.id, resource_id)
    return g is not None and g.permission == AccessPermission.manage


def assert_read(db: Session, user: User, resource_id: int) -> None:
    if not can_read(db, user, resource_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нет доступа к этому ресурсу")


# --- ресурсы ----------------------------------------------------------------
def list_resources(db: Session, user: User) -> list[Resource]:
    stmt = select(Resource).order_by(Resource.name)
    if not user.is_admin:
        granted = select(ResourceAccess.resource_id).where(ResourceAccess.user_id == user.id)
        stmt = stmt.where(Resource.id.in_(granted))
    return list(db.scalars(stmt))


def get_resource(db: Session, user: User, resource_id: int) -> Resource:
    resource = db.get(Resource, resource_id)
    if resource is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ресурс не найден")
    assert_read(db, user, resource_id)
    return resource


def create_resource(db: Session, user: User, data: ResourceCreate) -> Resource:
    resource = Resource(
        type=data.type, name=data.name, notes=data.notes,
        parent_id=data.parent_id, created_by=user.id,
    )
    db.add(resource)
    db.flush()
    return resource


# --- секреты ----------------------------------------------------------------
def add_credential(db: Session, resource_id: int, data: CredentialCreate) -> Credential:
    if db.get(Resource, resource_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ресурс не найден")
    cred = Credential(
        resource_id=resource_id,
        label=data.label,
        encrypted_payload=crypto.encrypt_json(data.secret),  # шифруется здесь
    )
    db.add(cred)
    db.flush()
    return cred


def list_credentials(db: Session, user: User, resource_id: int) -> list[Credential]:
    get_resource(db, user, resource_id)  # проверка доступа
    return list(db.scalars(select(Credential).where(Credential.resource_id == resource_id)))


def reveal_credential(db: Session, user: User, credential_id: int) -> tuple[Credential, dict]:
    cred = db.get(Credential, credential_id)
    if cred is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Секрет не найден")
    assert_read(db, user, cred.resource_id)  # право доступа обязательно
    secret = crypto.decrypt_json(cred.encrypted_payload)  # расшифровка только тут
    return cred, secret


def update_credential(db: Session, credential_id: int, label: str | None, secret: dict | None) -> Credential:
    """Заменить метку и/или payload секрета (шифруем новый payload заново)."""
    cred = db.get(Credential, credential_id)
    if cred is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Секрет не найден")
    if label is not None:
        cred.label = label
    if secret is not None:
        cred.encrypted_payload = crypto.encrypt_json(secret)
    db.flush()
    return cred


def delete_credential(db: Session, credential_id: int) -> None:
    cred = db.get(Credential, credential_id)
    if cred is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Секрет не найден")
    db.delete(cred)
    db.flush()


def delete_resource(db: Session, resource_id: int) -> None:
    resource = db.get(Resource, resource_id)
    if resource is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ресурс не найден")
    # гранты, секреты и связи с проектами каскадируются (ondelete=CASCADE / delete-orphan);
    # дочерние ресурсы отвязываются (parent_id → SET NULL)
    db.delete(resource)
    db.flush()


# --- гранты доступа (только админ вызывает через роутер) ---------------------
def grant_access(db: Session, resource_id: int, user_id: int, permission: AccessPermission) -> ResourceAccess:
    if db.get(Resource, resource_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ресурс не найден")
    existing = _grant(db, user_id, resource_id)
    if existing:
        existing.permission = permission
        db.flush()
        return existing
    grant = ResourceAccess(resource_id=resource_id, user_id=user_id, permission=permission)
    db.add(grant)
    db.flush()
    return grant


def revoke_access(db: Session, resource_id: int, user_id: int) -> None:
    grant = _grant(db, user_id, resource_id)
    if grant:
        db.delete(grant)
        db.flush()


def list_grants(db: Session, resource_id: int) -> list[ResourceAccess]:
    return list(db.scalars(select(ResourceAccess).where(ResourceAccess.resource_id == resource_id)))


# --- связь с проектами ------------------------------------------------------
def link_project(db: Session, resource_id: int, project_id: int) -> None:
    exists = db.scalar(
        select(ProjectResource).where(
            ProjectResource.resource_id == resource_id, ProjectResource.project_id == project_id
        )
    )
    if exists:
        return
    db.add(ProjectResource(resource_id=resource_id, project_id=project_id))
    db.flush()


def resources_for_project(db: Session, user: User, project_id: int) -> list[Resource]:
    linked = select(ProjectResource.resource_id).where(ProjectResource.project_id == project_id)
    stmt = select(Resource).where(Resource.id.in_(linked)).order_by(Resource.name)
    if not user.is_admin:
        granted = select(ResourceAccess.resource_id).where(ResourceAccess.user_id == user.id)
        stmt = stmt.where(Resource.id.in_(granted))
    return list(db.scalars(stmt))
