from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.models.token import TokenScope


class TokenCreate(BaseModel):
    name: str
    scope: TokenScope = TokenScope.personal
    expires_at: datetime | None = None


class TokenOut(BaseModel):
    id: int
    name: str
    token_prefix: str
    scope: TokenScope
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime | None

    model_config = {"from_attributes": True}


class TokenCreated(TokenOut):
    """Возвращается один раз при выпуске — содержит полный секрет."""

    token: str
