"""Premios de un torneo (E12.3): MVP del partido, MVP de la fecha y equipo ideal de la
fecha, más el partido más parejo de cada fecha (para la placa de la fecha, E12.5).

Reglas que sostiene este módulo (las decisiones están en `app/domain/round_awards.py`):
- Se calculan **al leer** desde las planillas, como los logros (E12.1): no hay tabla ni
  nada que reconstruir, y una corrección se ve en la próxima lectura.
- Las fechas y sus partidos son los del fixture tal como se muestra
  (`schedule.fixture_for`): en eliminación, con los equipos de cada lado ya resueltos.
- Cuentan las líneas de planilla de los partidos finalizados o cerrados con planilla
  posterior o jugada a jugada, de todos los jugadores (también los menores: en público
  se muestran con nombre e inicial; los logros de su perfil los filtra
  `app/services/achievements.py`).
- El ganador de cada partido (desempate del MVP) sale del resultado cargado, como en la
  planilla (`box_scores.read_box_score`).
- Es del torneo: nunca mezcla partidos de otro torneo ni de otra organización.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field

from sqlmodel import Session, col, select

from app.domain.box_score import COUNTED, StatLine
from app.domain.efficiency import Candidate, efficiency, game_mvp
from app.domain.results import Outcome, stored_result
from app.domain.results import Side as ResultSide
from app.domain.round_awards import (
    RoundGame,
    RoundLine,
    closest_game,
    ideal_team,
    round_complete,
)
from app.domain.season_summary import tournament_finished
from app.models import (
    BoxScoreLine,
    DetailLevel,
    Game,
    GamePublic,
    GameStatus,
    Group,
    OrgPerson,
    Person,
    RosterEntry,
    Stage,
    Tournament,
    TournamentGamePublic,
)
from app.services import schedule
from app.services.stages import TournamentFormat, load_format

COUNTED_STATUS = (GameStatus.FINAL, GameStatus.CLOSED)
DETAILED = (DetailLevel.BOX_SCORE, DetailLevel.PLAY_BY_PLAY)


@dataclass(frozen=True)
class AwardLine:
    """Una persona del equipo ideal: su mejor partido de la fecha y su línea."""

    person: Person
    registration_id: uuid.UUID
    game_id: uuid.UUID
    line: StatLine


@dataclass(frozen=True)
class RoundAwards:
    """Los premios de una fecha completa. `ideal_team[0]` es el MVP de la fecha."""

    round_id: uuid.UUID
    round_name: str
    group: Group
    stage_name: str
    ideal_team: list[AwardLine]
    closest_game: TournamentGamePublic | None


@dataclass
class TournamentAwards:
    format: TournamentFormat
    # Las fechas completas con planillas, en el orden del torneo.
    rounds: list[RoundAwards] = field(default_factory=list)
    # El MVP de cada partido con planilla: partido -> persona.
    game_mvps: dict[uuid.UUID, uuid.UUID] = field(default_factory=dict)
    # Si terminó el torneo entero (E12.7, `season_summary.tournament_finished`).
    finished: bool = False


def _winner(game: GamePublic) -> uuid.UUID | None:
    """La inscripción que ganó el partido terminado (None si no hay resultado)."""
    if (
        game.status not in COUNTED_STATUS
        or game.outcome is None
        or game.home_score is None
        or game.away_score is None
    ):
        return None
    result = stored_result(
        game.home_score, game.away_score, game.outcome, game.loser_side
    )
    side = game.home if result.winner == ResultSide.HOME else game.away
    return side.registration_id


def _lines(
    session: Session, tournament: Tournament
) -> dict[uuid.UUID, list[tuple[BoxScoreLine, Person]]]:
    """Las líneas de planilla de los partidos que cuentan, por partido."""
    rows = session.exec(
        select(BoxScoreLine, Person)
        .join(RosterEntry, col(RosterEntry.id) == col(BoxScoreLine.roster_entry_id))
        .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
        .join(Person, col(Person.id) == col(OrgPerson.person_id))
        .join(Game, col(Game.id) == col(BoxScoreLine.game_id))
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .where(
            Stage.tournament_id == tournament.id,
            col(Game.status).in_(COUNTED_STATUS),
            col(Game.detail_level).in_(DETAILED),
        )
    ).all()
    by_game: dict[uuid.UUID, list[tuple[BoxScoreLine, Person]]] = defaultdict(list)
    for line, person in rows:
        by_game[line.game_id].append((line, person))
    return by_game


def _stat_line(line: BoxScoreLine) -> StatLine:
    return StatLine(**{name: getattr(line, name) for name in COUNTED})


def tournament_awards(session: Session, tournament: Tournament) -> TournamentAwards:
    fmt = load_format(session, tournament)
    awards = TournamentAwards(format=fmt)
    lines = _lines(session, tournament)
    # Las fechas de cada cuadro de cada fase, para saber si terminó el torneo (E12.7).
    stages: dict[uuid.UUID, list[list[list[RoundGame]]]] = {
        stage.id: [] for stage in fmt.stages
    }
    for group in fmt.groups:
        stage = fmt.stage_by_id[group.stage_id]
        group_rounds: list[list[RoundGame]] = []
        stages[stage.id].append(group_rounds)
        for round_ in schedule.fixture_for(session, fmt, group).rounds:
            wins_needed = {m.id: m.best_of // 2 + 1 for m in round_.matchups}
            round_games: list[RoundGame] = []
            round_lines: list[RoundLine] = []
            by_key: dict[tuple[uuid.UUID, uuid.UUID], AwardLine] = {}
            for game in round_.games:
                winner = _winner(game)
                finished = game.status in COUNTED_STATUS
                round_games.append(
                    RoundGame(
                        game=game.id,
                        finished=finished,
                        matchup=game.matchup_id,
                        winner=winner,
                        wins_needed=wins_needed.get(game.matchup_id, 1)
                        if game.matchup_id
                        else 1,
                        played=game.outcome == Outcome.PLAYED,
                        home_score=game.home_score,
                        away_score=game.away_score,
                    )
                )
                if not finished or game.detail_level not in DETAILED:
                    continue
                candidates = []
                for line, person in lines.get(game.id, []):
                    stat = _stat_line(line)
                    candidate = Candidate(
                        player=person.id,
                        sort_name=f"{person.last_name} {person.first_name}",
                        efficiency=efficiency(stat),
                        points=stat.points,
                        won=winner is not None and line.registration_id == winner,
                    )
                    candidates.append(candidate)
                    round_lines.append(RoundLine(game=game.id, candidate=candidate))
                    by_key[(person.id, game.id)] = AwardLine(
                        person=person,
                        registration_id=line.registration_id,
                        game_id=game.id,
                        line=stat,
                    )
                mvp = game_mvp(candidates)
                if mvp is not None and isinstance(mvp.player, uuid.UUID):
                    awards.game_mvps[game.id] = mvp.player
            group_rounds.append(round_games)
            if not round_complete(round_games):
                continue
            team = [
                by_key[(line.candidate.player, line.game)]
                for line in ideal_team(round_lines)
                if isinstance(line.candidate.player, uuid.UUID)
                and isinstance(line.game, uuid.UUID)
            ]
            if not team:
                continue
            closest = closest_game(round_games)
            closest_public = next(
                (
                    TournamentGamePublic(
                        **game.model_dump(),
                        tournament_id=tournament.id,
                        tournament_name=tournament.name,
                        stage_id=stage.id,
                        stage_name=stage.name,
                        group_name=group.name,
                        round_name=round_.name,
                    )
                    for game in round_.games
                    if game.id == closest
                ),
                None,
            )
            awards.rounds.append(
                RoundAwards(
                    round_id=round_.id,
                    round_name=round_.name,
                    group=group,
                    stage_name=stage.name,
                    ideal_team=team,
                    closest_game=closest_public,
                )
            )
    awards.finished = tournament_finished(list(stages.values()))
    return awards
