from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import require_admin, require_auth
from app.schemas.auth import UserOut
from app.schemas.user import UserCreate, UserUpdate
from app.services import users as users_svc

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/directory", response_model=list[UserOut], dependencies=[Depends(require_auth)])
def user_directory(db: Session = Depends(get_db)) -> list[UserOut]:
    """Краткий справочник пользователей для любого авторизованного юзера
    (выбор исполнителя в «Моей работе» и т.п.). Без admin-only операций."""
    return [UserOut.model_validate(u) for u in users_svc.list_users(db)]


@router.get("", response_model=list[UserOut], dependencies=[Depends(require_admin)])
def list_users(db: Session = Depends(get_db)) -> list[UserOut]:
    return [UserOut.model_validate(u) for u in users_svc.list_users(db)]


@router.post("", response_model=UserOut, status_code=201)
def create_user(data: UserCreate, db: Session = Depends(get_db)) -> UserOut:
    return UserOut.model_validate(users_svc.create_user(db, data))


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: int, data: UserUpdate, db: Session = Depends(get_db)) -> UserOut:
    return UserOut.model_validate(users_svc.update_user(db, user_id, data))
