"""Inscripción de equipos en los torneos de una organización.

Reglas que sostiene este módulo:
- El torneo y los equipos se buscan dentro de la organización del contexto: un equipo
  de otra organización no existe (404).
- Un equipo se inscribe una sola vez por torneo (409).
- Inscribir varios equipos es todo o nada: si uno no se puede, no se inscribe ninguno.
- Dar de baja una inscripción borra su plantel.
- No se da de baja una inscripción que ocupa un cupo de un cuadro (409).
"""

import uuid

from sqlmodel import Session, col, func, select

from app.errors import ConflictError, NotFoundError
from app.models import (
    Group,
    GroupSlot,
    Organization,
    Registration,
    RegistrationPublic,
    RegistrationTeam,
    Team,
    TeamBrand,
    Tournament,
)
from app.services.teams import get_team, team_brands
from app.services.tournaments import get_tournament

NOT_FOUND = "Esa inscripción no está en el torneo"


def registration_team(
    team: Team, brands: dict[uuid.UUID, TeamBrand]
) -> RegistrationTeam:
    """El equipo de una inscripción, con su escudo (`brands`, de `team_brands`)."""
    return RegistrationTeam(
        id=team.id, name=team.name, short_name=team.short_name, brand=brands[team.id]
    )


def _to_public(
    registration: Registration, team: Team, brands: dict[uuid.UUID, TeamBrand]
) -> RegistrationPublic:
    return RegistrationPublic(
        id=registration.id,
        tournament_id=registration.tournament_id,
        team=registration_team(team, brands),
        created_at=registration.created_at,
    )


def registration_public(
    session: Session, registration: Registration
) -> RegistrationPublic:
    team = session.get(Team, registration.team_id)
    assert team  # Clave foránea: no puede faltar.
    return _to_public(registration, team, team_brands(session, team.organization_id))


def list_registrations(
    session: Session, organization: Organization, tournament_id: uuid.UUID
) -> list[RegistrationPublic]:
    """Los equipos inscriptos en el torneo, por nombre."""
    tournament = get_tournament(session, organization, tournament_id)
    rows = session.exec(
        select(Registration, Team)
        .join(Team, col(Team.id) == col(Registration.team_id))
        .where(Registration.tournament_id == tournament.id)
        .order_by(func.lower(Team.name))
    ).all()
    brands = team_brands(session, organization.id)
    return [_to_public(registration, team, brands) for registration, team in rows]


def get_registration(
    session: Session,
    organization: Organization,
    registration_id: uuid.UUID,
    *,
    tournament_id: uuid.UUID | None = None,
) -> Registration:
    """Una inscripción de un torneo de la organización. Con `tournament_id`, tiene que ser
    de ese torneo."""
    registration = session.exec(
        select(Registration)
        .join(Tournament, col(Tournament.id) == col(Registration.tournament_id))
        .where(
            Registration.id == registration_id,
            Tournament.organization_id == organization.id,
        )
    ).first()
    if not registration or (
        tournament_id is not None and registration.tournament_id != tournament_id
    ):
        raise NotFoundError(NOT_FOUND)
    return registration


def register_teams(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    team_ids: list[uuid.UUID],
) -> list[RegistrationPublic]:
    """Inscribe los equipos en el torneo y devuelve las inscripciones nuevas."""
    tournament = get_tournament(session, organization, tournament_id)
    # Sin repetidos, en el orden en que vinieron.
    teams = [
        get_team(session, organization, team_id) for team_id in dict.fromkeys(team_ids)
    ]
    already = session.exec(
        select(Team.name)
        .join(Registration, col(Registration.team_id) == col(Team.id))
        .where(
            Registration.tournament_id == tournament.id,
            col(Team.id).in_([team.id for team in teams]),
        )
        .order_by(func.lower(Team.name))
    ).all()
    if already:
        names = (
            already[0]
            if len(already) == 1
            else f"{', '.join(already[:-1])} y {already[-1]}"
        )
        raise ConflictError(
            f"{names} ya está inscripto en el torneo"
            if len(already) == 1
            else f"{names} ya están inscriptos en el torneo"
        )
    registrations = [
        Registration(tournament_id=tournament.id, team_id=team.id) for team in teams
    ]
    session.add_all(registrations)
    session.commit()
    for registration in registrations:
        session.refresh(registration)
    by_id = {team.id: team for team in teams}
    brands = team_brands(session, organization.id)
    return sorted(
        (_to_public(r, by_id[r.team_id], brands) for r in registrations),
        key=lambda public: public.team.name.lower(),
    )


def delete_registration(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    registration_id: uuid.UUID,
) -> Team:
    """Da de baja la inscripción y devuelve el equipo."""
    tournament = get_tournament(session, organization, tournament_id)
    registration = get_registration(
        session, organization, registration_id, tournament_id=tournament.id
    )
    # El plantel es del torneo: se borra con la inscripción (ondelete="CASCADE").
    team = session.get(Team, registration.team_id)
    assert team
    group_name = session.exec(
        select(Group.name)
        .join(GroupSlot, col(GroupSlot.group_id) == col(Group.id))
        .where(GroupSlot.registration_id == registration.id)
        .order_by(func.lower(Group.name))
    ).first()
    if group_name:
        raise ConflictError(
            f"{team.name} tiene un cupo en {group_name}. Sacalo del cuadro antes de "
            "darlo de baja"
        )
    session.delete(registration)
    session.commit()
    return team
