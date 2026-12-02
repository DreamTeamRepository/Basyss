"""Planteles de las inscripciones de un torneo: jugadores y cuerpo técnico.

Los lee cualquier miembro de la organización. Los gestionan el administrador (todos) y
el delegado de un equipo (los de su equipo). Borrar una entrada, solo el administrador.
"""

import uuid
from typing import Any

from fastapi import APIRouter

from app.api.deps import OrgAdminDep, OrgContext, OrgContextDep, SessionDep
from app.domain.roster import RosterRole
from app.errors import ForbiddenError
from app.models import (
    Message,
    OrgRole,
    Registration,
    RosterCandidatesPublic,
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
    """Los jugadores y el cuerpo técnico activos del plantel (cada uno con su `role`).
    Con `include_inactive=true`, también los de baja (después de los activos). Dice
    también cuándo cierran las altas de jugadores: el día en que empiezan los playoffs.
    `active_count` cuenta solo jugadores."""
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


@router.get("/candidates", response_model=RosterCandidatesPublic)
def read_roster_candidates(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    registration_id: uuid.UUID,
    role: RosterRole = RosterRole.PLAYER,
    q: str | None = None,
) -> Any:
    """Las personas de la organización que se pueden sumar al plantel con ese rol (las
    que ya pasaron por la liga). Como jugador, las que tienen el rol jugador; en el
    cuerpo técnico, cualquiera. No trae a quien está (o estuvo) en el plantel de otro
    equipo del torneo, ni a quien ya está activo en este con ese rol. `q` busca por
    nombre, apellido o documento."""
    registration = _managed_registration(session, ctx, tournament_id, registration_id)
    candidates = service.list_candidates(
        session, ctx.organization, registration, role, q
    )
    return RosterCandidatesPublic(data=candidates, count=len(candidates))


@router.post("", response_model=RosterEntriesPublic)
def create_roster_entries(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    registration_id: uuid.UUID,
    data: RosterEntriesCreate,
) -> Any:
    """Da de alta una o varias personas de la organización con un rol (`role`: jugador,
    por defecto, DT o asistente). Devuelve las entradas nuevas. Sin pases: quien estuvo
    en otro equipo del torneo no entra (409). Las altas de jugadores cierran cuando
    empiezan los playoffs (409); el cuerpo técnico, un DT y hasta dos asistentes
    activos, sin camiseta, se cambia siempre."""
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
    """Carga a una persona en la organización (con el rol jugador o, en el cuerpo
    técnico, entrenador) y la da de alta en el plantel con su `role`. Si su documento ya
    está en la plataforma, se vincula a esa persona y se conserva su identidad."""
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
    """Da de baja a la persona (por defecto, hoy). Su paso por el plantel queda en el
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
    """Borra una entrada cargada por error. Para alguien que se fue, dalo de baja."""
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
