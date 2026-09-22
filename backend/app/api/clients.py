"""Клиенты (заказчики). Чтение — всем аутентифицированным в пределах их проектов,
изменение — админу.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import AuthPrincipal, require_admin, require_auth
from app.schemas.client import ClientCreate, ClientOut, ClientUpdate
from app.schemas.project import ProjectOut
from app.services import clients as clients_svc

router = APIRouter(prefix="/clients", tags=["clients"])


def _out(client, stats: dict | None = None) -> ClientOut:
    row = stats or {}
    return ClientOut(
        id=client.id,
        name=client.name,
        contact_person=client.contact_person,
        phone=client.phone,
        telegram=client.telegram,
        email=client.email,
        notes=client.notes,
        is_archived=client.is_archived,
        created_at=client.created_at,
        projects_count=row.get("projects", 0),
        open_tasks=row.get("open_tasks", 0),
        overdue_tasks=row.get("overdue_tasks", 0),
    )


@router.get("", response_model=list[ClientOut])
def list_clients(
    principal: AuthPrincipal = Depends(require_auth), db: Session = Depends(get_db)
) -> list[ClientOut]:
    stats = clients_svc.stats(db, principal)
    return [_out(c, stats.get(c.id)) for c in clients_svc.list_clients(db, principal)]


@router.get("/{client_id}", response_model=ClientOut)
def get_client(
    client_id: int,
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> ClientOut:
    client = clients_svc.get_client(db, principal, client_id)
    return _out(client, clients_svc.stats(db, principal).get(client_id))


@router.get("/{client_id}/projects", response_model=list[ProjectOut])
def client_projects(
    client_id: int,
    principal: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> list[ProjectOut]:
    return [
        ProjectOut.model_validate(p) for p in clients_svc.projects_of(db, principal, client_id)
    ]


@router.post("", response_model=ClientOut, status_code=201)
def create_client(
    data: ClientCreate,
    principal: AuthPrincipal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ClientOut:
    return _out(clients_svc.create_client(db, principal.user.id, data))


@router.patch("/{client_id}", response_model=ClientOut)
def update_client(
    client_id: int,
    data: ClientUpdate,
    _: AuthPrincipal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ClientOut:
    return _out(clients_svc.update_client(db, client_id, data))


@router.delete("/{client_id}", status_code=204)
def delete_client(
    client_id: int, _: AuthPrincipal = Depends(require_admin), db: Session = Depends(get_db)
) -> None:
    clients_svc.delete_client(db, client_id)
