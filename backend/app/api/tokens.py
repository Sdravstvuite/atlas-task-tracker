from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import AuthPrincipal, require_session
from app.schemas.token import TokenCreate, TokenCreated, TokenOut
from app.services import tokens as tokens_svc

router = APIRouter(prefix="/tokens", tags=["tokens"])


@router.get("", response_model=list[TokenOut])
def list_tokens(
    principal: AuthPrincipal = Depends(require_session), db: Session = Depends(get_db)
) -> list[TokenOut]:
    return [TokenOut.model_validate(t) for t in tokens_svc.list_tokens(db, principal.user)]


@router.post("", response_model=TokenCreated, status_code=201)
def create_token(
    data: TokenCreate,
    principal: AuthPrincipal = Depends(require_session),
    db: Session = Depends(get_db),
) -> TokenCreated:
    token, full = tokens_svc.create_token(db, principal.user, data)
    # полный секрет (full) показывается один раз; собираем из метаданных + секрета
    return TokenCreated(**TokenOut.model_validate(token).model_dump(), token=full)


@router.delete("/{token_id}", status_code=204)
def revoke_token(
    token_id: int,
    principal: AuthPrincipal = Depends(require_session),
    db: Session = Depends(get_db),
) -> None:
    tokens_svc.revoke_token(db, principal.user, token_id)
