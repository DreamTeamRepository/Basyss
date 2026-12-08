"""Logros de las personas (E12.1), para las páginas públicas.

Reglas que sostiene este módulo (la detección está en `app/domain/achievements.py`):
- Se calculan **al leer**, desde las planillas: no hay tabla ni nada que reconstruir, y
  una corrección de la planilla (o un cambio de plan, de organización de demo, de fecha
  del partido) se ve en la próxima lectura.
- Cuentan los partidos finalizados o cerrados con planilla posterior o jugada a jugada,
  de las organizaciones que cuentan para la carrera de la persona
  (`career_organizations`): activas, sin mezclar demo con reales y que publican páginas
  y estadísticas por jugador. Son los mismos partidos que ve el perfil de carrera.
- Orden: fecha y hora del partido; un partido sin fecha usa la de su creación (cuando se
  armó el fixture), que no cambia al cargar o corregir la planilla.
- Solo mayores: un menor no tiene logros públicos (ni en su página ni en la del partido).
- Para sumar una fuente de logros que no sale de la línea de la persona sola (MVP del
  partido, de la fecha, equipo ideal, MVP del público), se suma en `_detect`.
- Premios (E12.3): el MVP del partido, el MVP de la fecha y el equipo ideal de la fecha
  salen de `app/services/round_awards.py`, calculados en el torneo de cada partido con
  todos sus jugadores. El de la fecha va en el partido donde la persona hizo su mejor
  línea de esa fecha.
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
    session: Session, organizations: Iterable[Organization]
) -> set[uuid.UUID]:
    """Las organizaciones (activas) de una persona que cuentan para su carrera y sus
    logros. Primero sin mezclar demo con reales (E11.1) y después las que publican: quien
    jugó en una real nunca ve su carrera armada con la demo, aunque la real no publique."""
    unique = {org.id: org for org in organizations if org.is_active}
    counted = without_demo_mix(unique.values(), lambda org: org.is_demo)
    plans: dict[uuid.UUID, Plan | None] = {}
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
class _Played:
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


def _played(session: Session, person_ids: Collection[uuid.UUID]) -> list[_Played]:
    if not person_ids:
        return []
    rows = session.exec(
        select(BoxScoreLine, OrgPerson.person_id, Game, Stage.tournament_id)
        .join(RosterEntry, col(RosterEntry.id) == col(BoxScoreLine.roster_entry_id))
        .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
        .join(Game, col(Game.id) == col(BoxScoreLine.game_id))
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .where(
            col(OrgPerson.person_id).in_(set(person_ids)),
            col(Game.status).in_(COUNTED_STATUS),
            col(Game.detail_level).in_(DETAILED),
        )
    ).all()
    if not rows:
        return []
    tournaments = {
        t.id: t
        for t in session.exec(
            select(Tournament).where(col(Tournament.id).in_({row[3] for row in rows}))
        )
    }
    organizations = {
        org.id: org
        for org in session.exec(
            select(Organization).where(
                col(Organization.id).in_(
                    {t.organization_id for t in tournaments.values()}
                )
            )
        )
    }
    rounds = dict(
        session.exec(
            select(Round.id, Round.name).where(
                col(Round.id).in_({game.round_id for _, _, game, _ in rows})
            )
        ).all()
    )
    storage = get_storage()
    tournament_sponsors = {}
    for tournament in tournaments.values():
        plan = session.get(Plan, organizations[tournament.organization_id].plan_id)
        tournament_sponsors[tournament.id] = (
            sponsors.public_sponsor(plan, tournament, storage) if plan else None
        )
    teams = dict(
        session.exec(
            select(Registration.id, Team.name)
            .join(Team, col(Team.id) == col(Registration.team_id))
            .where(
                col(Registration.id).in_({line.registration_id for line, *_ in rows})
            )
        ).all()
    )
    return [
        _Played(
            person_id=person_id,
            line=line,
            game=game,
            round_name=rounds.get(game.round_id, ""),
            tournament=tournaments[tournament_id],
            organization=organizations[tournaments[tournament_id].organization_id],
            team_name=teams.get(line.registration_id, ""),
            sponsor=tournament_sponsors[tournament_id],
        )
        for line, person_id, game, tournament_id in rows
    ]


def _opponents(session: Session, played: list[_Played]) -> dict[uuid.UUID, str]:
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
    played: _Played,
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


@dataclass(frozen=True)
class _Awards:
    """Los premios de los torneos de las personas (E12.3): el MVP de cada partido y,
    por (persona, partido), el MVP de la fecha y el equipo ideal de la fecha."""

    game_mvps: dict[uuid.UUID, uuid.UUID]
    round_mvps: set[tuple[uuid.UUID, uuid.UUID]]
    ideal_teams: set[tuple[uuid.UUID, uuid.UUID]]


def _awards(session: Session, played: Iterable[_Played]) -> _Awards:
    result = _Awards(game_mvps={}, round_mvps=set(), ideal_teams=set())
    tournaments = {p.tournament.id: p.tournament for p in played}
    for tournament in tournaments.values():
        awards = round_awards.tournament_awards(session, tournament)
        result.game_mvps.update(awards.game_mvps)
        for round_ in awards.rounds:
            mvp = round_.ideal_team[0]
            result.round_mvps.add((mvp.person.id, mvp.game_id))
            result.ideal_teams.update(
                (line.person.id, line.game_id) for line in round_.ideal_team
            )
    return result


def _detect(
    played: list[_Played],
    awards: _Awards,
    public_mvps: dict[uuid.UUID, tuple[uuid.UUID, int]] | None = None,
) -> list[tuple[Achievement, _Played]]:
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
    session: Session, person_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, list[PublicAchievement]]:
    """Los logros públicos de cada persona (mayor), del más viejo al más nuevo."""
    adults = {
        person.id: person
        for person in session.exec(
            select(Person).where(col(Person.id).in_(set(person_ids)))
        )
        if not people.is_minor(person)
    }
    by_person: dict[uuid.UUID, list[_Played]] = defaultdict(list)
    for p in _played(session, list(adults)):
        by_person[p.person_id].append(p)
    counted: dict[uuid.UUID, list[_Played]] = {}
    for person_id, played in by_person.items():
        shown = career_organizations(session, (p.organization for p in played))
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


def person_achievements(session: Session, person: Person) -> PersonAchievementsPublic:
    found = people_achievements(session, [person.id]).get(person.id, [])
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
