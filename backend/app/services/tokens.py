from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import generate_api_token
from app.models.token import ApiToken, TokenScope
from app.models.user import User
from app.schemas.token import TokenCreate


def list_tokens(db: Session, user: User) -> list[ApiToken]:
    return list(db.scalars(select(ApiToken).where(ApiToken.user_id == user.id).order_by(ApiToken.id)))


def create_token(db: Session, user: User, data: TokenCreate) -> tuple[ApiToken, str]:
    """Выпустить токен. Возвращает (модель, полный_секрет).

    Только админ может выпустить admin-scope токен.
    """
    if data.scope == TokenScope.admin and not user.is_admin:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Только администратор может выпустить токен с admin-scope",
        )
    full, prefix, token_hash = generate_api_token()
    token = ApiToken(
        user_id=user.id,
        name=data.name,
        token_hash=token_hash,
        token_prefix=prefix,
        scope=data.scope,
        expires_at=data.expires_at,
    )
    db.add(token)
    db.flush()
    return token, full


def revoke_token(db: Session, user: User, token_id: int) -> None:
    token = db.get(ApiToken, token_id)
    if token is None or token.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Токен не найден")
    db.delete(token)
