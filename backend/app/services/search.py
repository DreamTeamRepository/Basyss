"""La búsqueda de la organización (Ctrl K): torneos, equipos, personas y sedes que
contienen el texto, sin distinguir mayúsculas ni acentos. Todo dentro de la organización del
contexto; las personas, solo para quien las puede ver."""

import uuid
from collections import defaultdict
from typing import Any

from sqlmodel import Session, col, func, or_, select

from app.models import (
    Organization,
    OrgPerson,
    OrgPersonRole,
    OrgSearch,
    Person,
    PersonRole,
    Registration,
    SearchPerson,
    SearchRegistration,
    SearchTeam,
    SearchTournament,
    SearchVenue,
    Season,
    Team,
    Tournament,
    Venue,
)

LIMIT = 8


_ACCENTED = "áéíóúüñàèìòùâêîôûäëïöÁÉÍÓÚÜÑÀÈÌÒÙÂÊÎÔÛÄËÏÖ"
_PLAIN = "aeiouunaeiouaeiouaeioAEIOUUNAEIOUAEIOUAEIO"
_ESCAPES = str.maketrans({"\\": "\\\\", "%": "\\%", "_": "\\_"})
_FOLD = str.maketrans(_ACCENTED, _PLAIN)


def _pattern(q: str) -> str:
    """El texto como un "contiene", sin acentos y sin que `%` o `_` funcionen como
    comodines."""
    return f"%{q.strip().translate(_FOLD).translate(_ESCAPES)}%"


def _matches(column: Any, pattern: str) -> Any:
    """La columna sin acentos contiene el patrón (sin distinguir mayúsculas)."""
    return func.translate(column, _ACCENTED, _PLAIN).ilike(pattern, escape="\\")


def search(
    session: Session, organization: Organization, q: str, *, people: bool
) -> OrgSearch:
    org = organization.id
    pattern = _pattern(q)

    tournaments = [
        SearchTournament(id=tournament.id, name=tournament.name, season_name=season)
        for tournament, season in session.exec(
            select(Tournament, Season.name)
            .join(Season, col(Season.id) == col(Tournament.season_id))
            .where(
                Tournament.organization_id == org,
                _matches(col(Tournament.name), pattern),
            )
            .order_by(col(Tournament.created_at).desc())
            .limit(LIMIT)
        ).all()
    ]

    teams = session.exec(
        select(Team)
        .where(
            Team.organization_id == org,
            or_(
                _matches(col(Team.name), pattern),
                _matches(col(Team.short_name), pattern),
            ),
        )
        .order_by(col(Team.name))
        .limit(LIMIT)
    ).all()
    registrations: dict[uuid.UUID, list[SearchRegistration]] = defaultdict(list)
    if teams:
        for registration_id, team_id, tournament_id, tournament_name in session.exec(
            select(
                Registration.id, Registration.team_id, Tournament.id, Tournament.name
            )
            .join(Tournament, col(Tournament.id) == col(Registration.tournament_id))
            .where(col(Registration.team_id).in_([team.id for team in teams]))
            .order_by(col(Tournament.created_at).desc())
        ).all():
            registrations[team_id].append(
                SearchRegistration(
                    registration_id=registration_id,
                    tournament_id=tournament_id,
                    tournament_name=tournament_name,
                )
            )

    found_people: list[SearchPerson] = []
    if people:
        rows = session.exec(
            select(OrgPerson.id, Person)
            .join(Person, col(Person.id) == col(OrgPerson.person_id))
            .where(
                OrgPerson.organization_id == org,
                or_(
                    _matches(col(Person.first_name), pattern),
                    _matches(col(Person.last_name), pattern),
                    _matches(
                        col(Person.first_name) + " " + col(Person.last_name), pattern
                    ),
                ),
            )
            .order_by(col(Person.last_name), col(Person.first_name))
            .limit(LIMIT)
        ).all()
        roles: dict[uuid.UUID, list[PersonRole]] = defaultdict(list)
        if rows:
            for org_person_id, role in session.exec(
                select(OrgPersonRole.org_person_id, OrgPersonRole.role)
                .where(col(OrgPersonRole.org_person_id).in_([r[0] for r in rows]))
                .order_by(col(OrgPersonRole.role))
            ).all():
                roles[org_person_id].append(PersonRole(role))
        found_people = [
            SearchPerson(
                person_id=person.id,
                name=f"{person.first_name} {person.last_name}",
                roles=roles[org_person_id],
            )
            for org_person_id, person in rows
        ]

    venues = [
        SearchVenue(id=venue.id, name=venue.name, city=venue.city)
        for venue in session.exec(
            select(Venue)
            .where(
                Venue.organization_id == org,
                or_(
                    _matches(col(Venue.name), pattern),
                    _matches(col(Venue.city), pattern),
                ),
            )
            .order_by(col(Venue.name))
            .limit(LIMIT)
        ).all()
    ]

    return OrgSearch(
        tournaments=tournaments,
        teams=[
            SearchTeam(
                id=team.id,
                name=team.name,
                short_name=team.short_name,
                registrations=registrations[team.id],
            )
            for team in teams
        ],
        people=found_people,
        venues=venues,
    )
