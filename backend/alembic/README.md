# Alembic-миграции

В dev-режиме таблицы можно создать без миграций: `python -m app.initdb`.

Для продакшена используйте Alembic:

```bash
# сгенерировать первую миграцию по текущим моделям
alembic revision --autogenerate -m "init schema"
# применить
alembic upgrade head
```

URL БД берётся из `DATABASE_URL` (см. app/core/config.py), не из alembic.ini.
