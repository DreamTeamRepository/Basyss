"""Link propio del perfil de carrera (E13.2): cuándo nace, cuándo cambia y a dónde
redirige un link viejo. Cómo se arma está en `app/domain/profile_link.py`.

Reglas que sostiene este módulo:
- Nace con el primer partido que cuenta de la persona siendo mayor: finalizado o
  cerrado, con planilla o jugada a jugada, de una organización que cuenta para su
  carrera (`achievements.career_organizations`). Se asigna donde se rehacen las
  proyecciones del torneo (`projections.refresh_tournament`, para quienes tienen
  planilla en él), al cambiar si una organización es de demo, si está activa o su plan
  (`organizations.update_organization`) y con `python -m app.assign_profile_links`, que lo hace para todas las
  personas (idempotente; por fecha de creación de la persona).
- Un menor no recibe link; lo recibe en la próxima reconstrucción o asignación después
  de cumplir 18. Si ya tenía uno (se corrigió la fecha de nacimiento), lo conserva pero
  su perfil responde 404.
- Persona solo de demo (todas las organizaciones que cuentan para su carrera son de
  demo): `-demo` al final. Si pasa a tener partidos reales que cuentan, recibe el link
  normal y el de demo redirige.
- No cambia al cambiar de equipo u organización. Al cambiar el nombre o el apellido
  (una corrección aprobada o cualquier edición de la identidad, `people._apply_identity`)
  pasa al del nombre nuevo. En una fusión, el link de la persona de origen redirige a la
  de destino (`people.merge_people`).
- Los links viejos se guardan en `ProfileLinkRedirect` y nunca se reasignan a otra
  persona: un link compartido sigue llegando a la misma persona.
"""

import logging
import uuid
from collections import defaultdict
from collections.abc import Collection
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.domain import profile_link
from app.models import (
    BoxScoreLine,
    DetailLevel,
    Game,
    GameStatus,
    Group,
    Organization,
    OrgPerson,
    Person,
    Plan,
    ProfileLinkRedirect,
    RosterEntry,
    Stage,
)
from app.services import achievements, people

logger = logging.getLogger(__name__)

COUNTED_STATUS = (GameStatus.FINAL, GameStatus.CLOSED)
DETAILED = (DetailLevel.BOX_SCORE, DetailLevel.PLAY_BY_PLAY)


def _counted() -> Any:
    """Las organizaciones donde cada persona tiene un partido que cuenta (sin la regla
    de la carrera, que se aplica después)."""
    return (
        select(OrgPerson.person_id, Organization)
        .distinct()
        .select_from(BoxScoreLine)
        .join(Game, col(Game.id) == col(BoxScoreLine.game_id))
        .join(RosterEntry, col(RosterEntry.id) == col(BoxScoreLine.roster_entry_id))
        .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
        .join(Organization, col(Organization.id) == col(OrgPerson.organization_id))
        .where(
            col(Game.status).in_(COUNTED_STATUS),
            col(Game.detail_level).in_(DETAILED),
        )
    )


def counted_organizations(
    session: Session, person_ids: Collection[uuid.UUID] | None = None
) -> dict[uuid.UUID, list[Organization]]:
    """Por persona, las organizaciones con partidos suyos que cuentan. Sin `person_ids`,
    las de todas las personas (para la asignación de todos y el sitemap)."""
    query = _counted()
    if person_ids is not None:
        if not person_ids:
            return {}
        query = query.where(col(OrgPerson.person_id).in_(set(person_ids)))
    found: dict[uuid.UUID, list[Organization]] = defaultdict(list)
    for person_id, organization in session.exec(query).all():
        found[person_id].append(organization)
    return found


def demo_only(
    session: Session,
    organizations: Collection[Organization],
    plans: dict[uuid.UUID, Plan | None] | None = None,
) -> bool | None:
    """Si la carrera de la persona sale solo de organizaciones de demo; None si ninguna
    cuenta para su carrera (todavía no tiene perfil). `plans`: los planes ya leídos,
    compartidos entre personas (ver `achievements.career_organizations`)."""
    shown = achievements.career_organizations(session, organizations, plans)
    if not shown:
        return None
    return all(org.is_demo for org in organizations if org.id in shown)


def _taken(session: Session, person: Person, link: str) -> bool:
    """Si el link es (o fue) de otra persona."""
    other = session.exec(
        select(Person.id).where(Person.profile_link == link, Person.id != person.id)
    ).first()
    if other:
        return True
    redirect = session.get(ProfileLinkRedirect, link)
    return redirect is not None and redirect.person_id != person.id


def _set(session: Session, person: Person, link: str) -> None:
    """Le pone el link a la persona; el que tenía queda redirigiendo."""
    own = session.get(ProfileLinkRedirect, link)
    if own is not None:
        # Vuelve a un link suyo de antes: deja de ser viejo.
        session.delete(own)
        session.flush()
    if person.profile_link:
        session.add(ProfileLinkRedirect(link=person.profile_link, person_id=person.id))
    person.profile_link = link
    session.add(person)
    session.flush()


