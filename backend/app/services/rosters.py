"""Planteles: los jugadores de cada inscripción, con fecha de alta y de baja.

Reglas que sostiene este módulo:
- La inscripción se busca dentro de la organización del contexto (404 si es de otra).
- Solo entra al plantel una persona de la organización con el rol jugador (422). Si es
  menor y le falta el consentimiento, se avisa pero no se bloquea: lo decide la
  organización.
- Sin pases a mitad de torneo: quien estuvo en el plantel de un equipo de un torneo
  (activo o de baja) no entra en el de otro equipo del mismo torneo (409). Al mismo
  plantel puede volver, en fechas que no se pisen con su paso anterior.
- Las altas cierran el día en que empiezan los playoffs (`roster_closes_on`, 409); las
  bajas siguen abiertas.
- La camiseta (0 a 99) no se repite entre los jugadores activos del plantel (409).
- Dar de baja pone la fecha de baja y conserva el historial. Volver a dar de alta crea
  otra entrada.
- Lo gestionan el administrador y los delegados del equipo (`can_manage_roster`); lo
  lee cualquier miembro.
"""

import uuid
from collections.abc import Sequence
from datetime import date

from sqlmodel import Session, col, func, select

from app.domain.roster import (
    Stint,
    check_joined_before,
    check_roster_open,
    check_stint,
    first_overlap,
    roster_closed,
)
from app.domain.scheduling import local_day
from app.errors import ConflictError, DomainError, NotFoundError, UnprocessableError
from app.models import (
    Category,
    Game,
    Group,
    GroupFormat,
    Organization,
    OrgPerson,
    OrgPersonRole,
    Person,
    PersonRole,
    Registration,
    RosterEntriesCreate,
    RosterEntry,
    RosterEntryPublic,
    RosterEntryUpdate,
    RosterNewPlayer,
    RosterPlayerAdd,
    Season,
    Stage,
    Team,
    TeamRosterPublic,
    Tournament,
    User,
    get_datetime_utc,
)
from app.services import people
from app.services.teams import get_team, is_team_delegate

ENTRY_NOT_FOUND = "Ese jugador no está en el plantel"
NOT_IN_ORGANIZATION = "Esa persona no está en la organización"


def _today() -> date:
    """El día de hoy en la hora de la organización (Argentina), no en UTC: de noche, en
    UTC ya es mañana."""
    return local_day(get_datetime_utc())


def roster_closing(
    session: Session, tournament_id: uuid.UUID
) -> tuple[date | None, bool]:
    """Cuándo cierran las altas del torneo y si ya cerraron."""
    closes_on = roster_closes_on(session, tournament_id)
    return closes_on, roster_closed(_today(), closes_on)


def roster_closes_on(session: Session, tournament_id: uuid.UUID) -> date | None:
    """El día en que cierran las altas del torneo: el del primer partido programado de la
    fase de playoffs (la primera, por orden, con un cuadro de eliminación). None si esa
    fase no existe o todavía no tiene partidos con día."""
    stage_id = session.exec(
        select(Stage.id)
        .join(Group, col(Group.stage_id) == col(Stage.id))
        .where(
            Stage.tournament_id == tournament_id,
            Group.format == GroupFormat.KNOCKOUT,
        )
        .order_by(col(Stage.order))
        .limit(1)
    ).first()
    if stage_id is None:
        return None
    first_game = session.exec(
        select(func.min(Game.scheduled_at))
        .join(Group, col(Group.id) == col(Game.group_id))
        .where(Group.stage_id == stage_id)
    ).one()
    return local_day(first_game) if first_game else None


def _format_date(value: date) -> str:
    return value.strftime("%d/%m/%Y")


def _full_name(person: Person) -> str:
    return f"{person.first_name} {person.last_name}"


# --- Permisos -----------------------------------------------------------------------


def can_manage_roster(
    session: Session, registration: Registration, user: User, *, is_admin: bool
) -> bool:
    """El administrador gestiona cualquier plantel; el delegado, los de sus equipos."""
    if is_admin:
        return True
    team = session.get(Team, registration.team_id)
    assert team  # Clave foránea: no puede faltar.
    return is_team_delegate(session, team, user)


# --- Lecturas -------------------------------------------------------------------------


