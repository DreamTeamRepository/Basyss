"""Perfil de carrera por link propio (E13.2): lo que muestra `/j/<link>`.

Reglas que sostiene este módulo:
- Se calcula **al leer**, como los logros (ADR 0013), desde las proyecciones guardadas
  (`PlayerTournamentStats`, premios) y las planillas.
- Cuentan las organizaciones de la carrera de la persona
  (`achievements.career_organizations`: activas, sin mezclar demo con reales y que
  publican páginas y estadísticas por jugador). Son las mismas de sus logros.
- Solo mayores con link propio: un menor no tiene perfil (404), aunque tenga un link de
  antes de corregir su fecha de nacimiento.
- Un perfil oculto por quien reclamó a la persona (E13.4) responde 404, también por sus
  links viejos, y no se enlaza desde otras páginas (`public_link`).
- Un link viejo (corrección de nombre, demo que pasó a real, fusión) responde el perfil
  con el link vigente en `link`: la página pasa a ese.
- La temporada actual es el torneo del último partido que cuenta, con su lugar entre
  los líderes del torneo (como el resumen de temporada, E12.7).
- Las consultas no crecen con la cantidad de torneos (tope de
  `tests/api/routes/test_achievements_queries.py`).
"""

import uuid
from collections import defaultdict
from datetime import datetime

from sqlmodel import Session, col, select

from app.domain.achievements import stat_value
from app.domain.box_score import COUNTED, StatLine
from app.errors import NotFoundError
from app.models import (
    AchievementLine,
    GroupSlot,
    Organization,
    OrgPerson,
    Person,
    PlayerTournamentStats,
    Registration,
    RosterEntry,
    Season,
    Team,
    Tournament,
)
from app.models.public import (
    ProfileGame,
    ProfileSeason,
    ProfileTournament,
    PublicProfile,
)
from app.services import achievements, people, profile_links, season_summary
from app.services.teams import team_brands

PROFILE_NOT_FOUND = "Perfil no encontrado"

Row = tuple[PlayerTournamentStats, Tournament, Organization, Season, Team]


def _rows(session: Session, person_id: uuid.UUID) -> list[Row]:
    """Sus números en cada torneo (de organizaciones activas), con la temporada y el
    equipo de cada inscripción: dos consultas."""
    rows = [
        (stats, tournament, organization, team)
        for stats, tournament, organization, team in session.exec(
            select(PlayerTournamentStats, Tournament, Organization, Team)
            .join(
                OrgPerson, col(OrgPerson.id) == col(PlayerTournamentStats.org_person_id)
            )
            .join(
                Tournament,
                col(Tournament.id) == col(PlayerTournamentStats.tournament_id),
            )
            .join(Organization, col(Organization.id) == col(Tournament.organization_id))
            .join(
                Registration,
                col(Registration.id) == col(PlayerTournamentStats.registration_id),
            )
            .join(Team, col(Team.id) == col(Registration.team_id))
            .where(OrgPerson.person_id == person_id, col(Organization.is_active))
        ).all()
        if stats.games > 0
    ]
    if not rows:
        return []
    seasons = {
        season.id: season
        for season in session.exec(
            select(Season).where(
                col(Season.id).in_({tournament.season_id for _, tournament, *_ in rows})
            )
        ).all()
    }
    return [
        (stats, tournament, organization, seasons[tournament.season_id], team)
        for stats, tournament, organization, team in rows
    ]


def _tournament(rows: list[Row]) -> ProfileTournament:
    """Un torneo: sus números sumando las inscripciones y el equipo con el que más
    jugó."""
    _, tournament, organization, season, _ = rows[0]
    main = max(rows, key=lambda row: (row[0].games, row[0].updated_at))
    return ProfileTournament(
        organization_slug=organization.slug,
        organization_name=organization.name,
        tournament_id=tournament.id,
        tournament_name=tournament.name,
        season_name=season.name,
        team_name=main[4].name,
        totals=season_summary.tournament_totals(row[0] for row in rows),
    )


def _sides(
    session: Session, played: list[achievements.PlayedGame]
) -> dict[uuid.UUID, tuple[uuid.UUID | None, str]]:
    """La inscripción y el equipo de cada cupo de esos partidos: una consulta."""
    slots = {
        slot_id
        for p in played
        for slot_id in (p.game.home_slot_id, p.game.away_slot_id)
        if slot_id
    }
    if not slots:
        return {}
    return {
        slot_id: (registration_id, name)
        for slot_id, registration_id, name in session.exec(
            select(GroupSlot.id, GroupSlot.registration_id, Team.name)
            .join(Registration, col(Registration.id) == col(GroupSlot.registration_id))
            .join(Team, col(Team.id) == col(Registration.team_id))
            .where(col(GroupSlot.id).in_(slots))
        ).all()
    }


