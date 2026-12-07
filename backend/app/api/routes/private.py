import uuid
from datetime import timedelta
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.deps import SessionDep
from app.core.security import get_password_hash
from app.models import (
    PublicMvpCloseUpdate,
    User,
    UserPublic,
    get_datetime_utc,
)
from app.services import public_mvp

router = APIRouter(tags=["private"], prefix="/private")


class PrivateUserCreate(BaseModel):
    email: str
    password: str
    full_name: str
    is_verified: bool = False


@router.post("/users/", response_model=UserPublic)
def create_user(user_in: PrivateUserCreate, session: SessionDep) -> Any:
    """
    Create a new user.
    """

    user = User(
        email=user_in.email,
        full_name=user_in.full_name,
        hashed_password=get_password_hash(user_in.password),
    )

    session.add(user)
    session.commit()

    return user


@router.post("/games/{game_id}/public-mvp/close", status_code=204)
def close_public_mvp(
    game_id: uuid.UUID, close_in: PublicMvpCloseUpdate, session: SessionDep
) -> None:
    """Mueve el cierre de la votación del MVP del público (por defecto, a recién): las
    pruebas del navegador simulan así que ya pasó el mediodía siguiente."""
    public_mvp.move_closing(
        session,
        game_id,
        close_in.closes_at or get_datetime_utc() - timedelta(seconds=1),
    )
