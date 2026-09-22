"""Создание таблиц в dev-режиме (без Alembic).

    python -m app.initdb

В проде используйте Alembic-миграции (см. alembic/).
"""

from __future__ import annotations

from sqlalchemy import text

from app.core.db import Base, engine
from app import models  # noqa: F401  — регистрирует все модели в metadata

from app.models.doc import DOCS_FTS_DDL

# Идемпотентные ALTER'ы для новых колонок в уже существующих таблицах
# (create_all не меняет существующие таблицы). Только PostgreSQL.
_ENSURE_COLUMNS = [
    "ALTER TABLE tasks ADD COLUMN IF NOT EXISTS start_date DATE",
    "ALTER TABLE tasks ADD COLUMN IF NOT EXISTS milestone_id INTEGER",
    "ALTER TABLE tasks ADD COLUMN IF NOT EXISTS estimate DOUBLE PRECISION",
    "ALTER TABLE projects ADD COLUMN IF NOT EXISTS mode VARCHAR(16) DEFAULT 'simple'",
    "ALTER TABLE project_members ADD COLUMN IF NOT EXISTS role VARCHAR(16) DEFAULT 'member'",
    "ALTER TABLE projects ADD COLUMN IF NOT EXISTS is_archived BOOLEAN DEFAULT FALSE",
    "ALTER TABLE projects ADD COLUMN IF NOT EXISTS client_id INTEGER REFERENCES clients(id) ON DELETE SET NULL",
]

# DDL, который нельзя выразить через create_all (генерируемые колонки/индексы)
_EXTRA_DDL = DOCS_FTS_DDL


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            for stmt in _ENSURE_COLUMNS + _EXTRA_DDL:
                conn.execute(text(stmt))
    _ensure_templates()
    print("Таблицы созданы/обновлены.")


def _ensure_templates() -> None:
    """Встроенные шаблоны проектов (идемпотентно, правки пользователя не трогаются)."""
    from app.core.db import SessionLocal
    from app.services.templates import ensure_builtin_templates

    db = SessionLocal()
    try:
        created = ensure_builtin_templates(db)
        db.commit()
        if created:
            print(f"Встроенных шаблонов добавлено: {created}")
    finally:
        db.close()


if __name__ == "__main__":
    init_db()
