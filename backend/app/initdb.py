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
]

# DDL, который нельзя выразить через create_all (генерируемые колонки/индексы)
_EXTRA_DDL = DOCS_FTS_DDL


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            for stmt in _ENSURE_COLUMNS + _EXTRA_DDL:
                conn.execute(text(stmt))
    print("Таблицы созданы/обновлены.")


if __name__ == "__main__":
    init_db()
