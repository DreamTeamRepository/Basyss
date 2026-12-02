"""Alineación de cada equipo para un partido (E6.1).

Reglas que sostiene este módulo (las de la alineación están en `app/domain/lineup.py`):
- El equipo tiene que ser uno de los dos del partido (con equipos ya definidos).
- Los jugadores salen del plantel de esa inscripción, vigentes el día del partido (el
  día programado en la hora de Argentina; sin día, hoy). Solo entradas con el rol
  jugador: el cuerpo técnico del plantel no juega (E3.16).
- El entrenador es una persona de la organización con el rol entrenador.
- La cargan el administrador, el planillero del partido y los delegados del equipo. Un
  partido cerrado solo lo toca el administrador.
- Guardar reemplaza la alineación entera.
"""

import uuid
from datetime import date

from sqlmodel import Session, col, delete, select

from app.domain.game_status import Actor
from app.domain.lineup import LineupEntry, check_lineup, is_active_on
from app.domain.roster import RosterRole
from app.domain.ruleset import effective_ruleset
from app.domain.scheduling import local_day
from app.errors import ForbiddenError, NotFoundError, UnprocessableError
from app.models import (
    Game,
    GameLineupsPublic,
    GameStatus,
    Lineup,
    LineupPlayer,
    LineupPlayerPublic,
    LineupPublic,
    LineupUpdate,
    Organization,
    OrgPerson,
    OrgPersonRole,
    Person,
    PersonRole,
    Registration,
    RosterEntry,
    Team,
    Tournament,
    User,
    get_datetime_utc,
)
from app.services import schedule
from app.services.teams import is_team_delegate


def _game_day(game: Game) -> date:
    return local_day(game.scheduled_at or get_datetime_utc())


def _sides(
    session: Session, organization: Organization, tournament: Tournament, game: Game
) -> tuple[uuid.UUID | None, uuid.UUID | None]:
    public = schedule.game_public(session, organization, tournament, game)
    return public.home.registration_id, public.away.registration_id


def _lineup_public(
    session: Session, registration_id: uuid.UUID, game: Game
) -> LineupPublic:
    registration = session.get(Registration, registration_id)
    assert registration
    team = session.get(Team, registration.team_id)
    assert team
    lineup = session.exec(
        select(Lineup).where(
            Lineup.game_id == game.id, Lineup.registration_id == registration_id
        )
    ).first()
    players: list[LineupPlayerPublic] = []
    coach_id = coach_name = None
    if lineup:
        rows = session.exec(
            select(LineupPlayer, RosterEntry, Person)
            .join(RosterEntry, col(RosterEntry.id) == col(LineupPlayer.roster_entry_id))
            .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
            .join(Person, col(Person.id) == col(OrgPerson.person_id))
            .where(LineupPlayer.lineup_id == lineup.id)
            .order_by(
                col(LineupPlayer.starter).desc(),
                col(LineupPlayer.jersey_number),
                col(Person.last_name),
            )
        ).all()
        players = [
            LineupPlayerPublic(
                roster_entry_id=entry.id,
                person_id=person.id,
                first_name=person.first_name,
                last_name=person.last_name,
                jersey_number=player.jersey_number,
                starter=player.starter,
                captain=player.captain,
            )
            for player, entry, person in rows
        ]
        if lineup.coach_org_person_id:
            org_person = session.get(OrgPerson, lineup.coach_org_person_id)
            coach = session.get(Person, org_person.person_id) if org_person else None
            if coach:
                coach_id, coach_name = coach.id, f"{coach.first_name} {coach.last_name}"
    return LineupPublic(
        registration_id=registration_id,
        team_name=team.name,
        players=players,
        coach_person_id=coach_id,
        coach_name=coach_name,
    )


def read_lineups(
    session: Session, organization: Organization, tournament: Tournament, game: Game
) -> GameLineupsPublic:
    home, away = _sides(session, organization, tournament, game)
    return GameLineupsPublic(
        game_id=game.id,
        max_players=effective_ruleset(tournament.ruleset).lineup_max_players,
        home=_lineup_public(session, home, game) if home else None,
        away=_lineup_public(session, away, game) if away else None,
    )


