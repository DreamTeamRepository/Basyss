"""Aceptar invitaciones desde el link del email. No requiere sesión salvo que el email
ya tenga cuenta."""

from datetime import timedelta
from typing import Any

from fastapi import APIRouter

from app.api.deps import OptionalCurrentUser, SessionDep
from app.core import security
from app.core.config import settings
from app.models import InvitationAccept, InvitationPreview, Token
from app.services import organizations as service

router = APIRouter(prefix="/invitations", tags=["invitations"])


@router.get("/{token}", response_model=InvitationPreview)
def read_invitation(session: SessionDep, token: str) -> Any:
    return service.preview_invitation(session, token)


@router.post("/{token}/accept", response_model=Token)
def accept_invitation(
    session: SessionDep,
    token: str,
    data: InvitationAccept,
    current_user: OptionalCurrentUser,
) -> Any:
    """Acepta la invitación y devuelve un token de acceso para entrar directo."""
    user = service.accept_invitation(session, token, data, current_user)
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return Token(
        access_token=security.create_access_token(
            user.id, expires_delta=access_token_expires
        )
    )
