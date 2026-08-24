from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import AuthPrincipal, require_auth
from app.services import attachments as attachments_svc

router = APIRouter(prefix="/attachments", tags=["attachments"])


@router.get("/{attachment_id}")
def download(
    attachment_id: int, _: AuthPrincipal = Depends(require_auth), db: Session = Depends(get_db)
) -> FileResponse:
    att, path = attachments_svc.get_attachment(db, attachment_id)
    return FileResponse(path, filename=att.filename, media_type=att.content_type)


@router.delete("/{attachment_id}", status_code=204)
def delete(
    attachment_id: int, _: AuthPrincipal = Depends(require_auth), db: Session = Depends(get_db)
) -> None:
    attachments_svc.delete_attachment(db, attachment_id)
