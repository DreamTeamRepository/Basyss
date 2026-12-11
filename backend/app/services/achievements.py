"""Logros de las personas (E12.1), para las páginas públicas.

Reglas que sostiene este módulo (la detección está en `app/domain/achievements.py`):
- Se calculan **al leer**, desde las planillas y los premios guardados de cada torneo
  (ADR 0013): no hay tabla de logros, y una corrección de la planilla (que rehace los
  premios en la misma transacción) o un cambio de plan, de organización de demo o de
  fecha del partido se ve en la próxima lectura.
- Cuentan los partidos finalizados o cerrados con planilla posterior o jugada a jugada,
  de las organizaciones que cuentan para la carrera de la persona
  (`career_organizations`): activas, sin mezclar demo con reales y que publican páginas
  y estadísticas por jugador. Son los mismos partidos que ve el perfil de carrera.
- Orden: fecha y hora del partido; un partido sin fecha usa la de su creación (cuando se
  armó el fixture), que no cambia al cargar o corregir la planilla.
- Solo mayores: un menor no tiene logros públicos (ni en su página ni en la del partido).
  Tampoco quien ocultó su perfil de carrera (E13.4).
- Para sumar una fuente de logros que no sale de la línea de la persona sola (MVP del
  partido, de la fecha, equipo ideal, MVP del público), se suma en `_detect`.
- Premios (E12.3): el MVP del partido, el MVP de la fecha y el equipo ideal de la fecha
  se leen de la proyección guardada de cada torneo (`app/services/round_awards.py`,
  #262), calculada con todos sus jugadores. El de la fecha va en el partido donde la
  persona hizo su mejor línea de esa fecha. Un torneo sin premios guardados no suma
  premios (no hay un segundo camino que los calcule al leer).
"""

import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass

from sqlmodel import Session, col, select

from app.core.storage import get_storage
from app.domain.achievements import (
    KIND_ORDER,
    RECORD_STATS,
    Achievement,
    AchievementKind,
    PersonGame,
    detect,
    stat_value,
)
from app.domain.box_score import COUNTED, StatLine
from app.domain.demo import without_demo_mix
from app.models import (
    AchievementLine,
    BoxScoreLine,
    DetailLevel,
    Feature,
    Game,
    GameAchievementsPublic,
    GameStatus,
    Group,
    GroupSlot,
    Organization,
    OrgPerson,
    Person,
    PersonAchievementsPublic,
    Plan,
    PublicAchievement,
    Registration,
    RosterEntry,
    Round,
    SponsorPublic,
    Stage,
    Team,
    Tournament,
)
from app.services import people, public_mvp, round_awards, sponsors

COUNTED_STATUS = (GameStatus.FINAL, GameStatus.CLOSED)
DETAILED = (DetailLevel.BOX_SCORE, DetailLevel.PLAY_BY_PLAY)


def career_organizations(
    session: Session,
    organizations: Iterable[Organization],
    plans: dict[uuid.UUID, Plan | None] | None = None,
) -> set[uuid.UUID]:
    """Las organizaciones (activas) de una persona que cuentan para su carrera y sus
    logros. Primero sin mezclar demo con reales (E11.1) y después las que publican: quien
    jugó en una real nunca ve su carrera armada con la demo, aunque la real no publique.

    `plans`: los planes ya leídos, para quien la llama por muchas personas (el sitemap
    de perfiles, la asignación de links): se comparten entre llamadas y cada plan se lee
    una vez. El mapa de identidad de la sesión no alcanza: guarda referencias débiles y
    el plan se vuelve a pedir en cada llamada."""
    unique = {org.id: org for org in organizations if org.is_active}
    counted = without_demo_mix(unique.values(), lambda org: org.is_demo)
    if plans is None:
        plans = {}
    shown = set()
    for org in counted:
        if org.plan_id not in plans:
            plans[org.plan_id] = session.get(Plan, org.plan_id)
        plan = plans[org.plan_id]
        if (
            plan
            and Feature.PUBLIC_SITE in plan.features
            and Feature.PLAYER_STATS in plan.features
        ):
            shown.add(org.id)
    return shown


@dataclass(frozen=True)
class PlayedGame:
    """Un partido de una persona, con lo que se publica de dónde pasó."""

    person_id: uuid.UUID
    line: BoxScoreLine
    game: Game
    round_name: str
    tournament: Tournament
    organization: Organization
    team_name: str
    # El sponsor del torneo (si el plan lo incluye), para la placa del logro (E12.4).
    sponsor: SponsorPublic | None = None


