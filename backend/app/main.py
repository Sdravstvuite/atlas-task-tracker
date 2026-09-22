from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, tokens, users
from app.core.config import settings

app = FastAPI(title=settings.app_name)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok", "app": settings.app_name}


app.include_router(auth.router, prefix="/api")
app.include_router(users.router, prefix="/api")
app.include_router(tokens.router, prefix="/api")

# Роутеры task-домена и Vault подключаются ниже (по мере реализации фаз).
try:
    from app.api import (  # noqa: E402
        attachments,
        clients,
        comments,
        docs,
        milestones,
        notifications,
        projects,
        tasks,
        templates,
    )

    app.include_router(projects.router, prefix="/api")
    app.include_router(tasks.router, prefix="/api")
    app.include_router(attachments.router, prefix="/api")
    app.include_router(milestones.router, prefix="/api")
    app.include_router(comments.router, prefix="/api")
    app.include_router(notifications.router, prefix="/api")
    app.include_router(docs.router, prefix="/api")
    app.include_router(templates.router, prefix="/api")
    app.include_router(clients.router, prefix="/api")
except ImportError:
    pass

try:
    from app.api import access, vault  # noqa: E402

    app.include_router(vault.router, prefix="/api")
    app.include_router(access.router, prefix="/api")
except ImportError:
    pass
