"""Встроенные шаблоны проектов (поставка).

Это именно ЗАГОТОВКИ: менеджер правит их под свою студию прямо в интерфейсе
(«Шаблоны» → редактор), делает копии под разные типы заказов, а сломав —
жмёт «Сбросить к исходному». Здесь лежит только исходный вид.

Смещения сроков (start/due_offset_days) считаются от даты старта проекта,
которую указывают при создании.
"""

from __future__ import annotations

# Колонки для заказной разработки: отдельная колонка под ожидание клиента —
# в вебе это самая частая причина простоя задачи.
_CLIENT_STATUSES = [
    {"name": "To Do", "is_done": False},
    {"name": "В работе", "is_done": False},
    {"name": "На согласовании", "is_done": False},
    {"name": "Готово", "is_done": True},
]


def _task(title, role=None, due=None, start=None, desc="", priority="medium"):
    node = {"title": title, "description": desc, "priority": priority, "type": "task"}
    if role:
        node["role"] = role
    if start is not None:
        node["start_offset_days"] = start
    if due is not None:
        node["due_offset_days"] = due
    return node


WEBSITE_TASKS = [
    # --- договор и деньги (менеджер) ---
    _task("Согласовать смету и сроки", "manager", due=2, priority="high",
          desc="Оценить объём по ТЗ, посчитать стоимость, согласовать с клиентом."),
    _task("Подписать договор", "manager", due=5, priority="high"),
    _task("Получить предоплату", "manager", due=7, priority="high"),
    # --- разбор ТЗ ---
    _task("Разобрать ТЗ и собрать вопросы клиенту", "manager", due=3, priority="high",
          desc="Что непонятно, чего не хватает, какие есть ограничения. "
               "Ответы клиента сложить в описание проекта или в документ."),
    _task("Согласовать структуру сайта (карта страниц)", "manager", due=6),
    _task("Собрать материалы от клиента (тексты, фото, логотип, брендбук)", "manager", due=10,
          desc="Обычно самое узкое место проекта — начинать выбивать сразу."),
    # --- дизайн ---
    _task("Прототип ключевых страниц", "designer", start=5, due=10),
    _task("Дизайн-макеты: десктоп", "designer", start=10, due=17),
    _task("Дизайн-макеты: мобильная версия", "designer", start=14, due=19),
    _task("Согласовать макеты с клиентом", "manager", start=19, due=21, priority="high"),
    # --- инфраструктура и доступы ---
    _task("Зарегистрировать или принять домен", "developer", due=12,
          desc="Логины от регистратора внести в «Доступы» проекта."),
    _task("Настроить хостинг/сервер и SSL", "developer", start=12, due=15),
    _task("Создать репозиторий и базовый деплой", "developer", start=12, due=15),
    _task("Внести все доступы в «Доступы проекта»", "manager", start=12, due=16, priority="high",
          desc="Домен, хостинг, админка, репозиторий, почта. Без этого проект "
               "нельзя передать другому разработчику."),
    # --- разработка ---
    _task("Вёрстка страниц по макетам", "developer", start=21, due=32),
    _task("Адаптив и кроссбраузерная проверка", "developer", start=30, due=35),
    _task("Подключить CMS / бэкенд", "developer", start=25, due=35),
    _task("Формы обратной связи и приём заявок", "developer", start=33, due=37,
          desc="Проверить, что письма реально доходят до клиента."),
    # --- контент ---
    _task("Наполнить страницы контентом", "content", start=35, due=42),
    # --- приёмка и запуск ---
    _task("Внутреннее тестирование и правки", "developer", start=42, due=46),
    _task("Приёмка клиентом и правки по замечаниям", "manager", start=46, due=50, priority="high"),
    _task("Выпуск на боевой домен", "developer", start=50, due=52, priority="high"),
    _task("Проверка после запуска (формы, скорость, индексация)", "developer", start=52, due=54),
    _task("Передать доступы клиенту и закрыть договор (акт, оплата)", "manager", due=56,
          priority="high"),
]