def _played(session: Session, person_ids: Collection[uuid.UUID]) -> list[PlayedGame]:
    """Los partidos que cuentan de esas personas, en dos consultas (#262): las líneas con
    su partido y su equipo, y dónde está cada fecha (torneo y organización)."""
    if not person_ids:
        return []
    rows = session.exec(
        select(BoxScoreLine, OrgPerson.person_id, Game, Team.name)
        .join(RosterEntry, col(RosterEntry.id) == col(BoxScoreLine.roster_entry_id))
        .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
        .join(Game, col(Game.id) == col(BoxScoreLine.game_id))
        .join(Registration, col(Registration.id) == col(BoxScoreLine.registration_id))
        .join(Team, col(Team.id) == col(Registration.team_id))
        .where(
            col(OrgPerson.person_id).in_(set(person_ids)),
            col(Game.status).in_(COUNTED_STATUS),
            col(Game.detail_level).in_(DETAILED),
        )
    ).all()
    if not rows:
        return []
    where = {
        round_id: (round_name, tournament, organization)
        for round_id, round_name, tournament, organization in session.exec(
            select(Round.id, Round.name, Tournament, Organization)
            .join(Group, col(Group.id) == col(Round.group_id))
            .join(Stage, col(Stage.id) == col(Group.stage_id))
            .join(Tournament, col(Tournament.id) == col(Stage.tournament_id))
            .join(Organization, col(Organization.id) == col(Tournament.organization_id))
            .where(col(Round.id).in_({game.round_id for _, _, game, _ in rows}))
        ).all()
    }
    storage = get_storage()
    tournament_sponsors: dict[uuid.UUID, SponsorPublic | None] = {}
    for _, tournament, organization in where.values():
        if tournament.id not in tournament_sponsors:
            plan = session.get(Plan, organization.plan_id)
            tournament_sponsors[tournament.id] = (
                sponsors.public_sponsor(plan, tournament, storage) if plan else None
            )
    return [
        PlayedGame(
            person_id=person_id,
            line=line,
            game=game,
            round_name=where[game.round_id][0],
            tournament=where[game.round_id][1],
            organization=where[game.round_id][2],
            team_name=team_name,
            sponsor=tournament_sponsors[where[game.round_id][1].id],
        )
        for line, person_id, game, team_name in rows
    ]


def _opponents(session: Session, played: list[PlayedGame]) -> dict[uuid.UUID, str]:
    """El rival de cada línea (por id de la línea): el otro cupo del partido."""
    slots = {
        slot_id
        for p in played
        for slot_id in (p.game.home_slot_id, p.game.away_slot_id)
        if slot_id
    }
    if not slots:
        return {}
    by_slot = {
        slot_id: (registration_id, name)
        for slot_id, registration_id, name in session.exec(
            select(GroupSlot.id, GroupSlot.registration_id, Team.name)
            .join(Registration, col(Registration.id) == col(GroupSlot.registration_id))
            .join(Team, col(Team.id) == col(Registration.team_id))
            .where(col(GroupSlot.id).in_(slots))
        ).all()
    }
    result = {}
    for p in played:
        for slot_id in (p.game.home_slot_id, p.game.away_slot_id):
            side = by_slot.get(slot_id) if slot_id else None
            if side and side[0] != p.line.registration_id:
                result[p.line.id] = side[1]
    return result


def _stat_line(line: BoxScoreLine) -> StatLine:
    return StatLine(**{name: getattr(line, name) for name in COUNTED})


def _public(
    achievement: Achievement,
    person: Person,
    played: PlayedGame,
    opponent: str | None,
) -> PublicAchievement:
    stat_line = _stat_line(played.line)
    return PublicAchievement(
        # Única también en la página del partido, donde hay logros de varias personas.
        key=f"{achievement.kind}:{achievement.stat or ''}:{played.game.id}:{person.id}"
        + (
            f":{achievement.value}"
            if achievement.kind == AchievementKind.POINTS_MILESTONE
            else ""
        ),
        kind=achievement.kind,
        stat=achievement.stat,
        value=achievement.value,
        previous=achievement.previous,
        current=achievement.current,
        stats=list(achievement.stats),
        best=achievement.best,
        person_id=person.id,
        name=f"{person.first_name} {person.last_name}",
        game_id=played.game.id,
        played_at=played.game.scheduled_at,
        organization_slug=played.organization.slug,
        organization_name=played.organization.name,
        tournament_id=played.tournament.id,
        tournament_name=played.tournament.name,
        round_name=played.round_name,
        team_name=played.team_name,
        opponent_name=opponent,
        line=AchievementLine(
            **{
                stat: stat_value(stat_line, stat)
                for stat in AchievementLine.model_fields
            }
        ),
        sponsor=played.sponsor,
    )


def _awards(
    session: Session, played: Iterable[PlayedGame]
) -> round_awards.PersonAwards:
    """Los premios guardados de los torneos de esos partidos (#262): siempre las mismas
    consultas, sin importar cuántos torneos jugó cada persona."""
    return round_awards.person_awards(session, {p.tournament.id for p in played})


