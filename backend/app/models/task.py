from __future__ import annotations

import enum
from datetime import date, datetime

from sqlalchemy import (
    Column,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class Priority(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"
    urgent = "urgent"


class TaskType(str, enum.Enum):
    epic = "epic"
    task = "task"
    subtask = "subtask"


# M2M задача <-> метка
task_labels = Table(
    "task_labels",
    Base.metadata,
    Column("task_id", ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
    Column("label_id", ForeignKey("labels.id", ondelete="CASCADE"), primary_key=True),
)


class Label(Base):
    __tablename__ = "labels"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_label_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(64))
    color: Mapped[str] = mapped_column(String(16), default="#4f7cff")


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (UniqueConstraint("project_id", "number", name="uq_task_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)  # номер в проекте -> ATL-<number>
    title: Mapped[str] = mapped_column(String(500))
    description: Mapped[str] = mapped_column(Text, default="")
    type: Mapped[TaskType] = mapped_column(Enum(TaskType, name="task_type"), default=TaskType.task)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status_id: Mapped[int] = mapped_column(ForeignKey("statuses.id", ondelete="RESTRICT"), index=True)
    assignee_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reporter_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    priority: Mapped[Priority] = mapped_column(Enum(Priority, name="task_priority"), default=Priority.medium)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)  # плановое начало
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)  # дедлайн
    milestone_id: Mapped[int | None] = mapped_column(
        ForeignKey("milestones.id", ondelete="SET NULL"), nullable=True, index=True
    )
    estimate: Mapped[float | None] = mapped_column(Float, nullable=True)  # оценка (story points)
    position: Mapped[float] = mapped_column(Float, default=0.0)  # порядок в колонке
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    project: Mapped["Project"] = relationship()  # noqa: F821
    status: Mapped["Status"] = relationship()  # noqa: F821
    assignee: Mapped["User | None"] = relationship(foreign_keys=[assignee_id])  # noqa: F821
    reporter: Mapped["User | None"] = relationship(foreign_keys=[reporter_id])  # noqa: F821
    parent: Mapped["Task | None"] = relationship(remote_side=[id], foreign_keys=[parent_id])
    labels: Mapped[list["Label"]] = relationship(secondary=task_labels)
    milestone: Mapped["Milestone | None"] = relationship()  # noqa: F821


class TaskDependency(Base):
    """Ребро графа зависимостей: blocker блокирует blocked."""

    __tablename__ = "task_dependencies"
    __table_args__ = (
        UniqueConstraint("blocker_task_id", "blocked_task_id", name="uq_task_dep"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    blocker_task_id: Mapped[int] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), index=True
    )
    blocked_task_id: Mapped[int] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), index=True
    )


class RelationType(str, enum.Enum):
    relates = "relates"  # симметричная связь
    duplicates = "duplicates"  # from дублирует to (направленная)


class TaskRelation(Base):
    """Связь задач relates/duplicates (не зависимость и не иерархия)."""

    __tablename__ = "task_relations"
    __table_args__ = (
        UniqueConstraint("from_task_id", "to_task_id", "type", name="uq_task_relation"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    from_task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    to_task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    type: Mapped[RelationType] = mapped_column(Enum(RelationType, name="relation_type"))
