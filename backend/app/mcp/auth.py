"""Аутентификация MCP-запросов по Bearer-токену через ContextVar.

Токен из заголовка Authorization кладётся ASGI-middleware в ContextVar на время
запроса; инструменты читают его и открывают сессию БД с нужным принципалом.

Здесь НЕТ и не может быть доступа к Vault — MCP-процесс работает только с
task-доменом (и в docker-compose даже не получает VAULT_MASTER_KEY).
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar

from app.core.db import SessionLocal
from app.core.deps import AuthPrincipal, authenticate_raw

_current_token: ContextVar[str | None] = ContextVar("mcp_current_token", default=None)


def set_current_token(token: str | None) -> object:
    return _current_token.set(token)


def reset_current_token(tok: object) -> None:
    _current_token.reset(tok)


class ToolAuthError(Exception):
    pass


@contextmanager
def mcp_session():
    """Контекст инструмента: (db, principal). Аутентифицирует текущий Bearer-токен."""
    raw = _current_token.get()
    if not raw:
        raise ToolAuthError("Не передан токен (заголовок Authorization: Bearer <token>).")
    db = SessionLocal()
    try:
        try:
            principal: AuthPrincipal = authenticate_raw(raw, db)
        except Exception as exc:  # HTTPException и пр. -> в текст для ИИ
            detail = getattr(exc, "detail", None) or str(exc)
            raise ToolAuthError(f"Аутентификация не удалась: {detail}")
        yield db, principal
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
