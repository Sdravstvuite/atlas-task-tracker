"""Пароли (bcrypt), JWT для веб-сессий, генерация/хеширование API-токенов."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import settings


# --- Пароли (bcrypt напрямую) -----------------------------------------------
def _pw_bytes(password: str) -> bytes:
    # bcrypt учитывает максимум 72 байта; длинные пароли безопасно усекаем.
    return password.encode("utf-8")[:72]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_pw_bytes(password), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(_pw_bytes(password), password_hash.encode("ascii"))
    except ValueError:
        return False


# --- JWT (веб-сессии людей) -------------------------------------------------
def create_access_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "type": "session",  # отличает сессию человека от API-токена
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.access_token_ttl_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


# --- API-токены (для ИИ через MCP) ------------------------------------------
def generate_api_token() -> tuple[str, str, str]:
    """Вернуть (полный_секрет, префикс_для_показа, sha256_хеш_для_хранения).

    Полный секрет показывается пользователю ОДИН раз при выпуске.
    В БД хранится только sha256-хеш и короткий префикс для распознавания.
    """
    raw = secrets.token_urlsafe(32)
    full = f"{settings.api_token_prefix}_{raw}"
    prefix = full[: len(settings.api_token_prefix) + 7]  # atk_ + 6 символов
    return full, prefix, hash_api_token(full)


def hash_api_token(full_token: str) -> str:
    return hashlib.sha256(full_token.encode("utf-8")).hexdigest()