def _game(
    p: achievements.PlayedGame, sides: dict[uuid.UUID, tuple[uuid.UUID | None, str]]
) -> ProfileGame:
    home = sides.get(p.game.home_slot_id) if p.game.home_slot_id else None
    away = sides.get(p.game.away_slot_id) if p.game.away_slot_id else None
    is_home = home is not None and home[0] == p.line.registration_id
    rival = away if is_home else home
    line = StatLine(**{name: getattr(p.line, name) for name in COUNTED})
    return ProfileGame(
        game_id=p.game.id,
        played_at=p.game.scheduled_at,
        organization_slug=p.organization.slug,
        tournament_id=p.tournament.id,
        tournament_name=p.tournament.name,
        round_name=p.round_name,
        team_name=p.team_name,
        opponent_name=rival[1] if rival else None,
        team_score=p.game.home_score if is_home else p.game.away_score,
        opponent_score=p.game.away_score if is_home else p.game.home_score,
        line=AchievementLine(
            **{stat: stat_value(line, stat) for stat in AchievementLine.model_fields}
        ),
    )


def _played_at(p: achievements.PlayedGame) -> datetime:
    return p.game.scheduled_at or p.game.created_at


def public_profile(session: Session, link: str) -> PublicProfile:
    """El perfil de la persona de ese link (vigente o viejo). 404 si no existe, es menor,
    lo ocultó (E13.4) o no tiene partidos que cuenten en su carrera."""
    person = profile_links.resolve(session, link)
    if not person or not person.profile_link or not people.has_public_profile(person):
        raise NotFoundError(PROFILE_NOT_FOUND)
    all_rows = _rows(session, person.id)
    shown = achievements.career_organizations(session, (row[2] for row in all_rows))
    rows = [row for row in all_rows if row[2].id in shown]
    if not rows:
        raise NotFoundError(PROFILE_NOT_FOUND)
    found, all_played = achievements.person_history(session, person)
    played = sorted(
        (p for p in all_played if p.organization.id in shown),
        key=lambda p: (_played_at(p), p.game.id),
    )
    by_tournament: dict[uuid.UUID, list[Row]] = defaultdict(list)
    for row in rows:
        by_tournament[row[1].id].append(row)
    last = {p.tournament.id: _played_at(p) for p in played}
    order = sorted(
        by_tournament,
        key=lambda t_id: (
            last.get(t_id, by_tournament[t_id][0][1].created_at),
            by_tournament[t_id][0][1].created_at,
        ),
        reverse=True,
    )
    tournaments = [_tournament(by_tournament[t_id]) for t_id in order]
    current_rows = by_tournament[order[0]]
    current_tournament = current_rows[0][1]
    latest = [p for p in played if p.tournament.id == current_tournament.id]
    entry = (
        session.get(RosterEntry, latest[-1].line.roster_entry_id) if latest else None
    )
    team = max(current_rows, key=lambda row: (row[0].games, row[0].updated_at))[4]
    current = ProfileSeason(
        **tournaments[0].model_dump(),
        jersey_number=entry.jersey_number if entry else None,
        team_short_name=team.short_name,
        team_brand=team_brands(session, team.organization_id).get(team.id),
        leaders=season_summary.leader_places(session, current_tournament, person.id),
    )
    sides = _sides(session, played)
    # Los logros, del partido más nuevo al más viejo (como en la página de la persona).
    game_order = {
        game_id: index for index, game_id in enumerate(a.game_id for a in found)
    }
    return PublicProfile(
        link=person.profile_link,
        person_id=person.id,
        first_name=person.first_name,
        last_name=person.last_name,
        name=f"{person.first_name} {person.last_name}",
        is_demo=all(row[2].is_demo for row in rows),
        claimed=person.user_id is not None,
        organizations=len({row[2].id for row in rows}),
        totals=season_summary.tournament_totals(row[0] for row in rows),
        current=current,
        achievements=sorted(found, key=lambda a: -game_order[a.game_id]),
        games=[_game(p, sides) for p in played],
        tournaments=tournaments,
    )


def public_link(person: Person) -> str | None:
    """El link propio de la persona para enlazarla desde otra página pública: null si
    es menor, lo ocultó (E13.4) o todavía no tiene."""
    if not people.has_public_profile(person):
        return None
    return person.profile_link
