"""Ranking de jugadores por categoría de ranking y zona (E13.3), para las páginas
públicas. La ventana, el mínimo y el orden están en `app/domain/ranking.py`.

Reglas que sostiene este módulo:
- Se calcula **al leer** (ADR 0013): cruza organizaciones y depende de la fecha (los 12
  meses corren sin que nadie cargue nada). Una consulta trae las planillas que cuentan
  de la categoría y la zona; las demás son la categoría, las organizaciones de la zona
  y sus planes. No crece con la cantidad de organizaciones ni de torneos
  (`tests/api/routes/test_rankings_queries.py`).
- Cuentan los partidos finalizados o cerrados con planilla posterior o jugada a jugada
  (los mismos de los logros y la carrera), por la fecha del partido (`scheduled_at`; sin
  fecha, la de su creación, que no cambia al cargar la planilla), en la hora de
  Argentina.
- Organizaciones: activas, que no son de demo (las de demo no suman nunca al ranking,
  ni entre ellas) y que publican páginas y estadísticas por jugador (la regla de la
  carrera, `achievements.career_organizations`). La zona es la de la organización: su
  ciudad (`city_code`) o su provincia (`province_code`); una sin ciudad no entra.
- Solo las categorías de la organización asociadas a una categoría de ranking (ADR
  0014). Un jugador aparece en cada categoría de ranking donde jugó, con sus partidos
  de esa categoría de ranking.
- Solo mayores a la fecha de hoy: un menor no aparece nunca (ni cuenta para el total).
  Tampoco quien ocultó su perfil de carrera (E13.4): no ocupa lugar y los demás suben.
  Quién puede aparecer se decide en un solo lugar, `_can_rank`.
"""

import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import date

from sqlmodel import Session, col, func, select

from app.domain.box_score import COUNTED, StatLine
from app.domain.efficiency import efficiency
from app.domain.ranking import (
    MIN_GAMES,
    RankingEntry,
    RankingLine,
    collation_key,
    rank,
    window_start,
)
from app.domain.scheduling import day_start, local_day
from app.errors import NotFoundError
from app.models import (
    BoxScoreLine,
    Category,
    CategoryGender,
    Game,
    Group,
    Organization,
    OrgPerson,
    Person,
    PersonRankingPlace,
    PersonRankingPublic,
    Plan,
    RankingCategory,
    RankingCategoryLabel,
    RankingEntryPublic,
    RankingOptionCategory,
    RankingOptionsPublic,
    RankingPublic,
    RankingZone,
    RankingZonePublic,
    Registration,
    RosterEntry,
    Stage,
    Team,
    Tournament,
)
from app.models.common import get_datetime_utc
from app.services import achievements, geo, people, ranking_categories

ZONE_NOT_FOUND = "Esa zona no existe"
GENDER_LABELS = {CategoryGender.MALE: "masculino", CategoryGender.FEMALE: "femenino"}


def today() -> date:
    """El día de hoy en la hora de Argentina (de noche, en UTC ya es mañana)."""
    return local_day(get_datetime_utc())


def category_label(category: RankingCategory) -> RankingCategoryLabel:
    """ "Maxi +35 masculino"."""
    gender = GENDER_LABELS.get(category.gender, "")
    return RankingCategoryLabel(
        id=category.id,
        name=category.name,
        gender=category.gender,
        min_age=category.min_age,
        label=f"{category.name} {gender}".strip(),
    )


def _can_rank(person: Person, as_of: date) -> bool:
    """Si la persona puede aparecer en un ranking (y contar para el total): el único
    filtro por persona, que usan el ranking y los lugares del perfil. Un menor no, ni
    quien ocultó su perfil de carrera (E13.4)."""
    return not person.profile_hidden and not people.is_minor(person, as_of)


def _zone_code(organization: Organization, zone: RankingZone) -> str | None:
    return (
        organization.city_code
        if zone == RankingZone.CITY
        else organization.province_code
    )


