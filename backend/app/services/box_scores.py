"""Planilla posterior de un partido (E6.2).

Reglas que sostiene este módulo (las de cada línea están en `app/domain/box_score.py`):
- Cada línea es de un jugador de la alineación de ese equipo (E6.1): sin alineación no
  hay planilla.
- La cargan el administrador y el planillero del partido, con el partido en juego o
  finalizado; uno cerrado, solo el administrador. Un W.O. no lleva planilla.
- Guardar reemplaza la planilla del equipo y sube el partido a "planilla posterior" sin
  tocar su resultado (409 si se intenta en un W.O.).
- Si la suma de puntos no da el resultado, se avisa (`warning`), no se bloquea.
"""

import uuid

from sqlmodel import Session, col, delete, select

from app.domain.box_score import StatLine, check_line, points_warning
from app.domain.efficiency import Candidate, efficiency, game_mvp
from app.domain.game_status import Actor
from app.domain.results import Outcome
from app.domain.ruleset import effective_ruleset
from app.errors import ConflictError, ForbiddenError, NotFoundError, UnprocessableError
from app.models import (
    BoxScoreLine,
    BoxScoreLinePublic,
    BoxScoreStats,
    BoxScoreUpdate,
    DetailLevel,
    Game,
    GameBoxScorePublic,
    GameStatus,
    Lineup,
    LineupPlayer,
    Organization,
    OrgPerson,
    Person,
    Registration,
    RosterEntry,
    Team,
    TeamBoxScorePublic,
    Tournament,
    get_datetime_utc,
)
from app.services import projections, schedule

STAT_FIELDS = tuple(BoxScoreStats.model_fields)


def _stat_line(stats: BoxScoreStats) -> StatLine:
    return StatLine(**{name: getattr(stats, name) for name in STAT_FIELDS})


def _team(
    session: Session, game: Game, registration_id: uuid.UUID, score: int | None
) -> TeamBoxScorePublic:
    registration = session.get(Registration, registration_id)
    assert registration
    team = session.get(Team, registration.team_id)
    assert team
    rows = session.exec(
        select(BoxScoreLine, RosterEntry, Person, LineupPlayer)
        .join(RosterEntry, col(RosterEntry.id) == col(BoxScoreLine.roster_entry_id))
        .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
        .join(Person, col(Person.id) == col(OrgPerson.person_id))
        # Sin alineación (un partido cargado jugada a jugada, E7.4) la planilla sale igual.
        .join(
            Lineup,
            (col(Lineup.game_id) == game.id)
            & (col(Lineup.registration_id) == registration_id),
            isouter=True,
        )
        .join(
            LineupPlayer,
            (col(LineupPlayer.lineup_id) == col(Lineup.id))
            & (col(LineupPlayer.roster_entry_id) == col(BoxScoreLine.roster_entry_id)),
            isouter=True,
        )
        .where(
            BoxScoreLine.game_id == game.id,
            BoxScoreLine.registration_id == registration_id,
        )
        .order_by(col(LineupPlayer.starter).desc(), col(LineupPlayer.jersey_number))
    ).all()
    lines = [
        BoxScoreLinePublic(
            **{name: getattr(line, name) for name in STAT_FIELDS},
            roster_entry_id=entry.id,
            person_id=person.id,
            first_name=person.first_name,
            last_name=person.last_name,
            jersey_number=player.jersey_number if player else entry.jersey_number,
            starter=bool(player and player.starter),
            points=_stat_line(line).points,
            rebounds=_stat_line(line).rebounds,
            efficiency=efficiency(_stat_line(line)),
        )
        for line, entry, person, player in rows
    ]
    stat_lines = [_stat_line(line) for line in lines]
    return TeamBoxScorePublic(
        registration_id=registration_id,
        team_name=team.name,
        lines=lines,
        points=sum(s.points for s in stat_lines),
        warning=points_warning(team.short_name, stat_lines, score),
    )


