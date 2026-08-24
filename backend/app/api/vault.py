"""Роутеры Vault. ВСЕ эндпоинты требуют веб-сессию человека (require_session).

API-токен (ИИ) получает здесь 403 — это и есть граница «ИИ не видит секреты».
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import AuthPrincipal, require_admin, require_session
from app.models.vault import Credential
from app.schemas.vault import (
    CredentialCreate,
    CredentialMeta,
    CredentialReveal,
    CredentialUpdate,
    ProjectLinkIn,
    ResourceCreate,
    ResourceOut,
)
from app.services import vault as vault_svc

router = APIRouter(prefix="/vault", tags=["vault"])


@router.get("/resources", response_model=list[ResourceOut])
def list_resources(
    principal: AuthPrincipal = Depends(require_session), db: Session = Depends(get_db)
) -> list[ResourceOut]:
    return [ResourceOut.model_validate(r) for r in vault_svc.list_resources(db, principal.user)]


@router.post("/resources", response_model=ResourceOut, status_code=201)
def create_resource(
    data: ResourceCreate,
    principal: AuthPrincipal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ResourceOut:
    return ResourceOut.model_validate(vault_svc.create_resource(db, principal.user, data))


@router.get("/resources/{resource_id}", response_model=ResourceOut)
def get_resource(
    resource_id: int,
    principal: AuthPrincipal = Depends(require_session),
    db: Session = Depends(get_db),
) -> ResourceOut:
    return ResourceOut.model_validate(vault_svc.get_resource(db, principal.user, resource_id))


@router.post("/resources/{resource_id}/credentials", response_model=CredentialMeta, status_code=201)
def add_credential(
    resource_id: int,
    data: CredentialCreate,
    principal: AuthPrincipal = Depends(require_session),
    db: Session = Depends(get_db),
) -> CredentialMeta:
    # админ или manage-грант на ресурс
    if not vault_svc.can_manage(db, principal.user, resource_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нужны права manage или роль администратора")
    return CredentialMeta.model_validate(vault_svc.add_credential(db, resource_id, data))


@router.get("/resources/{resource_id}/credentials", response_model=list[CredentialMeta])
def list_credentials(
    resource_id: int,
    principal: AuthPrincipal = Depends(require_session),
    db: Session = Depends(get_db),
) -> list[CredentialMeta]:
    return [
        CredentialMeta.model_validate(c)
        for c in vault_svc.list_credentials(db, principal.user, resource_id)
    ]


@router.get("/credentials/{credential_id}/reveal", response_model=CredentialReveal)
def reveal_credential(
    credential_id: int,
    principal: AuthPrincipal = Depends(require_session),
    db: Session = Depends(get_db),
) -> CredentialReveal:
    cred, secret = vault_svc.reveal_credential(db, principal.user, credential_id)
    return CredentialReveal(
        id=cred.id,
        resource_id=cred.resource_id,
        label=cred.label,
        created_at=cred.created_at,
        secret=secret,
    )


@router.patch("/credentials/{credential_id}", response_model=CredentialMeta)
def update_credential(
    credential_id: int,
    data: CredentialUpdate,
    principal: AuthPrincipal = Depends(require_session),
    db: Session = Depends(get_db),
) -> CredentialMeta:
    cred = db.get(Credential, credential_id)
    if cred is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Секрет не найден")
    if not vault_svc.can_manage(db, principal.user, cred.resource_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нужны права manage или роль администратора")
    return CredentialMeta.model_validate(
        vault_svc.update_credential(db, credential_id, data.label, data.secret)
    )


@router.delete("/credentials/{credential_id}", status_code=204)
def delete_credential(
    credential_id: int,
    principal: AuthPrincipal = Depends(require_session),
    db: Session = Depends(get_db),
) -> None:
    cred = db.get(Credential, credential_id)
    if cred is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Секрет не найден")
    if not vault_svc.can_manage(db, principal.user, cred.resource_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нужны права manage или роль администратора")
    vault_svc.delete_credential(db, credential_id)


@router.delete("/resources/{resource_id}", status_code=204)
def delete_resource(
    resource_id: int,
    _: AuthPrincipal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> None:
    # удаление ресурса целиком — только админ (manage недостаточно)
    vault_svc.delete_resource(db, resource_id)


@router.post("/resources/{resource_id}/link", status_code=204)
def link_project(
    resource_id: int,
    data: ProjectLinkIn,
    _: AuthPrincipal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> None:
    vault_svc.link_project(db, resource_id, data.project_id)


@router.get("/projects/{project_id}/resources", response_model=list[ResourceOut])
def project_resources(
    project_id: int,
    principal: AuthPrincipal = Depends(require_session),
    db: Session = Depends(get_db),
) -> list[ResourceOut]:
    return [
        ResourceOut.model_validate(r)
        for r in vault_svc.resources_for_project(db, principal.user, project_id)
    ]
