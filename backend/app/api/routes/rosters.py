"""Planteles de las inscripciones de un torneo.

Los lee cualquier miembro de la organización. Los gestionan el administrador (todos) y
el delegado de un equipo (los de su equipo). Borrar una entrada, solo el administrador.
"""

import uuid
from typing import Any

from fastapi import APIRouter

from app.api.deps import OrgAdminDep, OrgContext, OrgContextDep, SessionDep
from app.errors import ForbiddenError
from app.models import (
    Message,
    OrgRole,
    Registration,
    RosterEntriesCreate,
    RosterEntriesPublic,
    RosterEntryPublic,
    RosterEntryUpdate,
    RosterLeave,
    RosterNewPlayer,
    RosterPublic,
    Team,
    TeamRostersPublic,
)
from app.services import registrations as registrations_service
from app.services import rosters as service

router = APIRouter(
    prefix="/orgs/{org_slug}/tournaments/{tournament_id}/registrations/{registration_id}/roster",
    tags=["roster"],
)


def _registration(
    session: SessionDep,
    ctx: OrgContext,
    tournament_id: uuid.UUID,
    registration_id: uuid.UUID,
) -> Registration:
    return registrations_service.get_registration(
        session, ctx.organization, registration_id, tournament_id=tournament_id
    )


def _can_manage(
    session: SessionDep, ctx: OrgContext, registration: Registration
) -> bool:
    return service.can_manage_roster(
        session, registration, ctx.user, is_admin=ctx.has_role(OrgRole.ORG_ADMIN)
    )


def _managed_registration(
    session: SessionDep,
    ctx: OrgContext,
    tournament_id: uuid.UUID,
    registration_id: uuid.UUID,
) -> Registration:
    """La inscripción, si el usuario puede gestionar su plantel (si no, 403)."""
    registration = _registration(session, ctx, tournament_id, registration_id)
    if not _can_manage(session, ctx, registration):
        team = session.get(Team, registration.team_id)
        assert team
        raise ForbiddenError(
            f"Solo el administrador o un delegado de {team.name} pueden cambiar su plantel"
        )
    return registration


@router.get("", response_model=RosterPublic)
def read_roster(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    registration_id: uuid.UUID,
    include_inactive: bool = False,
) -> Any:
    """Los jugadores activos del plantel. Con `include_inactive=true`, también los de
    baja (después de los activos). Dice también cuándo cierran las altas: el día en que
    empiezan los playoffs."""
    registration = _registration(session, ctx, tournament_id, registration_id)
    entries = service.list_roster(
        session, registration, include_inactive=include_inactive
    )
    closes_on, closed = service.roster_closing(session, registration.tournament_id)
    return RosterPublic(
        registration=registrations_service.registration_public(session, registration),
        can_manage=_can_manage(session, ctx, registration),
        data=entries,
        count=len(entries),
        active_count=service.active_count(session, registration.id),
        roster_closes_on=closes_on,
        roster_closed=closed,
    )


@router.post("", response_model=RosterEntriesPublic)
def create_roster_entries(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    registration_id: uuid.UUID,
    data: RosterEntriesCreate,
) -> Any:
    """Da de alta uno o varios jugadores de la organización. Devuelve las entradas
    nuevas. Sin pases: quien estuvo en otro equipo del torneo no entra (409). Las altas
    cierran cuando empiezan los playoffs (409)."""
    registration = _managed_registration(session, ctx, tournament_id, registration_id)
    entries = service.add_players(session, ctx.organization, registration, data)
    return RosterEntriesPublic(data=entries, count=len(entries))


@router.post("/new-player", response_model=RosterEntryPublic)
def create_roster_new_player(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    registration_id: uuid.UUID,
    data: RosterNewPlayer,
) -> Any:
    """Carga a una persona como jugador de la organización y la da de alta en el
    plantel. Si su documento ya está en la plataforma, se vincula a esa persona y se
    conserva su identidad."""
    registration = _managed_registration(session, ctx, tournament_id, registration_id)
    return service.add_new_player(session, ctx.organization, registration, data)


@router.patch("/{entry_id}", response_model=RosterEntryPublic)
def update_roster_entry(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    registration_id: uuid.UUID,
    entry_id: uuid.UUID,
    data: RosterEntryUpdate,
) -> Any:
    registration = _managed_registration(session, ctx, tournament_id, registration_id)
    return service.update_entry(session, registration, entry_id, data)


@router.post("/{entry_id}/leave", response_model=RosterEntryPublic)
def leave_roster(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    registration_id: uuid.UUID,
    entry_id: uuid.UUID,
    data: RosterLeave,
) -> Any:
    """Da de baja al jugador (por defecto, hoy). Su paso por el plantel queda en el
    historial."""
    registration = _managed_registration(session, ctx, tournament_id, registration_id)
    return service.leave(session, registration, entry_id, data.left_on)


@router.delete("/{entry_id}", response_model=Message)
def delete_roster_entry(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    registration_id: uuid.UUID,
    entry_id: uuid.UUID,
) -> Any:
    """Borra una entrada cargada por error. Para un jugador que se fue, dalo de baja."""
    registration = _registration(session, ctx, tournament_id, registration_id)
    entry = service.delete_entry(session, registration, entry_id)
    return Message(
        message=f"Borraste a {entry.first_name} {entry.last_name} del plantel"
    )


team_rosters_router = APIRouter(
    prefix="/orgs/{org_slug}/teams/{team_id}/rosters", tags=["roster"]
)


@team_rosters_router.get("", response_model=TeamRostersPublic)
def read_team_rosters(
    session: SessionDep, ctx: OrgContextDep, team_id: uuid.UUID
) -> Any:
    """Los planteles del equipo: uno por torneo en el que está inscripto."""
    rosters = service.team_rosters(session, ctx.organization, team_id)
    return TeamRostersPublic(data=rosters, count=len(rosters))