def zone_public(
    zone: RankingZone, code: str, organizations: Iterable[Organization] = ()
) -> RankingZonePublic:
    """El nombre de la zona, de la copia de Georef; si el código ya no está en el
    listado, el que guardó la organización (ADR 0014)."""
    if zone == RankingZone.CITY:
        locality = geo.find_locality(code)
        if locality:
            province = geo.find_province(locality.province_id)
            return RankingZonePublic(
                kind=zone,
                code=code,
                name=locality.name,
                province_name=province.name if province else None,
            )
    else:
        found = geo.find_province(code)
        if found:
            return RankingZonePublic(kind=zone, code=code, name=found.name)
    for org in organizations:
        if _zone_code(org, zone) == code:
            name = org.city_name if zone == RankingZone.CITY else org.province_name
            return RankingZonePublic(
                kind=zone,
                code=code,
                name=name or code,
                province_name=org.province_name if zone == RankingZone.CITY else None,
            )
    raise NotFoundError(ZONE_NOT_FOUND)


def _counted(
    session: Session, organizations: Iterable[Organization]
) -> dict[uuid.UUID, Organization]:
    """Las que cuentan para el ranking: activas, no de demo, con ciudad y que publican
    estadísticas por jugador. Los planes se leen en una sola consulta."""
    real = {
        org.id: org
        for org in organizations
        if org.is_active and not org.is_demo and org.city_code and org.province_code
    }
    plan_ids = {org.plan_id for org in real.values()}
    if plan_ids:
        # Quedan en la sesión: `career_organizations` los toma de ahí sin consultar.
        session.exec(select(Plan).where(col(Plan.id).in_(plan_ids))).all()
    shown = achievements.career_organizations(session, real.values())
    return {org_id: org for org_id, org in real.items() if org_id in shown}


def _zone_organizations(
    session: Session, zone: RankingZone, codes: Collection[str]
) -> dict[uuid.UUID, Organization]:
    column = (
        Organization.city_code
        if zone == RankingZone.CITY
        else Organization.province_code
    )
    found = session.exec(
        select(Organization).where(
            col(column).in_(set(codes)),
            col(Organization.is_active),
            col(Organization.is_demo).is_(False),
        )
    ).all()
    return _counted(session, found)


@dataclass(frozen=True)
class _Where:
    organization_id: uuid.UUID
    registration_id: uuid.UUID


@dataclass(frozen=True)
class _Line:
    ranking_category_id: uuid.UUID
    organization: Organization
    person: Person
    line: RankingLine


def _played_at(game: Game) -> date:
    return local_day(game.scheduled_at or game.created_at)


def _lines(
    session: Session,
    ranking_category_ids: Collection[uuid.UUID],
    organizations: dict[uuid.UUID, Organization],
    as_of: date,
) -> list[_Line]:
    """Las planillas que cuentan de esas categorías de ranking en esas organizaciones,
    en una sola consulta. Sin los menores."""
    if not ranking_category_ids or not organizations:
        return []
    since = day_start(window_start(as_of))
    rows = session.exec(
        select(BoxScoreLine, Game, Person, Category)
        .join(Game, col(Game.id) == col(BoxScoreLine.game_id))
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .join(Tournament, col(Tournament.id) == col(Stage.tournament_id))
        .join(Category, col(Category.id) == col(Tournament.category_id))
        .join(RosterEntry, col(RosterEntry.id) == col(BoxScoreLine.roster_entry_id))
        .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
        .join(Person, col(Person.id) == col(OrgPerson.person_id))
        .where(
            col(Category.ranking_category_id).in_(set(ranking_category_ids)),
            col(Game.organization_id).in_(set(organizations)),
            col(Game.status).in_(achievements.COUNTED_STATUS),
            col(Game.detail_level).in_(achievements.DETAILED),
            func.coalesce(Game.scheduled_at, Game.created_at) >= since,
        )
    ).all()
    found = []
    for box, game, person, category in rows:
        ranking_category_id = category.ranking_category_id
        if not _can_rank(person, as_of) or ranking_category_id is None:
            continue
        found.append(
            _Line(
                ranking_category_id=ranking_category_id,
                organization=organizations[game.organization_id],
                person=person,
                line=RankingLine(
                    person=person.id,
                    game=game.id,
                    played_on=_played_at(game),
                    efficiency=efficiency(
                        StatLine(**{name: getattr(box, name) for name in COUNTED})
                    ),
                    sort_name=f"{person.last_name} {person.first_name}",
                    where=_Where(game.organization_id, box.registration_id),
                ),
            )
        )
    return found


