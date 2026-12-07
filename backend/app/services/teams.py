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
- El escudo (E11.2): dos colores y una imagen. Los cambian el administrador y los
  delegados del equipo (eso lo valida la ruta). Un equipo sin colores propios toma un
  par de `DEFAULT_BRAND_COLORS` según su lugar entre los equipos de la organización
  sin colores (`team_brands`), así dos equipos no comparten par mientras haya menos
  que la paleta.
"""

import uuid
from collections.abc import Sequence

from sqlmodel import Session, col, func, select

from app.core.storage import (
    IMAGE_EXTENSIONS,
    MAX_IMAGE_BYTES,
    Storage,
    detect_image_type,
    get_storage,
)
from app.errors import ConflictError, DomainError, NotFoundError, UnprocessableError
from app.models import (
    Membership,
    Organization,
    OrgRole,
    Registration,
    Team,
    TeamBrand,
    TeamBrandUpdate,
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

# Los pares por defecto (principal, secundario), en este orden. Todos llevan texto blanco
# sobre el principal con contraste AA (4,5:1 o más), y los vecinos son bien distintos.
DEFAULT_BRAND_COLORS: tuple[tuple[str, str], ...] = (
    ("#1D4ED8", "#FACC15"),  # azul y amarillo
    ("#B91C1C", "#FFFFFF"),  # rojo y blanco
    ("#15803D", "#FFFFFF"),  # verde y blanco
    ("#7E22CE", "#FDE047"),  # violeta y amarillo
    ("#C2410C", "#1E293B"),  # naranja y tinta
    ("#0F766E", "#FFFFFF"),  # verde agua y blanco
    ("#1E3A8A", "#F97316"),  # azul marino y naranja
    ("#9D174D", "#FBCFE8"),  # bordó y rosa
    ("#111827", "#DC2626"),  # negro y rojo
    ("#A16207", "#111827"),  # ocre y negro
    ("#0369A1", "#FFFFFF"),  # celeste oscuro y blanco
    ("#4D7C0F", "#FEF08A"),  # oliva y amarillo claro
    ("#854D0E", "#FDE68A"),  # marrón y crema
    ("#475569", "#38BDF8"),  # gris pizarra y celeste
)
# El secundario de un equipo que cargó solo el principal.
DEFAULT_SECONDARY = "#FFFFFF"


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


def team_brands(
    session: Session, organization_id: uuid.UUID
) -> dict[uuid.UUID, TeamBrand]:
    """Cómo se ve cada equipo de la organización, en una sola consulta: sus colores o,
    si no cargó el principal, el par por defecto que le toca por su lugar (orden de
    alta) entre los equipos de la organización sin colores propios."""
    storage = get_storage()
    brands: dict[uuid.UUID, TeamBrand] = {}
    without_colors = 0
    for team in session.exec(
        select(Team)
        .where(Team.organization_id == organization_id)
        .order_by(col(Team.created_at), col(Team.id))
    ).all():
        if team.primary_color:
            primary = team.primary_color
            secondary = team.secondary_color or DEFAULT_SECONDARY
        else:
            primary, default_secondary = DEFAULT_BRAND_COLORS[
                without_colors % len(DEFAULT_BRAND_COLORS)
            ]
            secondary = team.secondary_color or default_secondary
            without_colors += 1
        brands[team.id] = TeamBrand(
            primary_color=primary,
            secondary_color=secondary,
            crest_url=storage.url(team.crest_key) if team.crest_key else None,
        )
    return brands


def team_public(session: Session, team: Team) -> TeamPublic:
    return _to_public(
        team,
        _delegates_by_team(session, [team.id])[team.id],
        team_brands(session, team.organization_id)[team.id],
    )


def _to_public(
    team: Team, delegates: list[TeamDelegatePublic], brand: TeamBrand
) -> TeamPublic:
    return TeamPublic(
        id=team.id,
        name=team.name,
        short_name=team.short_name,
        primary_color=team.primary_color,
        secondary_color=team.secondary_color,
        brand=brand,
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
    brands = team_brands(session, organization.id)
    return [_to_public(team, delegates[team.id], brands[team.id]) for team in teams]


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


# --- Escudo (E11.2) ------------------------------------------------------------------


def update_brand(
    session: Session,
    organization: Organization,
    team_id: uuid.UUID,
    data: TeamBrandUpdate,
) -> Team:
    """Cambia los colores que se mandan; null o vacío borra ese color."""
    team = get_team(session, organization, team_id)
    team.sqlmodel_update(data.model_dump(exclude_unset=True))
    team.updated_at = get_datetime_utc()
    return _save(session, team)


def set_crest(
    session: Session,
    organization: Organization,
    team_id: uuid.UUID,
    data: bytes,
    storage: Storage,
) -> Team:
    team = get_team(session, organization, team_id)
    if len(data) > MAX_IMAGE_BYTES:
        raise DomainError("El escudo no puede pesar más de 5 MB")
    content_type = detect_image_type(data)
    if not content_type:
        raise DomainError("El escudo tiene que ser JPG, PNG o WebP")
    key = f"teams/{team.id}/{uuid.uuid4().hex}.{IMAGE_EXTENSIONS[content_type]}"
    storage.save(key, data)
    if team.crest_key:
        storage.delete(team.crest_key)
    team.crest_key = key
    team.updated_at = get_datetime_utc()
    return _save(session, team)


def remove_crest(
    session: Session, organization: Organization, team_id: uuid.UUID, storage: Storage
) -> Team:
    team = get_team(session, organization, team_id)
    if team.crest_key:
        storage.delete(team.crest_key)
        team.crest_key = None
        team.updated_at = get_datetime_utc()
        _save(session, team)
    return team


def _tournaments(count: int) -> str:
    return "1 torneo" if count == 1 else f"{count} torneos"


def delete_team(
    session: Session, organization: Organization, team_id: uuid.UUID, storage: Storage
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
    crest_key = team.crest_key
    session.delete(team)
    session.commit()
    if crest_key:
        storage.delete(crest_key)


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
