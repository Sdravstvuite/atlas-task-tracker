from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class DocCreate(BaseModel):
    title: str
    body: str = ""
    project_id: int | None = None  # None → глобальный документ
    parent_id: int | None = None
    hidden_from_ai: bool = False


class DocUpdate(BaseModel):
    title: str | None = None
    body: str | None = None
    parent_id: int | None = None
    hidden_from_ai: bool | None = None


class DocLinkOut(BaseModel):
    kind: str  # task | resource | doc
    target: str


class DocOut(BaseModel):
    """Метаданные документа (без тела) — для списков и дерева."""

    id: int
    project_id: int | None
    parent_id: int | None
    title: str
    hidden_from_ai: bool
    updated_at: datetime

    model_config = {"from_attributes": True}


class DocFull(DocOut):
    """Документ целиком, с телом и ссылками."""

    body: str
    links: list[DocLinkOut] = []


class DocSearchHit(BaseModel):
    """Результат поиска: метаданные + сниппет вокруг совпадения."""

    id: int
    title: str
    project_id: int | None
    snippet: str
