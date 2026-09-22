"""Зависимости аутентификации и авторизации.

Граница безопасности проходит ЗДЕСЬ:
- require_auth      — любой аутентифицированный принципал (человек-сессия ИЛИ API-токен).
                     Используется в task-домене (и люди, и ИИ).
- require_session   — ТОЛЬКО веб-сессия человека. Используется в Vault и админке.
                     API-токен получает 403 — ИИ физически не может дотянуться до секретов.
- require_admin     — веб-сессия + роль admin.

API-токен авторизует только task-домен; его scope (personal/admin) влияет лишь на
объём прав внутри task-домена, но НЕ открывает Vault/управление пользователями.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.security import decode_access_token, hash_api_token
from app.models.token import ApiToken, TokenScope
from app.models.user import User

bearer = HTTPBearer(auto_error=False)


@dataclass
class AuthPrincipal:
    user: User
    auth_type: str  # "session" | "token"
    token_scope: TokenScope | None = None  # только для auth_type == "token"

    @property
    def is_session(self) -> bool:
        return self.auth_type == "session"

    @property
    def can_write_all_tasks(self) -> bool:
        """Может ли писать в любые задачи (не только свои)."""
        if self.is_session:
            return self.user.is_admin
        return self.token_scope == TokenScope.admin


def _authenticate(credentials: HTTPAuthorizationCredentials | None, db: Session) -> AuthPrincipal:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Требуется аутентификация")
    return authenticate_raw(credentials.credentials, db)


class AuthError(Exception):
    """Ошибка аутентификации вне HTTP-контекста (используется MCP-слоем)."""


def authenticate_raw(raw: str, db: Session) -> AuthPrincipal:
    """Аутентифицировать по «сырому» значению токена (Bearer). Переиспользуется MCP.

    API-токен → token-принципал; JWT → session-принципал.
    """
    # API-токен?
    if raw.startswith(f"{settings.api_token_prefix}_"):
        token = db.query(ApiToken).filter_by(token_hash=hash_api_token(raw)).one_or_none()
        if token is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный API-токен")
        if token.expires_at and token.expires_at < datetime.now(timezone.utc):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "API-токен истёк")
        user = db.get(User, token.user_id)
        if user is None or not user.is_active:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Пользователь неактивен")
        token.last_used_at = datetime.now(timezone.utc)
        return AuthPrincipal(user=user, auth_type="token", token_scope=token.scope)

    # Иначе — JWT веб-сессии
    try:
        payload = decode_access_token(raw)
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный или истёкший токен сессии")
    if payload.get("type") != "session":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный тип токена")
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Пользователь неактивен")
    return AuthPrincipal(user=user, auth_type="session")


def require_auth(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> AuthPrincipal:
    """Любой аутентифицированный принципал (человек или ИИ). Для task-домена."""
    return _authenticate(credentials, db)


def require_session(principal: AuthPrincipal = Depends(require_auth)) -> AuthPrincipal:
    """Только веб-сессия человека. Vault и админка. API-токен → 403."""
    if not principal.is_session:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Этот раздел доступен только человеку в веб-сессии; API-токены (ИИ) сюда не допускаются.",
        )
    return principal


def require_admin(principal: AuthPrincipal = Depends(require_session)) -> AuthPrincipal:
    """Веб-сессия + роль admin."""
    if not principal.user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Требуются права администратора")
    return principal


def require_admin_or_admin_token(
    principal: AuthPrincipal = Depends(require_auth),
) -> AuthPrincipal:
    """Админ-человек ИЛИ admin-токен (ИИ).

    Для операций уровня «создать проект из шаблона»: они принадлежат task-домену,
    и ИИ должен их уметь (развернуть проект по прилетевшему ТЗ). Vault это не
    открывает — секреты по-прежнему только через require_session.
    """
    if principal.is_session:
        if not principal.user.is_admin:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Требуются права администратора")
        return principal
    if principal.token_scope != TokenScope.admin:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Нужен API-токен со scope admin (personal-токен не может создавать проекты).",
        )
    return principal
