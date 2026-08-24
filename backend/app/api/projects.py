from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import AuthPrincipal, require_admin, require_auth
from app.schemas.auth import UserOut
from app.schemas.project import ProjectCreate, ProjectMemberIn, ProjectOut, ProjectUpdate
from app.schemas.task import LabelCreate, LabelOut
from app.services import projects as projects_svc
from app.services import tasks as tasks_svc

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=list[ProjectOut])
def list_projects(
    principal: AuthPrincipal = Depends(require_auth), db: Session = Depends(get_db)
) -> list[ProjectOut]:
    return [ProjectOut.model_validate(p) for p in projects_svc.list_projects(db, principal)]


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


@router.get("/{project_id}/members", response_model=list[UserOut])
def list_members(
    project_id: int, _: AuthPrincipal = Depends(require_auth), db: Session = Depends(get_db)
) -> list[UserOut]:
    return [UserOut.model_validate(u) for u in projects_svc.list_members(db, project_id)]


@router.post("/{project_id}/members", status_code=204)
def add_member(
    project_id: int,
    data: ProjectMemberIn,
    _: AuthPrincipal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> None:
    projects_svc.add_member(db, project_id, data.user_id)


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