def _detect(
    played: list[PlayedGame],
    awards: round_awards.PersonAwards,
    public_mvps: dict[uuid.UUID, tuple[uuid.UUID, int]] | None = None,
) -> list[tuple[Achievement, PlayedGame]]:
    """Los logros de UNA persona sobre sus partidos que cuentan, del más viejo al más
    nuevo. Acá se suman las fuentes que no salen de su línea sola (E12.3 en adelante):
    `public_mvps`, el MVP del público de cada partido (persona y votos, E12.6)."""
    by_game = {p.game.id: p for p in played}
    public_mvps = public_mvps or {}
    found = detect(
        PersonGame(
            game=p.game.id,
            played_at=p.game.scheduled_at or p.game.created_at,
            line=_stat_line(p.line),
            game_mvp=awards.game_mvps.get(p.game.id) == p.person_id,
            round_mvp=(p.person_id, p.game.id) in awards.round_mvps,
            round_ideal_team=(p.person_id, p.game.id) in awards.ideal_teams,
            public_mvp_votes=(
                public_mvps[p.game.id][1]
                if public_mvps.get(p.game.id, (None,))[0] == p.person_id
                else None
            ),
        )
        for p in by_game.values()
    )
    return [(a, by_game[a.game]) for a in found if isinstance(a.game, uuid.UUID)]


def people_achievements(
    session: Session,
    person_ids: Collection[uuid.UUID],
    persons: Collection[Person] | None = None,
) -> dict[uuid.UUID, list[PublicAchievement]]:
    """Los logros públicos de cada persona (mayor y con el perfil sin ocultar), del más
    viejo al más nuevo. Con `persons`, las personas ya leídas (no se vuelven a pedir)."""
    found = (
        persons
        if persons is not None
        else session.exec(select(Person).where(col(Person.id).in_(set(person_ids))))
    )
    adults = {
        person.id: person
        for person in found
        if person.id in person_ids and people.has_public_profile(person)
    }
    by_person: dict[uuid.UUID, list[PlayedGame]] = defaultdict(list)
    for p in _played(session, list(adults)):
        by_person[p.person_id].append(p)
    return _achievements(session, adults, by_person)


def _achievements(
    session: Session,
    adults: dict[uuid.UUID, Person],
    by_person: dict[uuid.UUID, list[PlayedGame]],
) -> dict[uuid.UUID, list[PublicAchievement]]:
    counted: dict[uuid.UUID, list[PlayedGame]] = {}
    plans: dict[uuid.UUID, Plan | None] = {}
    for person_id, played in by_person.items():
        shown = career_organizations(session, (p.organization for p in played), plans)
        counted[person_id] = [p for p in played if p.organization.id in shown]
    opponents = _opponents(session, [p for ps in counted.values() for p in ps])
    awards = _awards(session, (p for ps in counted.values() for p in ps))
    public_mvps = public_mvp.winners(
        session, {p.game.id for ps in counted.values() for p in ps}
    )
    return {
        person_id: [
            _public(a, adults[person_id], p, opponents.get(p.line.id))
            for a, p in _detect(played, awards, public_mvps)
        ]
        for person_id, played in counted.items()
    }


def person_history(
    session: Session, person: Person
) -> tuple[list[PublicAchievement], list[PlayedGame]]:
    """Los logros de la persona (vacíos si es menor o lo ocultó) y sus partidos que cuentan, de todas
    sus organizaciones (sin la regla de la carrera): el resumen de temporada saca de ahí
    su mejor partido sin volver a pedir las planillas (#262)."""
    played = _played(session, [person.id])
    if not people.has_public_profile(person):
        return [], played
    found = _achievements(
        session, {person.id: person}, {person.id: played} if played else {}
    )
    return found.get(person.id, []), played


def person_achievements(session: Session, person: Person) -> PersonAchievementsPublic:
    found = people_achievements(session, [person.id], [person]).get(person.id, [])
    # Del partido más nuevo al más viejo; dentro de un partido, en el orden de siempre.
    order = {game_id: index for index, game_id in enumerate(a.game_id for a in found)}
    newest_first = sorted(found, key=lambda a: -order[a.game_id])
    return PersonAchievementsPublic(person_id=person.id, achievements=newest_first)


def game_achievements(session: Session, game: Game) -> GameAchievementsPublic:
    """Los logros que pasaron en el partido: los de cada persona con planilla en él."""
    result = GameAchievementsPublic(game_id=game.id, achievements=[])
    if game.status not in COUNTED_STATUS or game.detail_level not in DETAILED:
        return result
    person_ids = session.exec(
        select(OrgPerson.person_id)
        .join(RosterEntry, col(RosterEntry.org_person_id) == col(OrgPerson.id))
        .join(BoxScoreLine, col(BoxScoreLine.roster_entry_id) == col(RosterEntry.id))
        .where(BoxScoreLine.game_id == game.id)
    ).all()
    found = people_achievements(session, set(person_ids))
    stats = {stat: index for index, stat in enumerate(RECORD_STATS)}
    result.achievements = sorted(
        (a for listed in found.values() for a in listed if a.game_id == game.id),
        key=lambda a: (KIND_ORDER[a.kind], stats.get(a.stat or "", 0), a.name),
    )
    return result
