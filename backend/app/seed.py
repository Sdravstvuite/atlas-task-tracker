"""Сид демо-данных: команда, проект, задачи с зависимостями под сценарий «Петя».

    python -m app.seed

Идемпотентно по ключу проекта ATL. Печатает выпущенный personal-токен Павла.
"""

from __future__ import annotations

import os

from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.security import generate_api_token, hash_password
from app.models.project import Project, ProjectMember, Status
from app.models.task import Label, Priority, Task, TaskDependency, TaskType
from app.models.token import ApiToken, TokenScope
from app.models.user import User, UserRole


def _user(db, email, name, role=UserRole.member, password="pass12345") -> User:
    u = db.scalar(select(User).where(User.email == email))
    if u is None:
        u = User(email=email, name=name, password_hash=hash_password(password), role=role)
        db.add(u)
        db.flush()
    return u


def _task(db, project, number, title, status, assignee, reporter, prio=Priority.medium,
          type=TaskType.task, parent=None, labels=None, start=None, due=None,
          milestone=None, estimate=None) -> Task:
    t = Task(
        project_id=project.id,
        number=number,
        title=title,
        status_id=status.id,
        assignee_id=assignee.id if assignee else None,
        reporter_id=reporter.id,
        priority=prio,
        type=type,
        parent_id=parent.id if parent else None,
        position=float(number),
        start_date=start,
        due_date=due,
        milestone_id=milestone.id if milestone else None,
        estimate=estimate,
    )
    if labels:
        t.labels = labels
    db.add(t)
    db.flush()
    return t


def seed() -> None:
    db = SessionLocal()
    try:
        admin_email = os.getenv("ADMIN_EMAIL", "admin@example.com")
        admin_name = os.getenv("ADMIN_NAME", "Павел")
        admin_password = os.getenv("ADMIN_PASSWORD", "admin12345")

        pavel = _user(db, admin_email, admin_name, UserRole.admin, admin_password)
        if os.getenv("SEED_DEMO", "1") != "1":
            db.commit()
            print(f"Администратор: {admin_email}. Демо-данные отключены (SEED_DEMO=0).")
            return
        petya = _user(db, "petya@example.com", "Петя")
        anya = _user(db, "anya@example.com", "Аня")

        from app.models.project import ProjectMode

        existing = db.scalar(select(Project).where(Project.key == "ATL"))
        if existing:
            existing.mode = ProjectMode.pro  # демо-проект показывает продвинутый режим
            db.commit()
            print("Проект ATL уже есть — сид пропущен (режим выставлен pro).")
            return

        project = Project(key="ATL", name="Atlas", description="Демо-проект", task_seq=7, mode=ProjectMode.pro)
        statuses = [
            Status(name="Todo", order=0, is_done=False),
            Status(name="In Progress", order=1, is_done=False),
            Status(name="Blocked", order=2, is_done=False),
            Status(name="Done", order=3, is_done=True),
        ]
        project.statuses.extend(statuses)
        db.add(project)
        db.flush()
        todo, in_progress, _blocked, done = statuses

        for u in (pavel, petya, anya):
            db.add(ProjectMember(project_id=project.id, user_id=u.id))

        # Метки
        l_backend = Label(project_id=project.id, name="backend", color="#3ecf8e")
        l_frontend = Label(project_id=project.id, name="frontend", color="#4f7cff")
        l_infra = Label(project_id=project.id, name="infra", color="#ffb454")
        db.add_all([l_backend, l_frontend, l_infra])
        db.flush()

        from datetime import date, timedelta

        from app.models.milestone import Milestone

        d0 = date.today()
        # Веха релиза
        mvp = Milestone(project_id=project.id, name="Релиз MVP", due_date=d0 + timedelta(days=21), order=1)
        db.add(mvp)
        db.flush()

        # Эпик и его подзадачи (демонстрация иерархии) — с датами начало→срок для Ганта
        epic = _task(db, project, 1, "Запуск MVP", in_progress, pavel, pavel, Priority.high,
                     type=TaskType.epic, start=d0, due=d0 + timedelta(days=21), milestone=mvp)
        # Задачи Павла
        t2 = _task(db, project, 2, "Настроить API аутентификации", in_progress, pavel, pavel,
                   Priority.high, parent=epic, labels=[l_backend], start=d0, due=d0 + timedelta(days=4),
                   milestone=mvp, estimate=5)
        t3 = _task(db, project, 3, "Подготовить схему БД", todo, pavel, pavel,
                   Priority.high, parent=epic, labels=[l_backend], start=d0, due=d0 + timedelta(days=3),
                   milestone=mvp, estimate=3)
        _task(db, project, 4, "Написать документацию", todo, pavel, pavel,
              Priority.low, parent=epic, start=d0 + timedelta(days=14), due=d0 + timedelta(days=18),
              milestone=mvp, estimate=2)
        # Задачи Пети — зависят от задач Павла
        t5 = _task(db, project, 5, "Интеграция фронта с auth", todo, petya, pavel,
                   parent=epic, labels=[l_frontend], start=d0 + timedelta(days=4), due=d0 + timedelta(days=10),
                   milestone=mvp, estimate=8)
        t6 = _task(db, project, 6, "Прогнать миграции на стейдже", todo, petya, pavel,
                   parent=epic, labels=[l_infra], start=d0 + timedelta(days=3), due=d0 + timedelta(days=6),
                   milestone=mvp, estimate=3)
        # Задача Ани
        _task(db, project, 7, "Дизайн доски задач", todo, anya, pavel,
              parent=epic, labels=[l_frontend], start=d0 + timedelta(days=1), due=d0 + timedelta(days=8),
              milestone=mvp, estimate=5)

        # Зависимости: t2 блокирует t5, t3 блокирует t6 (мои задачи блокируют задачи Пети)
        db.add(TaskDependency(blocker_task_id=t2.id, blocked_task_id=t5.id))
        db.add(TaskDependency(blocker_task_id=t3.id, blocked_task_id=t6.id))

        # Personal-токен Павла для подключения ИИ
        full, prefix, token_hash = generate_api_token()
        db.add(
            ApiToken(
                user_id=pavel.id,
                name="Pavel CLI (seed)",
                token_hash=token_hash,
                token_prefix=prefix,
                scope=TokenScope.personal,
            )
        )
        db.commit()

        print("=" * 60)
        print("Сид завершён. Демо-команда: Павел (admin), Петя, Аня.")
        print(f"Логин админа: {admin_email} / {admin_password}")
        print(f"PERSONAL API-ТОКЕН ПАВЛА (сохраните, показывается один раз):\n  {full}")
        print("=" * 60)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