def read_box_score(
    session: Session, organization: Organization, tournament: Tournament, game: Game
) -> GameBoxScorePublic:
    public = schedule.game_public(session, organization, tournament, game)
    home, away = public.home.registration_id, public.away.registration_id
    home_box = _team(session, game, home, public.home_score) if home else None
    away_box = _team(session, game, away, public.away_score) if away else None
    winner = None
    if public.home_score is not None and public.away_score is not None:
        winner = home if public.home_score > public.away_score else away
    by_entry: dict[uuid.UUID, BoxScoreLinePublic] = {}
    candidates: list[Candidate] = []
    for team_box in (home_box, away_box):
        for line in team_box.lines if team_box else []:
            by_entry[line.roster_entry_id] = line
            candidates.append(
                Candidate(
                    player=line.roster_entry_id,
                    sort_name=f"{line.last_name} {line.first_name}",
                    efficiency=line.efficiency,
                    points=line.points,
                    won=team_box is not None and team_box.registration_id == winner,
                )
            )
    mvp = game_mvp(candidates)
    return GameBoxScorePublic(
        game_id=game.id,
        detail_level=game.detail_level,
        home=home_box,
        away=away_box,
        mvp=next(
            (line for key, line in by_entry.items() if mvp and key == mvp.player), None
        ),
    )


def save_box_score(
    session: Session,
    organization: Organization,
    tournament: Tournament,
    game: Game,
    registration_id: uuid.UUID,
    actor: Actor,
    data: BoxScoreUpdate,
) -> GameBoxScorePublic:
    public = schedule.game_public(session, organization, tournament, game)
    if registration_id not in (
        public.home.registration_id,
        public.away.registration_id,
    ):
        raise NotFoundError("Ese equipo no juega este partido")
    if actor == Actor.OTHER:
        raise ForbiddenError(
            "La planilla la cargan el planillero del partido o el administrador"
        )
    if game.status == GameStatus.SCHEDULED:
        raise ConflictError("Poné el partido en juego antes de cargar la planilla")
    if game.status == GameStatus.CLOSED and actor != Actor.ADMIN:
        raise ForbiddenError("El partido está cerrado: lo corrige el administrador")
    if game.outcome == Outcome.FORFEIT:
        raise ConflictError("Un W.O. no lleva planilla: no hubo partido")
    if game.detail_level == DetailLevel.PLAY_BY_PLAY:
        raise ConflictError(
            "Este partido se carga jugada a jugada: la planilla sale de las jugadas"
        )

    lineup = session.exec(
        select(Lineup).where(
            Lineup.game_id == game.id, Lineup.registration_id == registration_id
        )
    ).first()
    in_lineup = (
        set(
            session.exec(
                select(LineupPlayer.roster_entry_id).where(
                    LineupPlayer.lineup_id == lineup.id
                )
            ).all()
        )
        if lineup
        else set()
    )
    if not in_lineup:
        raise ConflictError("Cargá primero la alineación del equipo")
    ids = [line.roster_entry_id for line in data.lines]
    if len(set(ids)) != len(ids):
        raise UnprocessableError("Hay un jugador repetido en la planilla")
    if not set(ids) <= in_lineup:
        raise UnprocessableError(
            "Todos los jugadores de la planilla van en la alineación"
        )
    foul_limit = effective_ruleset(tournament.ruleset).personal_foul_limit
    for line in data.lines:
        check_line(_stat_line(line), foul_limit)

    session.exec(
        delete(BoxScoreLine).where(
            col(BoxScoreLine.game_id) == game.id,
            col(BoxScoreLine.registration_id) == registration_id,
        )
    )
    now = get_datetime_utc()
    for line in data.lines:
        session.add(
            BoxScoreLine(
                **line.model_dump(),
                game_id=game.id,
                registration_id=registration_id,
                updated_at=now,
            )
        )
    game.detail_level = DetailLevel.BOX_SCORE
    game.updated_at = now
    session.add(game)
    session.flush()
    if projections.counts(game):
        projections.refresh_tournament(session, tournament.id)
    session.commit()
    session.refresh(game)
    return read_box_score(session, organization, tournament, game)
