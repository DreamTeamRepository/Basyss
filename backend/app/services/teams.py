"""Equipos de una organización y sus delegados.

Reglas que sostiene este módulo:
- Cada equipo es de una sola organización: se busca siempre dentro de la del contexto.
- El nombre y la sigla no se repiten dentro de la organización (sin distinguir
  mayúsculas).
- No se borra un equipo inscripto en algún torneo (409).
- Solo puede ser delegado de un equipo un usuario con membresía de delegado en la
  organización (422). Si pierde esa membresía, deja de ser delegado de sus equipos
  (`remove_delegate_from_all_teams`, desde app/services/organizations.py).
- Invitar a un delegado desde el equipo (`invite_team_delegate`) vive con las
  invitaciones, en app/services/organizations.py: la invitación recuerda el equipo y,
  al aceptarla, la persona queda con la membresía de delegado y asignada al equipo.
"""

import uuid
from collections.abc import Sequence

from sqlmodel import Session, col, func, select

from app.errors import ConflictError, NotFoundError, UnprocessableError
from app.models import (
    Membership,
    Organization,
    OrgRole,
    Registration,
    Team,
    TeamCreate,
    TeamDelegate,
    TeamDelegatePublic,
    TeamPublic,
    TeamUpdate,
    User,
    get_datetime_utc,
)

NOT_FOUND = "Ese equipo no está en la organización"
DUPLICATE_NAME = "Ya hay un equipo con ese nombre en la organización"
DUPLICATE_SHORT_NAME = "Ya hay un equipo con esa sigla en la organización"
NOT_A_DELEGATE = (
    "Esa persona no es delegada en la organización. Invitala por email desde el "
    "equipo: cuando acepte, queda asignada."
)
DELEGATE_NOT_FOUND = "Esa persona no es delegada de este equipo"


# --- Lecturas reutilizables -------------------------------------------------------


def get_team(session: Session, organization: Organization, team_id: uuid.UUID) -> Team:
    team = session.get(Team, team_id)
    if not team or team.organization_id != organization.id:
        raise NotFoundError(NOT_FOUND)
    return team


def is_team_delegate(session: Session, team: Team, user: User) -> bool:
    """Si el usuario es delegado del equipo."""
    return (
        session.exec(
            select(TeamDelegate.id).where(
                TeamDelegate.team_id == team.id, TeamDelegate.user_id == user.id
            )
        ).first()
        is not None
    )


def delegated_team_ids(
    session: Session, organization: Organization, user: User
) -> set[uuid.UUID]:
    """Los equipos de la organización que delega el usuario."""
    return set(
        session.exec(
            select(Team.id)
            .join(TeamDelegate, col(TeamDelegate.team_id) == col(Team.id))
            .where(
                Team.organization_id == organization.id,
                TeamDelegate.user_id == user.id,
            )
        ).all()
    )


def _delegates_by_team(
    session: Session, team_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[TeamDelegatePublic]]:
    delegates: dict[uuid.UUID, list[TeamDelegatePublic]] = {
        team_id: [] for team_id in team_ids
    }
    if not team_ids:
        return delegates
    rows = session.exec(
        select(TeamDelegate.team_id, User)
        .join(User, col(User.id) == col(TeamDelegate.user_id))
        .where(col(TeamDelegate.team_id).in_(team_ids))
        .order_by(func.lower(func.coalesce(User.full_name, User.email)))
    ).all()
    for team_id, user in rows:
        delegates[team_id].append(
            TeamDelegatePublic(
                user_id=user.id, full_name=user.full_name, email=user.email
            )
        )
    return delegates


def team_public(session: Session, team: Team) -> TeamPublic:
    return _to_public(team, _delegates_by_team(session, [team.id])[team.id])


def _to_public(team: Team, delegates: list[TeamDelegatePublic]) -> TeamPublic:
    return TeamPublic(
        id=team.id,
        name=team.name,
        short_name=team.short_name,
        delegates=delegates,
        created_at=team.created_at,
    )


def list_teams(
    session: Session,
    organization: Organization,
    *,
    delegated_by: User | None = None,
) -> list[TeamPublic]:
    """Por nombre. Con `delegated_by`, solo los equipos que delega ese usuario."""
    query = select(Team).where(Team.organization_id == organization.id)
    if delegated_by is not None:
        query = query.where(
            col(Team.id).in_(delegated_team_ids(session, organization, delegated_by))
        )
    teams = session.exec(query.order_by(func.lower(Team.name))).all()
    delegates = _delegates_by_team(session, [team.id for team in teams])
    return [_to_public(team, delegates[team.id]) for team in teams]