def _entries(
    lines: list[_Line], as_of: date
) -> tuple[list[RankingEntry], dict[uuid.UUID, Person]]:
    persons = {x.person.id: x.person for x in lines}
    return rank((x.line for x in lines), as_of), persons


def _team_names(
    session: Session, entries: Iterable[RankingEntry]
) -> dict[uuid.UUID, str]:
    """El equipo del último partido de cada uno, en una consulta."""
    registrations = {
        e.latest.registration_id for e in entries if isinstance(e.latest, _Where)
    }
    if not registrations:
        return {}
    return dict(
        session.exec(
            select(Registration.id, Team.name)
            .join(Team, col(Team.id) == col(Registration.team_id))
            .where(col(Registration.id).in_(registrations))
        ).all()
    )


def _public_entry(
    entry: RankingEntry,
    persons: dict[uuid.UUID, Person],
    organizations: dict[uuid.UUID, Organization],
    teams: dict[uuid.UUID, str],
) -> RankingEntryPublic:
    assert isinstance(entry.person, uuid.UUID)
    person = persons[entry.person]
    where = entry.latest
    assert isinstance(where, _Where)
    organization = organizations[where.organization_id]
    return RankingEntryPublic(
        position=entry.position,
        person_id=person.id,
        name=f"{person.first_name} {person.last_name}",
        profile_link=person.profile_link,
        games=entry.games,
        efficiency_average=round(entry.average, 1),
        organization_name=organization.name,
        organization_slug=organization.slug,
        team_name=teams.get(where.registration_id, ""),
    )


def ranking(
    session: Session, ranking_category_id: uuid.UUID, zone: RankingZone, code: str
) -> RankingPublic:
    """El ranking de una categoría de ranking en una ciudad o una provincia."""
    category = ranking_categories.get_ranking_category(session, ranking_category_id)
    as_of = today()
    organizations = _zone_organizations(session, zone, [code])
    found_zone = zone_public(zone, code, organizations.values())
    entries, persons = _entries(
        _lines(session, [category.id], organizations, as_of), as_of
    )
    teams = _team_names(session, entries)
    return RankingPublic(
        ranking_category=category_label(category),
        zone=found_zone,
        since=window_start(as_of),
        as_of=as_of,
        min_games=MIN_GAMES,
        entries=[_public_entry(e, persons, organizations, teams) for e in entries],
    )


def _sorted_zones(zones: Iterable[RankingZonePublic]) -> list[RankingZonePublic]:
    unique = {zone.code: zone for zone in zones}
    return sorted(
        unique.values(),
        key=lambda z: (collation_key(z.name), collation_key(z.province_name or "")),
    )


def options(session: Session) -> RankingOptionsPublic:
    """Las categorías de ranking con partidos que cuentan en la ventana, y en qué
    ciudades y provincias los hay (para los selectores de la página)."""
    as_of = today()
    rows = session.exec(
        select(Organization, Category.ranking_category_id)
        .distinct()
        .select_from(Game)
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .join(Tournament, col(Tournament.id) == col(Stage.tournament_id))
        .join(Category, col(Category.id) == col(Tournament.category_id))
        .join(Organization, col(Organization.id) == col(Game.organization_id))
        .where(
            col(Category.ranking_category_id).is_not(None),
            col(Organization.is_active),
            col(Organization.is_demo).is_(False),
            col(Organization.city_code).is_not(None),
            col(Game.status).in_(achievements.COUNTED_STATUS),
            col(Game.detail_level).in_(achievements.DETAILED),
            func.coalesce(Game.scheduled_at, Game.created_at)
            >= day_start(window_start(as_of)),
        )
    ).all()
    counted = _counted(session, (org for org, _ in rows))
    cities: dict[uuid.UUID, list[RankingZonePublic]] = defaultdict(list)
    provinces: dict[uuid.UUID, list[RankingZonePublic]] = defaultdict(list)
    for org, ranking_category_id in rows:
        if org.id not in counted or ranking_category_id is None:
            continue
        cities[ranking_category_id].append(
            zone_public(RankingZone.CITY, org.city_code or "", [org])
        )
        provinces[ranking_category_id].append(
            zone_public(RankingZone.PROVINCE, org.province_code or "", [org])
        )
    return RankingOptionsPublic(
        categories=[
            RankingOptionCategory(
                **category_label(category).model_dump(),
                cities=_sorted_zones(cities[category.id]),
                provinces=_sorted_zones(provinces[category.id]),
            )
            for category in ranking_categories.list_ranking_categories(session)
            if category.id in cities
        ],
        min_games=MIN_GAMES,
    )