def _check_can_edit(
    session: Session, game: Game, registration: Registration, user: User, actor: Actor
) -> None:
    if game.status == GameStatus.CLOSED and actor != Actor.ADMIN:
        raise ForbiddenError("El partido está cerrado: lo corrige el administrador")
    if actor in (Actor.ADMIN, Actor.SCOREKEEPER):
        return
    team = session.get(Team, registration.team_id)
    assert team
    if not is_team_delegate(session, team, user):
        raise ForbiddenError(
            "La alineación la cargan el planillero del partido, el delegado del equipo "
            "o el administrador"
        )


def _coach(
    session: Session, organization: Organization, person_id: uuid.UUID | None
) -> uuid.UUID | None:
    if person_id is None:
        return None
    org_person = session.exec(
        select(OrgPerson)
        .join(OrgPersonRole, col(OrgPersonRole.org_person_id) == col(OrgPerson.id))
        .where(
            OrgPerson.organization_id == organization.id,
            OrgPerson.person_id == person_id,
            OrgPersonRole.role == PersonRole.COACH,
        )
    ).first()
    if not org_person:
        raise UnprocessableError(
            "El entrenador tiene que ser una persona con el rol entrenador en la "
            "organización"
        )
    return org_person.id


def save_lineup(
    session: Session,
    organization: Organization,
    tournament: Tournament,
    game: Game,
    registration_id: uuid.UUID,
    user: User,
    actor: Actor,
    data: LineupUpdate,
) -> GameLineupsPublic:
    if registration_id not in _sides(session, organization, tournament, game):
        raise NotFoundError("Ese equipo no juega este partido")
    registration = session.get(Registration, registration_id)
    assert registration
    _check_can_edit(session, game, registration, user, actor)

    entries = {
        entry.id: entry
        for entry in session.exec(
            select(RosterEntry).where(
                RosterEntry.registration_id == registration_id,
                # Solo jugadores: el cuerpo técnico (E3.16) no entra en la alineación.
                RosterEntry.role == RosterRole.PLAYER,
                col(RosterEntry.id).in_([p.roster_entry_id for p in data.players]),
            )
        ).all()
    }
    day = _game_day(game)
    for player in data.players:
        entry = entries.get(player.roster_entry_id)
        if entry is None or not is_active_on(entry.joined_on, entry.left_on, day):
            raise UnprocessableError(
                "Los jugadores tienen que estar en el plantel del equipo el día del "
                "partido"
            )
    numbered = [
        LineupEntry(
            player=p.roster_entry_id,
            jersey_number=p.jersey_number
            if p.jersey_number is not None
            else entries[p.roster_entry_id].jersey_number,
            starter=p.starter,
            captain=p.captain,
        )
        for p in data.players
    ]
    check_lineup(numbered, effective_ruleset(tournament.ruleset).lineup_max_players)
    coach = _coach(session, organization, data.coach_person_id)

    lineup = session.exec(
        select(Lineup).where(
            Lineup.game_id == game.id, Lineup.registration_id == registration_id
        )
    ).first()
    if lineup is None:
        lineup = Lineup(game_id=game.id, registration_id=registration_id)
    lineup.coach_org_person_id = coach
    lineup.updated_at = get_datetime_utc()
    session.add(lineup)
    session.flush()
    session.exec(delete(LineupPlayer).where(col(LineupPlayer.lineup_id) == lineup.id))
    for item in numbered:
        assert isinstance(item.player, uuid.UUID)
        session.add(
            LineupPlayer(
                lineup_id=lineup.id,
                roster_entry_id=item.player,
                jersey_number=item.jersey_number,
                starter=item.starter,
                captain=item.captain,
            )
        )
    session.commit()
    return read_lineups(session, organization, tournament, game)
