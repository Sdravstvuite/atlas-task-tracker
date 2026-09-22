"""Управление доступом к ресурсам Vault. Только администратор (веб-сессия)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import require_admin
from app.schemas.vault import AccessGrantIn, AccessGrantOut, RoleGrantIn, RoleGrantOut
from app.services import vault as vault_svc

router = APIRouter(prefix="/access", tags=["access"], dependencies=[Depends(require_admin)])


@router.get("/resources/{resource_id}/grants", response_model=list[AccessGrantOut])
def list_grants(resource_id: int, db: Session = Depends(get_db)) -> list[AccessGrantOut]:
    return [AccessGrantOut.model_validate(g) for g in vault_svc.list_grants(db, resource_id)]


@router.post("/resources/{resource_id}/grants", response_model=AccessGrantOut, status_code=201)
def grant_access(
    resource_id: int, data: AccessGrantIn, db: Session = Depends(get_db)
) -> AccessGrantOut:
    return AccessGrantOut.model_validate(
        vault_svc.grant_access(db, resource_id, data.user_id, data.permission)
    )


@router.delete("/resources/{resource_id}/grants/{user_id}", status_code=204)
def revoke_access(resource_id: int, user_id: int, db: Session = Depends(get_db)) -> None:
    vault_svc.revoke_access(db, resource_id, user_id)


# --- гранты по ролям проекта (главный способ для командной работы) ----------
@router.get("/resources/{resource_id}/role-grants", response_model=list[RoleGrantOut])
def list_role_grants(resource_id: int, db: Session = Depends(get_db)) -> list[RoleGrantOut]:
    return [RoleGrantOut.model_validate(g) for g in vault_svc.list_role_grants(db, resource_id)]


@router.post("/resources/{resource_id}/role-grants", response_model=RoleGrantOut, status_code=201)
def grant_role_access(
    resource_id: int, data: RoleGrantIn, db: Session = Depends(get_db)
) -> RoleGrantOut:
    return RoleGrantOut.model_validate(
        vault_svc.grant_role_access(db, resource_id, data.project_id, data.role, data.permission)
    )


@router.delete("/role-grants/{grant_id}", status_code=204)
def revoke_role_access(grant_id: int, db: Session = Depends(get_db)) -> None:
    vault_svc.revoke_role_access(db, grant_id)
