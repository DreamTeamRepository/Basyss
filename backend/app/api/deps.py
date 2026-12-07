from collections.abc import Callable, Generator
from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from pydantic import ValidationError
from sqlmodel import Session, select

from app.core import security
from app.core.config import settings
from app.core.db import engine
from app.models import (
    Feature,
    Membership,
    Organization,
    OrgRole,
    Plan,
    TokenPayload,
    User,
)

reusable_oauth2 = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/login/access-token"
)
optional_oauth2 = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/login/access-token", auto_error=False
)


def get_db() -> Generator[Session]:
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db)]
TokenDep = Annotated[str, Depends(reusable_oauth2)]


def get_current_user(session: SessionDep, token: TokenDep) -> User:
    return _user_from_token(session, token)


def get_optional_current_user(
    session: SessionDep, token: Annotated[str | None, Depends(optional_oauth2)]
) -> User | None:
    if not token:
        return None
    return _user_from_token(session, token)


def _user_from_token(session: Session, token: str) -> User:
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        token_data = TokenPayload(**payload)
    except InvalidTokenError, ValidationError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )
    user = session.get(User, token_data.sub)
    if not user:
        # Un token de un usuario que ya no existe (borrado, o de una base de desarrollo
        # recreada) es una sesión inválida: el frontend la cierra y lleva al login.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
OptionalCurrentUser = Annotated[User | None, Depends(get_optional_current_user)]


def get_current_active_superuser(current_user: CurrentUser) -> User:
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=403, detail="The user doesn't have enough privileges"
        )
    return current_user


# --- Acceso por organización (ADR 0003) -------------------------------------------
#
# Es el único camino a los datos de una organización: toda ruta bajo
# /orgs/{org_slug} depende de get_org_context (o de require_org_roles).

ORG_NOT_FOUND = "Organización no encontrada"


@dataclass(frozen=True)
class OrgContext:
    organization: Organization
    plan: Plan
    user: User
    roles: frozenset[OrgRole]

    @property
    def is_platform_admin(self) -> bool:
        return self.user.is_superuser

    def has_role(self, *roles: OrgRole) -> bool:
        """El administrador de la plataforma tiene todos los roles."""
        return self.is_platform_admin or bool(self.roles.intersection(roles))

    def has_feature(self, feature: Feature) -> bool:
        return feature in self.plan.features


def get_org_context(
    org_slug: str, session: SessionDep, current_user: CurrentUser
) -> OrgContext:
    organization = session.exec(
        select(Organization).where(Organization.slug == org_slug)
    ).first()
    if not organization:
        raise HTTPException(status_code=404, detail=ORG_NOT_FOUND)
    roles = frozenset(
        OrgRole(role)
        for role in session.exec(
            select(Membership.role).where(
                Membership.organization_id == organization.id,
                Membership.user_id == current_user.id,
            )
        ).all()
    )
    # Sin membresía, la organización "no existe": así no se puede averiguar cuáles hay.
    if not current_user.is_superuser and (not roles or not organization.is_active):
        raise HTTPException(status_code=404, detail=ORG_NOT_FOUND)
    plan = session.get(Plan, organization.plan_id)
    assert plan  # plan_id es una FK obligatoria
    return OrgContext(
        organization=organization, plan=plan, user=current_user, roles=roles
    )


OrgContextDep = Annotated[OrgContext, Depends(get_org_context)]


def require_org_roles(*roles: OrgRole) -> Callable[[OrgContext], OrgContext]:
    def dependency(ctx: OrgContextDep) -> OrgContext:
        if not ctx.has_role(*roles):
            raise HTTPException(
                status_code=403, detail="No tenés permisos para esta acción"
            )
        return ctx

    return dependency


def require_feature(feature: Feature) -> Callable[[OrgContext], OrgContext]:
    def dependency(ctx: OrgContextDep) -> OrgContext:
        if not ctx.has_feature(feature):
            raise HTTPException(
                status_code=403, detail="El plan de la organización no incluye esto"
            )
        return ctx

    return dependency


OrgAdminDep = Annotated[OrgContext, Depends(require_org_roles(OrgRole.ORG_ADMIN))]
# Las estadísticas por jugador (E6.3 a E6.5) dependen del plan (E10.5).
PlayerStatsDep = Annotated[OrgContext, Depends(require_feature(Feature.PLAYER_STATS))]
# El sponsor del torneo (E11.3) también depende del plan.
SponsorFeatureDep = Annotated[OrgContext, Depends(require_feature(Feature.SPONSOR))]
