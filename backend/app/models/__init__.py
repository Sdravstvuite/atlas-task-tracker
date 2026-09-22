"""Импорт всех моделей, чтобы Base.metadata знала о таблицах."""

from app.models.activity import Activity, ActivityKind
from app.models.attachment import Attachment
from app.models.client import Client
from app.models.comment import Comment
from app.models.doc import Doc, DocLink
from app.models.milestone import Milestone
from app.models.notification import Notification, NotificationKind
from app.models.project import Project, ProjectMember, ProjectMode, ProjectRole, Status
from app.models.template import ProjectTemplate
from app.models.task import (
    Label,
    Priority,
    RelationType,
    Task,
    TaskDependency,
    TaskRelation,
    TaskType,
    task_labels,
)
from app.models.token import ApiToken, TokenScope
from app.models.user import User, UserRole
from app.models.vault import (
    AccessPermission,
    Credential,
    ProjectResource,
    Resource,
    ResourceAccess,
    ResourceRoleAccess,
    ResourceType,
)

__all__ = [
    "User",
    "UserRole",
    "ApiToken",
    "TokenScope",
    "Project",
    "ProjectMember",
    "Client",
    "ProjectMode",
    "ProjectRole",
    "ProjectTemplate",
    "Status",
    "Task",
    "TaskDependency",
    "TaskRelation",
    "RelationType",
    "TaskType",
    "Label",
    "task_labels",
    "Priority",
    "Activity",
    "ActivityKind",
    "Attachment",
    "Comment",
    "Notification",
    "NotificationKind",
    "Milestone",
    "Resource",
    "ResourceType",
    "Credential",
    "ProjectResource",
    "ResourceAccess",
    "ResourceRoleAccess",
    "AccessPermission",
    "Doc",
    "DocLink",
]
