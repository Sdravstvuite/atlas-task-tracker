# Atlas — командный таск-трекер с модулем доступов и AI-слоем

Таск-трекер для команд, удобный для работы ИИ. Три домена с жёсткой границей
безопасности:

1. **Задачи** — проекты, статусы (колонки доски), задачи и **граф зависимостей**
   («задача A блокирует задачу B»).
2. **Модуль доступов (Vault)** — централизованное зашифрованное хранилище серверов,
   доменов, хостинг-аккаунтов, людей (и их ТГ-аккаунтов). Один ресурс переиспользуется
   разными проектами; доступ per-user настраивает администрация.
3. **AI-слой (MCP)** — Claude Code подключается плагином с токеном и работает **только
   с задачами**. К секретам Vault у ИИ доступа нет.

## Ключевой принцип безопасности

- **Vault и MCP — непересекающиеся множества.** API-токен (ИИ) авторизует только
  task-домен. Любой запрос к Vault требует **веб-сессии человека** и отвергает
  API-токен (403). Граница проходит на уровне зависимости аутентификации
  (`require_session` vs `require_auth` в [backend/app/core/deps.py](backend/app/core/deps.py)).
- **Defense-in-depth:** MCP-процесс в `docker-compose.yml` даже не получает
  `VAULT_MASTER_KEY` — расшифровать секреты он физически не может.
- **Scope токена:** `personal` — ИИ меняет только свои задачи; `admin` — все.

## Стек

- Backend: **FastAPI + SQLAlchemy 2.0 + PostgreSQL** (синхронный, для надёжности
  self-hosted; на этом масштабе async не нужен).
- Секреты Vault: **envelope-шифрование** (AES-256-GCM, master-ключ из env),
  [backend/app/core/crypto.py](backend/app/core/crypto.py).
- AI: **MCP-сервер** (streamable-HTTP, Bearer=токен), [backend/app/mcp/server.py](backend/app/mcp/server.py).
- Frontend: **React + Vite + TypeScript** (kanban с drag-drop), каталог `frontend/`.
- Плагин Claude Code: каталог `plugin/`.

## Быстрый старт (Docker)

```bash
# сгенерировать master-ключ Vault
docker run --rm python:3.12-slim sh -c "pip -q install cryptography && python -c \"import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())\""

export VAULT_MASTER_KEY="<вставьте ключ>"
export JWT_SECRET="$(openssl rand -hex 32)"
docker compose up --build
```

- Web: http://localhost:5173 (демо-логин `admin@example.com` / `admin12345`)
- API: http://localhost:8000 (docs: `/docs`)
- MCP: http://localhost:8100/mcp

При старте backend прогоняет `initdb` + `seed` — создаётся демо-команда
(Павел-админ, Петя, Аня), проект `ATL` и задачи с зависимостями, и печатается
personal-токен Павла (см. логи контейнера `backend`).

## Локальный запуск (без Docker)

```bash
# --- backend ---
cd backend
python -m venv .venv && . .venv/Scripts/activate   # Windows; на *nix: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m app.core.crypto keygen                    # ключ -> в .env VAULT_MASTER_KEY
# (по умолчанию .env указывает на Postgres; для быстрой пробы можно
#  DATABASE_URL=sqlite+pysqlite:///./atlas_dev.db)
python -m app.initdb && python -m app.seed
uvicorn app.main:app --reload --port 8000           # API
python -m app.mcp.server                            # MCP (в отдельном терминале), порт 8765

# --- frontend ---
cd ../frontend
npm install
VITE_API_BASE=http://localhost:8000/api npm run dev
```

## Структура

```
backend/app/
  core/       config, db, security (JWT+пароли), crypto (envelope), deps (граница)
  models/     users, tokens, projects, statuses, tasks, dependencies, vault
  services/   бизнес-логика: users, tokens, projects, tasks, vault, serialize
  api/        REST: auth, users, tokens, projects, tasks, vault, access
  mcp/        MCP-сервер + инструменты для ИИ (только задачи)
frontend/src/ React SPA: login, доска, карточка, настройки проекта, vault, токены, админка
plugin/       Плагин Claude Code: manifest, .mcp.json, skill
```

## Оптимизация токенов ИИ

- Целевые инструменты со server-side фильтрацией: `list_tasks` (фильтры),
  `find_my_blocking_tasks` (граф считается в SQL, возвращается минимум).
- Компактная сериализация: одна задача = одна строка
  ([backend/app/services/serialize.py](backend/app/services/serialize.py)), короткие
  `KEY-NUMBER` ID, агрегаты (кол-во блокировок) в SQL, `get_task` — точечно.

## Тесты

```bash
cd backend && pytest -q
```

Покрывают: сценарий Пети (`find_my_blocking_tasks`), матрицу прав (personal не
двигает чужие задачи), MCP-инструменты, и **границу безопасности** (API-токен → 403
в Vault; шифрование round-trip; доступ к секретам только по грантам).

## Проверка сценариев ИИ

1. **Блокирующие задачи коллеги.** С personal-токеном Павла:
   `find_my_blocking_tasks("Петя")` → вернёт `ATL-1`, `ATL-2`. `move_task("ATL-1","Done")`
   работает; попытка тронуть чужую задачу → отказ.
2. **Транскрибация встречи.** Дайте Claude текст встречи и токен — задачи создаются/
   двигаются в рамках прав токена (personal — только свои, admin — любые).
3. **Граница.** Тем же токеном дёрните `/api/vault/resources` → `403`.