# --- Alta, edición y borrado ------------------------------------------------------


def _check_unique(
    session: Session,
    organization: Organization,
    *,
    name: str | None = None,
    short_name: str | None = None,
    exclude_id: uuid.UUID | None = None,
) -> None:
    for column, value, conflict in (
        (Team.name, name, DUPLICATE_NAME),
        (Team.short_name, short_name, DUPLICATE_SHORT_NAME),
    ):
        if value is None:
            continue
        query = select(Team.id).where(
            Team.organization_id == organization.id,
            func.lower(column) == value.lower(),
        )
        if exclude_id:
            query = query.where(col(Team.id) != exclude_id)
        if session.exec(query).first():
            raise ConflictError(conflict)


def _save(session: Session, team: Team) -> Team:
    session.add(team)
    session.commit()
    session.refresh(team)
    return team


def create_team(session: Session, organization: Organization, data: TeamCreate) -> Team:
    _check_unique(session, organization, name=data.name, short_name=data.short_name)
    team = Team(
        organization_id=organization.id, name=data.name, short_name=data.short_name
    )
    return _save(session, team)


def update_team(
    session: Session,
    organization: Organization,
    team_id: uuid.UUID,
    data: TeamUpdate,
) -> Team:
    team = get_team(session, organization, team_id)
    # Un null no cambia nada: el nombre y la sigla no se pueden borrar.
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    _check_unique(
        session,
        organization,
        name=changes.get("name"),
        short_name=changes.get("short_name"),
        exclude_id=team.id,
    )
    team.sqlmodel_update(changes)
    team.updated_at = get_datetime_utc()
    return _save(session, team)


def _tournaments(count: int) -> str:
    return "1 torneo" if count == 1 else f"{count} torneos"


def delete_team(
    session: Session, organization: Organization, team_id: uuid.UUID
) -> None:
    team = get_team(session, organization, team_id)
    registrations = session.exec(
        select(func.count())
        .select_from(Registration)
        .where(Registration.team_id == team.id)
    ).one()
    if registrations:
        raise ConflictError(
            f"No se puede borrar {team.name}: está inscripto en "
            f"{_tournaments(registrations)}. Dalo de baja de los torneos primero."
        )
    session.delete(team)
    session.commit()


# --- Delegados --------------------------------------------------------------------


def add_delegate(
    session: Session, organization: Organization, team_id: uuid.UUID, user_id: uuid.UUID
) -> Team:
    """Asigna un delegado al equipo. Si ya lo era, no cambia nada."""
    team = get_team(session, organization, team_id)
    is_delegate = session.exec(
        select(Membership.id).where(
            Membership.organization_id == organization.id,
            Membership.user_id == user_id,
            Membership.role == OrgRole.DELEGATE,
        )
    ).first()
    if not is_delegate:
        raise UnprocessableError(NOT_A_DELEGATE)
    assign_delegate(session, team, user_id)
    session.commit()
    return team


def assign_delegate(session: Session, team: Team, user_id: uuid.UUID) -> None:
    """Deja al usuario como delegado del equipo, si no lo era. No valida la membresía
    ni hace commit: lo hace quien la llama (`add_delegate`, o aceptar una invitación
    que trae el equipo, en app/services/organizations.py)."""
    existing = session.exec(
        select(TeamDelegate.id).where(
            TeamDelegate.team_id == team.id, TeamDelegate.user_id == user_id
        )
    ).first()
    if not existing:
        session.add(TeamDelegate(team_id=team.id, user_id=user_id))


def remove_delegate(
    session: Session, organization: Organization, team_id: uuid.UUID, user_id: uuid.UUID
) -> Team:
    team = get_team(session, organization, team_id)
    delegate = session.exec(
        select(TeamDelegate).where(
            TeamDelegate.team_id == team.id, TeamDelegate.user_id == user_id
        )
    ).first()
    if not delegate:
        raise NotFoundError(DELEGATE_NOT_FOUND)
    session.delete(delegate)
    session.commit()
    return team


def remove_delegate_from_all_teams(
    session: Session, organization: Organization, user_id: uuid.UUID
) -> None:
    """Saca al usuario de los equipos que delega en la organización (al perder la
    membresía de delegado). No hace commit: lo hace quien la llama."""
    for delegate in session.exec(
        select(TeamDelegate)
        .join(Team, col(Team.id) == col(TeamDelegate.team_id))
        .where(Team.organization_id == organization.id, TeamDelegate.user_id == user_id)
    ).all():
        session.delete(delegate)