WEBSITE_RESOURCES = [
    {"type": "domain", "name": "Домен — {project}", "roles": [],
     "notes": "Регистратор, логин, где продлевать. Заполнить, когда домен появится."},
    {"type": "hosting_account", "name": "Хостинг / сервер — {project}", "roles": ["developer", "manager"],
     "notes": "Панель хостинга или SSH, FTP, база данных."},
    {"type": "service", "name": "Админка сайта — {project}", "roles": [],
     "notes": "Адрес админки CMS и учётка."},
    {"type": "service", "name": "Git-репозиторий — {project}", "roles": ["developer"],
     "notes": "Ссылка на репозиторий и доступ."},
    {"type": "person", "name": "Контактное лицо клиента — {project}", "roles": [],
     "notes": "Имя, телефон, телеграм, почта. Кто принимает решения по проекту."},
]

LANDING_TASKS = [
    _task("Согласовать смету и получить предоплату", "manager", due=2, priority="high"),
    _task("Разобрать ТЗ, собрать материалы клиента", "manager", due=4, priority="high"),
    _task("Дизайн-макет лендинга", "designer", start=3, due=9),
    _task("Согласовать макет с клиентом", "manager", start=9, due=11),
    _task("Домен, хостинг, доступы", "developer", due=11,
          desc="Внести логины в «Доступы» проекта."),
    _task("Вёрстка и адаптив", "developer", start=11, due=18),
    _task("Формы заявок и аналитика", "developer", start=17, due=20),
    _task("Тест, правки, запуск", "developer", start=20, due=23, priority="high"),
    _task("Сдать клиенту и закрыть оплату", "manager", due=25, priority="high"),
]

LANDING_RESOURCES = [
    {"type": "domain", "name": "Домен — {project}", "roles": [], "notes": ""},
    {"type": "hosting_account", "name": "Хостинг — {project}", "roles": ["developer", "manager"], "notes": ""},
    {"type": "service", "name": "Админка сайта — {project}", "roles": [], "notes": ""},
    {"type": "person", "name": "Контактное лицо клиента — {project}", "roles": [], "notes": ""},
]

SUPPORT_TASKS = [
    _task("Принять сайт на поддержку: собрать все доступы", "manager", due=3, priority="high"),
    _task("Снять бэкап и проверить, что он восстанавливается", "developer", due=5, priority="high"),
    _task("Проверить обновления CMS и плагинов", "developer", due=7),
    _task("Настроить мониторинг доступности", "developer", due=7),
    _task("Согласовать регламент и часы поддержки", "manager", due=5),
]

SUPPORT_RESOURCES = [
    {"type": "domain", "name": "Домен — {project}", "roles": [], "notes": ""},
    {"type": "hosting_account", "name": "Хостинг / сервер — {project}", "roles": ["developer", "manager"], "notes": ""},
    {"type": "service", "name": "Админка сайта — {project}", "roles": [], "notes": ""},
    {"type": "person", "name": "Контактное лицо клиента — {project}", "roles": [], "notes": ""},
]

BUILTIN_TEMPLATES = [
    {
        "slug": "website",
        "name": "Сайт на заказ",
        "description": "Полный цикл: договор → ТЗ → дизайн → инфраструктура → разработка → "
                       "контент → приёмка → запуск. Плюс полки под доступы клиента.",
        "mode": "simple",
        "body": {
            "statuses": _CLIENT_STATUSES,
            "tasks": WEBSITE_TASKS,
            "resources": WEBSITE_RESOURCES,
        },
    },
    {
        "slug": "landing",
        "name": "Лендинг (быстрый)",
        "description": "Короткий цикл на одну страницу: макет → вёрстка → формы → запуск.",
        "mode": "simple",
        "body": {
            "statuses": _CLIENT_STATUSES,
            "tasks": LANDING_TASKS,
            "resources": LANDING_RESOURCES,
        },
    },
    {
        "slug": "support",
        "name": "Поддержка сайта",
        "description": "Приём чужого сайта на обслуживание: доступы, бэкапы, обновления, мониторинг.",
        "mode": "simple",
        "body": {
            "statuses": _CLIENT_STATUSES,
            "tasks": SUPPORT_TASKS,
            "resources": SUPPORT_RESOURCES,
        },
    },
]
