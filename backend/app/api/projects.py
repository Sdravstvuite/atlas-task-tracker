from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import AuthPrincipal, require_admin, require_auth
from app.schemas.auth import UserOut
from app.schemas.project import (
    ProjectCreate,
    ProjectMemberIn,
    ProjectMemberOut,
    ProjectMemberRoleIn,
    ProjectOut,
    ProjectUpdate,
)
from app.schemas.task import LabelCreate, LabelOut
from app.services import projects as projects_svc
from app.services import tasks as tasks_svc

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=list[ProjectOut])
def list_projects(
    principal: AuthPrincipal = Depends(require_auth), db: Session = Depends(get_db)
) -> list[ProjectOut]:
    return [ProjectOut.model_validate(p) for p in projects_svc.list_projects(db, principal)]


@router.get("/stats")
def project_stats(
    principal: AuthPrincipal = Depends(require_auth), db: Session = Depends(get_db)
) -> dict[int, dict]:
    """{project_id: {total, done, overdue}} — сводка для плиток на главной."""
    return projects_svc.project_stats(db, principal)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: int, _: AuthPrincipal = Depends(require_auth), db: Session = Depends(get_db)
) -> ProjectOut:
    return ProjectOut.model_validate(projects_svc.get_project(db, project_id))


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(
    data: ProjectCreate, _: AuthPrincipal = Depends(require_admin), db: Session = Depends(get_db)
) -> ProjectOut:
    return ProjectOut.model_validate(projects_svc.create_project(db, data))


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: int,
    data: ProjectUpdate,
    _: AuthPrincipal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ProjectOut:
    return ProjectOut.model_validate(projects_svc.update_project(db, project_id, data))


@router.delete("/{project_id}", status_code=204)
def delete_project(
    project_id: int,
    _: AuthPrincipal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> None:
    projects_svc.delete_project(db, project_id)


@router.get("/{project_id}/members", response_model=list[ProjectMemberOut])
def list_members(
    project_id: int, _: AuthPrincipal = Depends(require_auth), db: Session = Depends(get_db)
) -> list[ProjectMemberOut]:
    return [
        ProjectMemberOut(
            id=u.id,
            email=u.email,
            name=u.name,
            role=u.role.value,
            is_active=u.is_active,
            project_role=project_role,
        )
        for u, project_role in projects_svc.list_members(db, project_id)
    ]


@router.post("/{project_id}/members", status_code=204)
def add_member(
    project_id: int,
    data: ProjectMemberIn,
    _: AuthPrincipal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> None:
    projects_svc.add_member(db, project_id, data.user_id, data.role)


@router.patch("/{project_id}/members/{user_id}", status_code=204)
def set_member_role(
    project_id: int,
    user_id: int,
    data: ProjectMemberRoleIn,
    _: AuthPrincipal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> None:
    projects_svc.set_member_role(db, project_id, user_id, data.role)


@router.delete("/{project_id}/members/{user_id}", status_code=204)
def remove_member(
    project_id: int,
    user_id: int,
    _: AuthPrincipal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> None:
    projects_svc.remove_member(db, project_id, user_id)


@router.get("/{project_id}/labels", response_model=list[LabelOut])
def list_labels(
    project_id: int, _: AuthPrincipal = Depends(require_auth), db: Session = Depends(get_db)
) -> list[LabelOut]:
    return [LabelOut.model_validate(label) for label in tasks_svc.list_labels(db, project_id)]


@router.post("/{project_id}/labels", response_model=LabelOut, status_code=201)
def create_label(
    project_id: int,
    data: LabelCreate,
    _: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> LabelOut:
    projects_svc.get_project(db, project_id)  # 404 если нет
    return LabelOut.model_validate(tasks_svc.create_label(db, project_id, data.name, data.color))
