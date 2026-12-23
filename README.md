<div align="center">

# Atlas

**Self-hosted таск-трекер для веб-студий: задачи, доступы и документация в одном месте**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)

</div>

---

Пришло ТЗ на новый сайт — за минуту разворачиваете проект по шаблону: задачи
распределены по ролям со сроками, под доступы к хостингу и админке заведены
«полки», клиент привязан. Всё, что нужно команде, — в одном окне.

## Возможности

| Модуль | Что умеет |
|--------|-----------|
| 📋 **Задачи** | Канбан с drag-and-drop, список, таблица, календарь, Гант. Иерархия эпик → задача → подзадача, зависимости, связи, метки, вехи, оценки |
| 🧩 **Шаблоны проектов** | «ТЗ → проект за минуту»: колонки, задачи по ролям с относительными сроками, полки под доступы. Встроенные шаблоны и редактор |
| 👥 **Клиенты** | Карточка заказчика с контактами, все его сайты, прогресс и доступы на одной странице |
| 🔐 **Vault** | Зашифрованное хранилище логинов и паролей (AES-256-GCM). Доступ по персональным грантам и ролям в проекте |
| 📝 **Документация** | Markdown-вики с деревом и полнотекстовым поиском, ссылки `[[task:]]` и `[[vault:]]` |
| 🔔 **Коллаборация** | Комментарии, @упоминания, уведомления, история изменений |
| 🤖 **MCP API** | Управление задачами из ИИ-ассистента по токену — без доступа к секретам |

### Два режима проекта

| | Simple | Pro |
|---|:---:|:---:|
| Канбан, исполнители, сроки, метки | ✅ | ✅ |
| Эпики и подзадачи | — | ✅ |
| Вехи и story points | — | ✅ |
| Зависимости и связи | — | ✅ |
| Таблица и Гант | — | ✅ |

Режим переключается в настройках проекта в любой момент, данные не теряются.

## Безопасность

- **Vault изолирован от API-токенов.** Эндпоинты хранилища принимают только веб-сессию
  человека и отвечают `403` на любой API-токен.
- **MCP-процесс не получает мастер-ключ** — расшифровать секреты он не может физически.
- **Envelope-шифрование:** каждый секрет шифруется своим ключом, ключи — мастер-ключом из окружения.
- **Scope токенов:** `personal` — только свои задачи, `admin` — все.

## Стек

| Слой | Технологии |
|------|------------|
| Backend | FastAPI, SQLAlchemy 2.0, PostgreSQL 16, Pydantic |
| Frontend | React 18, Vite, TypeScript, React Query, Pragmatic drag-and-drop |
| Безопасность | JWT, bcrypt, cryptography (AES-256-GCM) |
| Интеграции | MCP-сервер (streamable HTTP) |
| Инфраструктура | Docker Compose |

## Быстрый старт

```bash
git clone https://github.com/Sdravstvuite/atlas-task-tracker.git
cd atlas-task-tracker

# мастер-ключ Vault и секрет JWT
export VAULT_MASTER_KEY="$(python3 -c 'import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())')"
export JWT_SECRET="$(openssl rand -hex 32)"

docker compose up --build
```

| Сервис | Адрес |
|--------|-------|
| Веб-интерфейс | http://localhost:5173 |
| REST API | http://localhost:8000 (Swagger: `/docs`) |
| MCP | http://localhost:8100/mcp |

При первом запуске создаются демо-данные. Вход: `admin@example.com` / `admin12345`.

> [!WARNING]
> Демо-пароли и значения по умолчанию в `docker-compose.yml` подходят только для
> локального запуска. Перед деплоем задайте свои `ADMIN_PASSWORD`, `JWT_SECRET`
> и пароль PostgreSQL.

<details>
<summary><b>Запуск без Docker</b></summary>

```bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m app.core.crypto keygen       # ключ → VAULT_MASTER_KEY в .env
python -m app.initdb && python -m app.seed
uvicorn app.main:app --reload --port 8000
python -m app.mcp.server               # MCP, в отдельном терминале

# frontend
cd ../frontend
npm install
VITE_API_BASE=http://localhost:8000/api npm run dev
```

</details>

## MCP API

Atlas предоставляет MCP-сервер, через который ИИ-ассистент работает с задачами:
разбирает ТЗ или транскрипт встречи в задачи, разворачивает проекты по шаблону,
находит задачи, блокирующие коллег. Подключение — в [`plugin/`](plugin/README.md).

| Группа | Инструменты |
|--------|-------------|
| Чтение | `whoami` `list_projects` `list_tasks` `get_task` `get_subtree` `find_my_blocking_tasks` `get_task_activity` `list_milestones` |
| Изменение | `create_task` `create_task_tree` `update_task` `move_task` `assign_task` `add_dependency` `add_relation` `add_comment` `create_milestone` |
| Документы | `list_docs` `get_doc` `search_docs` |
| Проекты и клиенты | `list_project_templates` `get_project_template` `create_project_from_template` `list_clients` `get_client` |

Ответы сжаты (одна задача — одна строка), фильтрация и обход графа зависимостей
выполняются на стороне сервера.


### Управление существующими проектами через MCP

- `update_project`, `update_client` — названия, описания и несекретные поля; ключи проектов и связи не меняются.
- `rename_current_user` — только отображаемое имя владельца текущего admin-токена; без смены логина, ролей и паролей.
- `list_project_members` — имена и роли участников без email.
- `create_doc`, `update_doc` — видимые ИИ документы; скрытые документы и скрытые фрагменты защищены от перезаписи.
- `bulk_update_tasks(project, updates, dry_run=true)` — до 100 изменений в одном проекте, включая статус, исполнитель, сроки и описание. Предпросмотр откатывает изменения; `dry_run=false` применяет их атомарно после подтверждения.

Все новые инструменты требуют администратора. Доступа к секретам Vault, управлению ролями и токенами нет.

## Структура проекта

```
backend/app/
├── core/        конфиг, БД, JWT, шифрование, зависимости авторизации
├── models/      SQLAlchemy-модели
├── schemas/     Pydantic-схемы
├── services/    бизнес-логика
├── api/         REST-роутеры
└── mcp/         MCP-сервер
frontend/src/
├── pages/       страницы приложения
├── components/  канбан, карточка задачи, представления
└── api/         клиент REST API
plugin/          конфиг MCP-подключения
docs/            дорожная карта
```

## Тесты

```bash
cd backend && pytest -q
```

Покрывают права доступа, границу безопасности Vault, шифрование, MCP-инструменты,
шаблоны и клиентов.

## Дорожная карта

План развития и статус фаз — в [docs/ROADMAP.md](docs/ROADMAP.md).
