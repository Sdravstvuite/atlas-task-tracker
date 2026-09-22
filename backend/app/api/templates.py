"""Шаблоны проектов: чтение — всем аутентифицированным (в т.ч. ИИ),
редактирование — админу-человеку, создание проекта — админу или admin-токену.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import (
    AuthPrincipal,
    require_admin,
    require_admin_or_admin_token,
    require_auth,
)
from app.schemas.template import (
    ApplyTemplateIn,
    ApplyTemplateOut,
    TemplateCreate,
    TemplateOut,
    TemplateUpdate,
)
from app.services import templates as tpl_svc

router = APIRouter(prefix="/templates", tags=["templates"])


@router.get("", response_model=list[TemplateOut])
def list_templates(
    _: AuthPrincipal = Depends(require_auth), db: Session = Depends(get_db)
) -> list[TemplateOut]:
    return [TemplateOut.model_validate(t) for t in tpl_svc.list_templates(db)]


@router.get("/{template_id}", response_model=TemplateOut)
def get_template(
    template_id: int, _: AuthPrincipal = Depends(require_auth), db: Session = Depends(get_db)
) -> TemplateOut:
    return TemplateOut.model_validate(tpl_svc.get_template(db, template_id))


@router.post("", response_model=TemplateOut, status_code=201)
def create_template(
    data: TemplateCreate,
    principal: AuthPrincipal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TemplateOut:
    return TemplateOut.model_validate(tpl_svc.create_template(db, principal.user.id, data))


@router.patch("/{template_id}", response_model=TemplateOut)
def update_template(
    template_id: int,
    data: TemplateUpdate,
    _: AuthPrincipal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TemplateOut:
    return TemplateOut.model_validate(tpl_svc.update_template(db, template_id, data))


@router.delete("/{template_id}", status_code=204)
def delete_template(
    template_id: int, _: AuthPrincipal = Depends(require_admin), db: Session = Depends(get_db)
) -> None:
    tpl_svc.delete_template(db, template_id)


@router.post("/{template_id}/duplicate", response_model=TemplateOut, status_code=201)
def duplicate_template(
    template_id: int,
    principal: AuthPrincipal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TemplateOut:
    return TemplateOut.model_validate(tpl_svc.duplicate_template(db, template_id, principal.user.id))


@router.post("/{template_id}/reset", response_model=TemplateOut)
def reset_template(
    template_id: int, _: AuthPrincipal = Depends(require_admin), db: Session = Depends(get_db)
) -> TemplateOut:
    return TemplateOut.model_validate(tpl_svc.reset_builtin(db, template_id))


@router.post("/{template_id}/apply", response_model=ApplyTemplateOut, status_code=201)
def apply_template(
    template_id: int,
    data: ApplyTemplateIn,
    principal: AuthPrincipal = Depends(require_admin_or_admin_token),
    db: Session = Depends(get_db),
) -> ApplyTemplateOut:
    tpl = tpl_svc.get_template(db, template_id)
    return ApplyTemplateOut.model_validate(tpl_svc.apply_template(db, principal, tpl, data))