def _to_public(
    entry: RosterEntry, org_person: OrgPerson, person: Person
) -> RosterEntryPublic:
    minor = people.is_minor(person)
    return RosterEntryPublic(
        id=entry.id,
        registration_id=entry.registration_id,
        person_id=person.id,
        first_name=person.first_name,
        last_name=person.last_name,
        is_minor=minor,
        needs_consent=minor and org_person.guardian_consent_at is None,
        jersey_number=entry.jersey_number,
        joined_on=entry.joined_on,
        left_on=entry.left_on,
        active=entry.left_on is None,
        created_at=entry.created_at,
    )


def entry_public(session: Session, entry: RosterEntry) -> RosterEntryPublic:
    org_person = session.get(OrgPerson, entry.org_person_id)
    assert org_person
    person = session.get(Person, org_person.person_id)
    assert person
    return _to_public(entry, org_person, person)


def list_roster(
    session: Session, registration: Registration, *, include_inactive: bool = False
) -> list[RosterEntryPublic]:
    """Los activos por apellido y nombre; con `include_inactive`, después los de baja."""
    query = (
        select(RosterEntry, OrgPerson, Person)
        .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
        .join(Person, col(Person.id) == col(OrgPerson.person_id))
        .where(RosterEntry.registration_id == registration.id)
    )
    if not include_inactive:
        query = query.where(col(RosterEntry.left_on).is_(None))
    rows = session.exec(
        query.order_by(
            col(RosterEntry.left_on).is_not(None),
            func.lower(Person.last_name),
            func.lower(Person.first_name),
            col(RosterEntry.joined_on).desc(),
        )
    ).all()
    return [_to_public(entry, org_person, person) for entry, org_person, person in rows]


def active_count(session: Session, registration_id: uuid.UUID) -> int:
    return session.exec(
        select(func.count())
        .select_from(RosterEntry)
        .where(
            RosterEntry.registration_id == registration_id,
            col(RosterEntry.left_on).is_(None),
        )
    ).one()


def get_entry(
    session: Session, registration: Registration, entry_id: uuid.UUID
) -> RosterEntry:
    entry = session.get(RosterEntry, entry_id)
    if not entry or entry.registration_id != registration.id:
        raise NotFoundError(ENTRY_NOT_FOUND)
    return entry


def team_rosters(
    session: Session, organization: Organization, team_id: uuid.UUID
) -> list[TeamRosterPublic]:
    """Los planteles de un equipo: uno por torneo en el que está inscripto, del más
    nuevo al más viejo."""
    team = get_team(session, organization, team_id)
    rows = session.exec(
        select(Registration, Tournament, Season, Category)
        .join(Tournament, col(Tournament.id) == col(Registration.tournament_id))
        .join(Season, col(Season.id) == col(Tournament.season_id))
        .join(Category, col(Category.id) == col(Tournament.category_id))
        .where(Registration.team_id == team.id)
        .order_by(col(Tournament.created_at).desc())
    ).all()
    counts: dict[uuid.UUID, int] = dict(
        session.exec(
            select(RosterEntry.registration_id, func.count())
            .where(
                col(RosterEntry.registration_id).in_([row[0].id for row in rows]),
                col(RosterEntry.left_on).is_(None),
            )
            .group_by(col(RosterEntry.registration_id))
        ).all()
    )
    return [
        TeamRosterPublic(
            registration_id=registration.id,
            tournament_id=tournament.id,
            tournament_name=tournament.name,
            season_name=season.name,
            category_name=category.name,
            active_count=counts.get(registration.id, 0),
        )
        for registration, tournament, season, category in rows
    ]


# --- Validaciones ---------------------------------------------------------------------


def _player(
    session: Session, organization: Organization, person_id: uuid.UUID
) -> tuple[OrgPerson, Person]:
    """La persona de la organización, que tiene que tener el rol jugador."""
    org_person = session.exec(
        select(OrgPerson).where(
            OrgPerson.organization_id == organization.id,
            OrgPerson.person_id == person_id,
        )
    ).first()
    if not org_person:
        raise UnprocessableError(NOT_IN_ORGANIZATION)
    person = session.get(Person, person_id)
    assert person
    is_player = session.exec(
        select(OrgPersonRole.id).where(
            OrgPersonRole.org_person_id == org_person.id,
            OrgPersonRole.role == PersonRole.PLAYER,
        )
    ).first()
    if not is_player:
        raise UnprocessableError(
            f"{_full_name(person)} no tiene el rol de jugador en la organización"
        )
    return org_person, person


