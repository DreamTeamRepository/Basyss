"""Equipos de una organización, sus delegados y su inscripción en torneos.

Los lee cualquier miembro de la organización; los gestiona su administrador. El escudo
(colores e imagen) lo cambian también los delegados del equipo.
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, UploadFile

from app.api.deps import OrgAdminDep, OrgContext, OrgContextDep, SessionDep
from app.core.storage import MAX_IMAGE_BYTES, Storage, get_storage
from app.errors import ForbiddenError
from app.models import (
    Message,
    OrgRole,
    RegistrationCreate,
    RegistrationPublic,
    RegistrationsPublic,
    Team,
    TeamBrandUpdate,
    TeamCreate,
    TeamDelegateCreate,
    TeamDelegateInvite,
    TeamDelegateInvited,
    TeamPublic,
    TeamsPublic,
    TeamUpdate,
)
from app.services import organizations as organizations_service
from app.services import registrations as registrations_service
from app.services import teams as service

router = APIRouter(prefix="/orgs/{org_slug}/teams", tags=["teams"])

StorageDep = Annotated[Storage, Depends(get_storage)]


def _brand_team(session: SessionDep, ctx: OrgContext, team_id: uuid.UUID) -> Team:
    """El equipo, si el usuario puede cambiar su escudo: el administrador o un delegado
    del equipo (si no, 403)."""
    team = service.get_team(session, ctx.organization, team_id)
    if not ctx.has_role(OrgRole.ORG_ADMIN) and not service.is_team_delegate(
        session, team, ctx.user
    ):
        raise ForbiddenError(
            f"Solo el administrador o un delegado de {team.name} pueden cambiar su escudo"
        )
    return team


@router.get("", response_model=TeamsPublic)
def read_teams(session: SessionDep, ctx: OrgContextDep, mine: bool = False) -> Any:
    """Con `mine=true`, solo los equipos que delega el usuario actual."""
    teams = service.list_teams(
        session, ctx.organization, delegated_by=ctx.user if mine else None
    )
    return TeamsPublic(data=teams, count=len(teams))


@router.post("", response_model=TeamPublic)
def create_team(session: SessionDep, ctx: OrgAdminDep, data: TeamCreate) -> Any:
    team = service.create_team(session, ctx.organization, data)
    return service.team_public(session, team)


@router.get("/{team_id}", response_model=TeamPublic)
def read_team(session: SessionDep, ctx: OrgContextDep, team_id: uuid.UUID) -> Any:
    team = service.get_team(session, ctx.organization, team_id)
    return service.team_public(session, team)


@router.patch("/{team_id}", response_model=TeamPublic)
def update_team(
    session: SessionDep, ctx: OrgAdminDep, team_id: uuid.UUID, data: TeamUpdate
) -> Any:
    team = service.update_team(session, ctx.organization, team_id, data)
    return service.team_public(session, team)


@router.delete("/{team_id}", response_model=Message)
def delete_team(
    session: SessionDep, ctx: OrgAdminDep, storage: StorageDep, team_id: uuid.UUID
) -> Any:
    service.delete_team(session, ctx.organization, team_id, storage)
    return Message(message="Equipo borrado")


@router.patch("/{team_id}/brand", response_model=TeamPublic)
def update_team_brand(
    session: SessionDep, ctx: OrgContextDep, team_id: uuid.UUID, data: TeamBrandUpdate
) -> Any:
    """Los colores del escudo. Solo cambia lo que se manda; null o "" borra el color."""
    team = _brand_team(session, ctx, team_id)
    team = service.update_brand(session, ctx.organization, team.id, data)
    return service.team_public(session, team)


@router.put("/{team_id}/crest", response_model=TeamPublic)
def upload_team_crest(
    session: SessionDep,
    ctx: OrgContextDep,
    storage: StorageDep,
    team_id: uuid.UUID,
    file: UploadFile,
) -> Any:
    """La imagen del escudo: JPG, PNG o WebP de hasta 5 MB. Reemplaza la anterior."""
    team = _brand_team(session, ctx, team_id)
    data = file.file.read(MAX_IMAGE_BYTES + 1)
    team = service.set_crest(session, ctx.organization, team.id, data, storage)
    return service.team_public(session, team)


@router.delete("/{team_id}/crest", response_model=TeamPublic)
def delete_team_crest(
    session: SessionDep, ctx: OrgContextDep, storage: StorageDep, team_id: uuid.UUID
) -> Any:
    team = _brand_team(session, ctx, team_id)
    team = service.remove_crest(session, ctx.organization, team.id, storage)
    return service.team_public(session, team)


@router.post("/{team_id}/delegates", response_model=TeamPublic)
def add_team_delegate(
    session: SessionDep, ctx: OrgAdminDep, team_id: uuid.UUID, data: TeamDelegateCreate
) -> Any:
    team = service.add_delegate(session, ctx.organization, team_id, data.user_id)
    return service.team_public(session, team)


@router.post("/{team_id}/delegate-invitations", response_model=TeamDelegateInvited)
def invite_team_delegate(
    session: SessionDep, ctx: OrgAdminDep, team_id: uuid.UUID, data: TeamDelegateInvite
) -> Any:
    """Invita a ser delegado del equipo. Si el email ya es de un delegado de la
    organización, lo asigna directo; si no, crea una invitación con el rol de delegado
    que, al aceptarla, lo deja asignado. Sin email configurado, trae el link."""
    return organizations_service.invite_team_delegate(
        session, ctx.organization, team_id, str(data.email), ctx.user
    )


@router.delete("/{team_id}/delegates/{user_id}", response_model=TeamPublic)
def remove_team_delegate(
    session: SessionDep, ctx: OrgAdminDep, team_id: uuid.UUID, user_id: uuid.UUID
) -> Any:
    team = service.remove_delegate(session, ctx.organization, team_id, user_id)
    return service.team_public(session, team)


registrations_router = APIRouter(
    prefix="/orgs/{org_slug}/tournaments/{tournament_id}/registrations",
    tags=["registrations"],
)


@registrations_router.get("", response_model=RegistrationsPublic)
def read_registrations(
    session: SessionDep, ctx: OrgContextDep, tournament_id: uuid.UUID
) -> Any:
    registrations = registrations_service.list_registrations(
        session, ctx.organization, tournament_id
    )
    return RegistrationsPublic(data=registrations, count=len(registrations))


@registrations_router.post("", response_model=RegistrationsPublic)
def create_registrations(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    data: RegistrationCreate,
) -> Any:
    """Inscribe uno o varios equipos. Devuelve las inscripciones nuevas."""
    registrations = registrations_service.register_teams(
        session, ctx.organization, tournament_id, data.team_ids
    )
    return RegistrationsPublic(data=registrations, count=len(registrations))


@registrations_router.get("/{registration_id}", response_model=RegistrationPublic)
def read_registration(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    registration_id: uuid.UUID,
) -> Any:
    registration = registrations_service.get_registration(
        session, ctx.organization, registration_id, tournament_id=tournament_id
    )
    return registrations_service.registration_public(session, registration)


@registrations_router.delete("/{registration_id}", response_model=Message)
def delete_registration(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    registration_id: uuid.UUID,
) -> Any:
    team = registrations_service.delete_registration(
        session, ctx.organization, tournament_id, registration_id
    )
    return Message(message=f"{team.name} quedó fuera del torneo")