def assign(session: Session, person: Person, demo: bool) -> str:
    """El link vigente de la persona: el que tiene, si sale de su nombre (y de si es de
    demo); si no, uno nuevo. Sin commit. Si otra transacción toma el mismo link al
    mismo tiempo, no se asigna ahora (se asigna en la próxima reconstrucción)."""
    base = profile_link.base_link(person.first_name, person.last_name, demo)
    current = person.profile_link
    if current and profile_link.fits(base, current):
        return current
    link = profile_link.choose(base, lambda link: _taken(session, person, link))
    try:
        with session.begin_nested():
            _set(session, person, link)
    except IntegrityError:  # pragma: no cover - carrera entre dos transacciones
        logger.warning("No se pudo asignar el link %s a %s", link, person.id)
        session.refresh(person)
    return person.profile_link or ""


def refresh_people(session: Session, person_ids: Collection[uuid.UUID]) -> None:
    """Asigna o pone al día el link de esas personas (las mayores con carrera)."""
    if not person_ids:
        return
    persons = {
        person.id: person
        for person in session.exec(
            select(Person)
            .where(col(Person.id).in_(set(person_ids)))
            .order_by(col(Person.created_at), col(Person.id))
        ).all()
    }
    organizations = counted_organizations(session, list(persons))
    plans: dict[uuid.UUID, Plan | None] = {}
    for person_id, person in persons.items():
        if people.is_minor(person):
            continue
        demo = demo_only(session, organizations.get(person_id, []), plans)
        if demo is None:
            continue
        assign(session, person, demo)


def _is_demo_link(person: Person) -> bool:
    base = profile_link.base_link(person.first_name, person.last_name, demo=True)
    return bool(person.profile_link) and profile_link.fits(
        base, person.profile_link or ""
    )


def refresh_tournament(session: Session, tournament_id: uuid.UUID) -> None:
    """Los links de quienes tienen un partido que cuenta en el torneo y todavía no
    tienen link (o tienen el de demo y el torneo es real). Sin commit: lo llama
    `projections.refresh_tournament`, en la misma transacción que la planilla."""
    rows = session.exec(
        select(Person, Organization.is_demo)
        .distinct()
        .select_from(BoxScoreLine)
        .join(Game, col(Game.id) == col(BoxScoreLine.game_id))
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .join(RosterEntry, col(RosterEntry.id) == col(BoxScoreLine.roster_entry_id))
        .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
        .join(Person, col(Person.id) == col(OrgPerson.person_id))
        .join(Organization, col(Organization.id) == col(OrgPerson.organization_id))
        .where(
            Stage.tournament_id == tournament_id,
            col(Game.status).in_(COUNTED_STATUS),
            col(Game.detail_level).in_(DETAILED),
        )
    ).all()
    pending = [
        person.id
        for person, is_demo in rows
        if not people.is_minor(person)
        and (not person.profile_link or (not is_demo and _is_demo_link(person)))
    ]
    refresh_people(session, pending)


def refresh_organization(session: Session, organization_id: uuid.UUID) -> None:
    """Los links de quienes tienen partidos que cuentan en la organización, cuando
    cambia si es de demo, si está activa o su plan. Sin commit."""
    person_ids = session.exec(
        _counted().where(Organization.id == organization_id)
    ).all()
    refresh_people(session, {person_id for person_id, _ in person_ids})


def rename(session: Session, person: Person, old_first: str, old_last: str) -> None:
    """Después de cambiar el nombre o el apellido: si tenía link, pasa al del nombre
    nuevo (el viejo redirige). Sin commit."""
    if not person.profile_link:
        return
    old_demo = profile_link.base_link(old_first, old_last, demo=True)
    assign(session, person, profile_link.fits(old_demo, person.profile_link))


def merge(session: Session, source: Person, target: Person) -> None:
    """Antes de borrar la persona de origen de una fusión: su link y sus links viejos
    redirigen a la de destino. Sin commit."""
    for redirect in session.exec(
        select(ProfileLinkRedirect).where(ProfileLinkRedirect.person_id == source.id)
    ).all():
        redirect.person_id = target.id
        session.add(redirect)
    if source.profile_link:
        link = source.profile_link
        source.profile_link = None
        session.add(source)
        session.flush()
        session.add(ProfileLinkRedirect(link=link, person_id=target.id))
    session.flush()


def resolve(session: Session, link: str) -> Person | None:
    """La persona de un link, vigente o viejo."""
    person = session.exec(select(Person).where(Person.profile_link == link)).first()
    if person:
        return person
    redirect = session.get(ProfileLinkRedirect, link)
    return session.get(Person, redirect.person_id) if redirect else None


def sitemap_links(session: Session) -> list[str]:
    """Los links propios que se indexan: de mayores con carrera pública, sin ocultar
    (E13.4) y que no sale solo de organizaciones de demo (la demo no se indexa), en
    orden alfabético."""
    organizations = counted_organizations(session)
    # Cada plan se lee una vez: sin esto, una consulta por persona.
    plans: dict[uuid.UUID, Plan | None] = {}
    links = []
    for person in session.exec(
        select(Person).where(col(Person.profile_link).is_not(None))
    ).all():
        if (
            not people.has_public_profile(person)
            or not person.profile_link
            or person.id not in organizations
        ):
            continue
        if demo_only(session, organizations[person.id], plans) is False:
            links.append(person.profile_link)
    return sorted(links)


def assign_all(session: Session) -> int:
    """Asigna o pone al día los links de todas las personas que les corresponde, en el
    orden en que se crearon. Idempotente. Devuelve cuántas tienen link."""
    organizations = counted_organizations(session)
    refresh_people(session, list(organizations))
    session.commit()
    return len(
        session.exec(
            select(Person.id).where(col(Person.profile_link).is_not(None))
        ).all()
    )