def _check_overlap(
    session: Session,
    registration: Registration,
    org_person: OrgPerson,
    person: Person,
    stint: Stint,
    *,
    exclude_id: uuid.UUID | None = None,
) -> None:
    """El jugador no puede estar dos veces en el plantel en fechas que se pisan."""
    query = (
        select(RosterEntry, Team)
        .join(Registration, col(Registration.id) == col(RosterEntry.registration_id))
        .join(Team, col(Team.id) == col(Registration.team_id))
        .where(
            RosterEntry.registration_id == registration.id,
            RosterEntry.org_person_id == org_person.id,
        )
        # Primero los activos: es lo que más importa decir.
        .order_by(col(RosterEntry.left_on).is_not(None), col(RosterEntry.joined_on))
    )
    if exclude_id:
        query = query.where(col(RosterEntry.id) != exclude_id)
    others = session.exec(query).all()
    clash = first_overlap(
        stint,
        (
            ((entry, team), Stint(entry.joined_on, entry.left_on))
            for entry, team in others
        ),
    )
    if clash is None:
        return
    entry, team = clash
    if entry.left_on is None:
        raise ConflictError(
            f"{_full_name(person)} ya está en el plantel de {team.name} "
            f"(desde el {_format_date(entry.joined_on)})"
        )
    raise ConflictError(
        f"{_full_name(person)} estuvo en el plantel de {team.name} del "
        f"{_format_date(entry.joined_on)} al {_format_date(entry.left_on)}: "
        "las fechas se pisan"
    )


def _check_no_transfer(
    session: Session,
    registration: Registration,
    org_person: OrgPerson,
    person: Person,
) -> None:
    """Sin pases a mitad de torneo: si estuvo en el plantel de otro equipo del torneo,
    activo o de baja, no entra en este."""
    found = session.exec(
        select(RosterEntry, Team)
        .join(Registration, col(Registration.id) == col(RosterEntry.registration_id))
        .join(Team, col(Team.id) == col(Registration.team_id))
        .where(
            Registration.tournament_id == registration.tournament_id,
            RosterEntry.registration_id != registration.id,
            RosterEntry.org_person_id == org_person.id,
        )
        # Primero los activos: es lo que más importa decir.
        .order_by(col(RosterEntry.left_on).is_not(None), col(RosterEntry.joined_on))
    ).first()
    if found is None:
        return
    entry, team = found
    verb = "ya está" if entry.left_on is None else "ya estuvo"
    raise ConflictError(
        f"{_full_name(person)} {verb} en el plantel de {team.name} en este torneo: "
        "no se permiten pases a mitad de torneo"
    )


def _check_can_join(
    session: Session,
    registration: Registration,
    org_person: OrgPerson,
    person: Person,
    joined_on: date,
) -> None:
    """Lo que tiene que cumplir un alta, además de la camiseta: sin pases y sin pisarse
    con un paso anterior por el mismo plantel."""
    _check_no_transfer(session, registration, org_person, person)
    _check_overlap(session, registration, org_person, person, Stint(joined_on))


def _check_open(session: Session, registration: Registration, joined_on: date) -> None:
    """Las altas cierran cuando empiezan los playoffs."""
    check_roster_open(
        joined_on, _today(), roster_closes_on(session, registration.tournament_id)
    )


def _check_jersey(
    session: Session,
    registration: Registration,
    number: int | None,
    *,
    exclude_id: uuid.UUID | None = None,
) -> None:
    """La camiseta no se repite entre los activos del plantel."""
    if number is None:
        return
    query = (
        select(Person)
        .join(OrgPerson, col(OrgPerson.person_id) == col(Person.id))
        .join(RosterEntry, col(RosterEntry.org_person_id) == col(OrgPerson.id))
        .where(
            RosterEntry.registration_id == registration.id,
            col(RosterEntry.left_on).is_(None),
            RosterEntry.jersey_number == number,
        )
    )
    if exclude_id:
        query = query.where(col(RosterEntry.id) != exclude_id)
    holder = session.exec(query).first()
    if holder:
        raise ConflictError(f"La camiseta {number} ya la tiene {_full_name(holder)}")


def _check_batch_jerseys(numbers: Sequence[int | None]) -> None:
    seen: set[int] = set()
    for number in numbers:
        if number is None:
            continue
        if number in seen:
            raise ConflictError(f"Elegiste la camiseta {number} para dos jugadores")
        seen.add(number)


# --- Alta, edición, baja y borrado ------------------------------------------------------