def person_places(session: Session, person_id: uuid.UUID) -> PersonRankingPublic:
    """Los lugares de una persona en los rankings de su ciudad y su provincia, en cada
    categoría de ranking donde jugó: "2° en Villa María · Maxi +35 masculino". Solo
    donde aparece (llegó al mínimo). Un menor no aparece en ninguno, ni quien ocultó su
    perfil de carrera (E13.4)."""
    person = session.get(Person, person_id)
    if not person:
        raise NotFoundError("Persona no encontrada")
    result = PersonRankingPublic(person_id=person.id, places=[])
    as_of = today()
    if not _can_rank(person, as_of):
        return result
    # Dónde jugó (categoría de ranking y organización), en la ventana.
    mine = session.exec(
        select(Category.ranking_category_id, Organization)
        .distinct()
        .select_from(BoxScoreLine)
        .join(Game, col(Game.id) == col(BoxScoreLine.game_id))
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .join(Tournament, col(Tournament.id) == col(Stage.tournament_id))
        .join(Category, col(Category.id) == col(Tournament.category_id))
        .join(Organization, col(Organization.id) == col(Game.organization_id))
        .join(RosterEntry, col(RosterEntry.id) == col(BoxScoreLine.roster_entry_id))
        .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
        .where(
            OrgPerson.person_id == person.id,
            col(Category.ranking_category_id).is_not(None),
            col(Organization.is_active),
            col(Organization.is_demo).is_(False),
            col(Organization.province_code).is_not(None),
            col(Game.status).in_(achievements.COUNTED_STATUS),
            col(Game.detail_level).in_(achievements.DETAILED),
            func.coalesce(Game.scheduled_at, Game.created_at)
            >= day_start(window_start(as_of)),
        )
    ).all()
    if not mine:
        return result
    person_id = person.id
    organizations = _zone_organizations(
        session, RankingZone.PROVINCE, {org.province_code or "" for _, org in mine}
    )
    played = {
        (ranking_category_id, org.city_code, org.province_code)
        for ranking_category_id, org in mine
        if org.id in organizations and ranking_category_id
    }
    if not played:
        return result
    lines = _lines(session, {p[0] for p in played}, organizations, as_of)
    catalog = {
        category.id: category
        for category in ranking_categories.list_ranking_categories(session)
    }
    order = {category_id: index for index, category_id in enumerate(catalog)}

    def place(
        ranking_category_id: uuid.UUID, zone: RankingZone, code: str
    ) -> PersonRankingPlace | None:
        entries, _ = _entries(
            [
                x
                for x in lines
                if x.ranking_category_id == ranking_category_id
                and _zone_code(x.organization, zone) == code
            ],
            as_of,
        )
        own = next((e for e in entries if e.person == person_id), None)
        if not own:
            return None
        return PersonRankingPlace(
            ranking_category=category_label(catalog[ranking_category_id]),
            zone=zone_public(zone, code, organizations.values()),
            position=own.position,
            total=len(entries),
            games=own.games,
            efficiency_average=round(own.average, 1),
        )

    wanted = sorted(
        {(c, RankingZone.CITY, city) for c, city, _ in played if city}
        | {
            (c, RankingZone.PROVINCE, province) for c, _, province in played if province
        },
        key=lambda w: (order.get(w[0], len(order)), w[1] != RankingZone.CITY, w[2]),
    )
    result.places = [
        found for found in (place(*w) for w in wanted) if found is not None
    ]
    return result
