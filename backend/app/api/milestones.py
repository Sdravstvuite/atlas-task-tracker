from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import AuthPrincipal, require_auth
from app.schemas.milestone import MilestoneCreate, MilestoneOut, MilestoneUpdate
from app.services import milestones as ms_svc
from app.services import projects as projects_svc

router = APIRouter(tags=["milestones"])


@router.get("/projects/{project_id}/milestones", response_model=list[MilestoneOut])
def list_milestones(
    project_id: int, _: AuthPrincipal = Depends(require_auth), db: Session = Depends(get_db)
) -> list[MilestoneOut]:
    return [ms_svc.build_out(db, m) for m in ms_svc.list_milestones(db, project_id)]


@router.post("/projects/{project_id}/milestones", response_model=MilestoneOut, status_code=201)
def create_milestone(
    project_id: int,
    data: MilestoneCreate,
    _: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> MilestoneOut:
    projects_svc.get_project(db, project_id)
    return ms_svc.build_out(db, ms_svc.create_milestone(db, project_id, data))


@router.patch("/milestones/{milestone_id}", response_model=MilestoneOut)
def update_milestone(
    milestone_id: int,
    data: MilestoneUpdate,
    _: AuthPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> MilestoneOut:
    return ms_svc.build_out(db, ms_svc.update_milestone(db, milestone_id, data))


@router.delete("/milestones/{milestone_id}", status_code=204)
def delete_milestone(
    milestone_id: int, _: AuthPrincipal = Depends(require_auth), db: Session = Depends(get_db)
) -> None:
    ms_svc.delete_milestone(db, milestone_id)