def add_players(
    session: Session,
    organization: Organization,
    registration: Registration,
    data: RosterEntriesCreate,
) -> list[RosterEntryPublic]:
    """Da de alta uno o varios jugadores. Es todo o nada: si uno no se puede, no entra
    ninguno. Una persona repetida en el pedido cuenta una vez."""
    joined_on = data.joined_on or _today()
    _check_open(session, registration, joined_on)
    unique: dict[uuid.UUID, RosterPlayerAdd] = {}
    for player in data.players:
        unique.setdefault(player.person_id, player)
    players = list(unique.values())
    _check_batch_jerseys([player.jersey_number for player in players])
    entries: list[tuple[RosterEntry, OrgPerson, Person]] = []
    for player in players:
        org_person, person = _player(session, organization, player.person_id)
        _check_can_join(session, registration, org_person, person, joined_on)
        _check_jersey(session, registration, player.jersey_number)
        entries.append(
            (
                RosterEntry(
                    registration_id=registration.id,
                    org_person_id=org_person.id,
                    joined_on=joined_on,
                    jersey_number=player.jersey_number,
                ),
                org_person,
                person,
            )
        )
    session.add_all([entry for entry, _, _ in entries])
    session.commit()
    for entry, org_person, person in entries:
        session.refresh(entry)
        session.refresh(org_person)
        session.refresh(person)
    return sorted(
        (
            _to_public(entry, org_person, person)
            for entry, org_person, person in entries
        ),
        key=lambda public: (public.last_name.lower(), public.first_name.lower()),
    )


def add_new_player(
    session: Session,
    organization: Organization,
    registration: Registration,
    data: RosterNewPlayer,
) -> RosterEntryPublic:
    """Carga una persona con el rol jugador (o la vincula, si su documento ya existe) y
    la da de alta en el plantel, todo junto."""
    joined_on = data.joined_on or _today()
    _check_open(session, registration, joined_on)
    _check_jersey(session, registration, data.jersey_number)
    try:
        org_person, person = people.add_player(
            session,
            organization,
            data,
            contact_email=str(data.contact_email) if data.contact_email else None,
            contact_phone=data.contact_phone,
        )
        _check_can_join(session, registration, org_person, person, joined_on)
    except DomainError:
        session.rollback()
        raise
    entry = RosterEntry(
        registration_id=registration.id,
        org_person_id=org_person.id,
        joined_on=joined_on,
        jersey_number=data.jersey_number,
    )
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return entry_public(session, entry)


def update_entry(
    session: Session,
    registration: Registration,
    entry_id: uuid.UUID,
    data: RosterEntryUpdate,
) -> RosterEntryPublic:
    entry = get_entry(session, registration, entry_id)
    changes = data.model_dump(exclude_unset=True)
    org_person = session.get(OrgPerson, entry.org_person_id)
    assert org_person
    person = session.get(Person, org_person.person_id)
    assert person

    stint = Stint(
        changes.get("joined_on") or entry.joined_on,
        changes.get("left_on") or entry.left_on,
    )
    if stint != Stint(entry.joined_on, entry.left_on):
        check_stint(stint, _today())
        if stint.joined_on != entry.joined_on:
            check_joined_before(
                stint.joined_on,
                roster_closes_on(session, registration.tournament_id),
            )
        _check_overlap(
            session, registration, org_person, person, stint, exclude_id=entry.id
        )
        entry.joined_on, entry.left_on = stint.joined_on, stint.left_on
    if "jersey_number" in changes:
        if entry.left_on is None:
            _check_jersey(
                session, registration, changes["jersey_number"], exclude_id=entry.id
            )
        entry.jersey_number = changes["jersey_number"]
    entry.updated_at = get_datetime_utc()
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return _to_public(entry, org_person, person)


def leave(
    session: Session,
    registration: Registration,
    entry_id: uuid.UUID,
    left_on: date | None,
) -> RosterEntryPublic:
    """Da de baja al jugador: conserva la entrada con su fecha de baja."""
    entry = get_entry(session, registration, entry_id)
    public = entry_public(session, entry)
    if entry.left_on is not None:
        raise ConflictError(
            f"{public.first_name} {public.last_name} ya está de baja desde el "
            f"{_format_date(entry.left_on)}"
        )
    stint = Stint(entry.joined_on, left_on or _today())
    check_stint(stint, _today())
    entry.left_on = stint.left_on
    entry.updated_at = get_datetime_utc()
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return entry_public(session, entry)


def delete_entry(
    session: Session, registration: Registration, entry_id: uuid.UUID
) -> RosterEntryPublic:
    """Borra una entrada cargada por error. Devuelve lo que se borró."""
    entry = get_entry(session, registration, entry_id)
    # TODO(E4): no borrar a un jugador que ya jugó partidos del torneo (darlo de baja).
    public = entry_public(session, entry)
    session.delete(entry)
    session.commit()
    return public
