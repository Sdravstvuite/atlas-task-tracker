from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class ClientCreate(BaseModel):
    name: str
    contact_person: str = ""
    phone: str = ""
    telegram: str = ""
    email: str = ""
    notes: str = ""


class ClientUpdate(BaseModel):
    name: str | None = None
    contact_person: str | None = None
    phone: str | None = None
    telegram: str | None = None
    email: str | None = None
    notes: str | None = None
    is_archived: bool | None = None


class ClientOut(BaseModel):
    id: int
    name: str
    contact_person: str
    phone: str
    telegram: str
    email: str
    notes: str
    is_archived: bool
    created_at: datetime
    # сводка по всем сайтам клиента — чтобы список читался с одного взгляда
    projects_count: int = 0
    open_tasks: int = 0
    overdue_tasks: int = 0
