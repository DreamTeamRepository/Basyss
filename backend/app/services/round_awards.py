"""Premios de un torneo (E12.3): MVP del partido, MVP de la fecha y equipo ideal de la
fecha, más el partido más parejo de cada fecha (para la placa de la fecha, E12.5) y si
terminó el torneo (E12.7).

Reglas que sostiene este módulo (las decisiones están en `app/domain/round_awards.py`):
- Son una **proyección guardada** (#262, ADR 0013), como la tabla de posiciones: las
  tablas `award_*` (`app/models/awards.py`) se reescriben enteras para el torneo con
  `refresh_tournament`, sin commit, en la misma transacción que cambia un partido del
  torneo (`app/services/projections.py` dice desde dónde). `tournament_awards` las
  calcula desde cero y da lo mismo que lo guardado.
- Quien lee (los logros, el resumen de temporada, los premios de la fecha) lee lo
  guardado y nunca recalcula: un torneo sin premios guardados (`AwardTournament`) no
  tiene premios hasta que se reconstruyen (`python -m app.rebuild_standings`).
- Las fechas y sus partidos son los del fixture tal como se muestra
  (`schedule.fixture_for`): en eliminación, con los equipos de cada lado ya resueltos.
  Por eso se guardan los lados de cada partido terminado (`AwardGame`): los lectores no
  vuelven a armar el fixture.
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
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field

from sqlmodel import Session, col, delete, select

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
    AwardGame,
    AwardRound,
    AwardRoundPlayer,
    AwardTournament,
    BoxScoreLine,
    BoxScoreStats,
    DetailLevel,
    Game,
    GamePublic,
    GameReferee,
    GameStatus,
    Group,
    MatchupSidePublic,
    OrgPerson,
    Person,
    RosterEntry,
    Round,
    Stage,
    Tournament,
    TournamentGamePublic,
    get_datetime_utc,
)
from app.services import schedule
from app.services.stages import load_format

COUNTED_STATUS = (GameStatus.FINAL, GameStatus.CLOSED)
DETAILED = (DetailLevel.BOX_SCORE, DetailLevel.PLAY_BY_PLAY)


@dataclass(frozen=True)
class AwardLine:
    """Una persona del equipo ideal: su mejor partido de la fecha y su línea."""

    org_person_id: uuid.UUID
    registration_id: uuid.UUID
    game_id: uuid.UUID
    line: StatLine


@dataclass(frozen=True)
class AwardedGame:
    """Un partido terminado como lo muestra el fixture (los lados resueltos) y la persona
    en la organización que fue su MVP (None sin planilla)."""

    game_id: uuid.UUID
    home_registration_id: uuid.UUID | None
    home_label: str
    away_registration_id: uuid.UUID | None
    away_label: str
    mvp: uuid.UUID | None = None


@dataclass(frozen=True)
class RoundAwards:
    """Los premios de una fecha completa. `ideal_team[0]` es el MVP de la fecha."""

    round_id: uuid.UUID
    group_id: uuid.UUID
    ideal_team: tuple[AwardLine, ...]
    closest_game_id: uuid.UUID | None


@dataclass
class TournamentAwards:
    # Las fechas completas con planillas, en el orden del torneo.
    rounds: list[RoundAwards] = field(default_factory=list)
    # Los partidos terminados del torneo, con su MVP si tienen planilla.
    games: dict[uuid.UUID, AwardedGame] = field(default_factory=dict)
    # Si terminó el torneo entero (E12.7, `season_summary.tournament_finished`).
    finished: bool = False


# --- El cálculo desde cero ------------------------------------------------------------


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
    session: Session, tournament_id: uuid.UUID
) -> dict[uuid.UUID, list[tuple[BoxScoreLine, uuid.UUID, Person]]]:
    """Las líneas de planilla de los partidos que cuentan, por partido, con la persona
    en la organización y la persona."""
    rows = session.exec(
        select(BoxScoreLine, OrgPerson.id, Person)
        .join(RosterEntry, col(RosterEntry.id) == col(BoxScoreLine.roster_entry_id))
        .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
        .join(Person, col(Person.id) == col(OrgPerson.person_id))
        .join(Game, col(Game.id) == col(BoxScoreLine.game_id))
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .where(
            Stage.tournament_id == tournament_id,
            col(Game.status).in_(COUNTED_STATUS),
            col(Game.detail_level).in_(DETAILED),
        )
    ).all()
    by_game: dict[uuid.UUID, list[tuple[BoxScoreLine, uuid.UUID, Person]]] = (
        defaultdict(list)
    )
    for line, org_person_id, person in rows:
        by_game[line.game_id].append((line, org_person_id, person))
    return by_game


def stat_line(line: BoxScoreStats) -> StatLine:
    return StatLine(**{name: getattr(line, name) for name in COUNTED})


def tournament_awards(session: Session, tournament: Tournament) -> TournamentAwards:
    """Los premios del torneo calculados desde cero (lo que guarda `refresh_tournament`)."""
    fmt = load_format(session, tournament)
    awards = TournamentAwards()
    lines = _lines(session, tournament.id)
    # Las fechas de cada cuadro de cada fase, para saber si terminó el torneo (E12.7).
    stages: dict[uuid.UUID, list[list[list[RoundGame]]]] = {
        stage.id: [] for stage in fmt.stages
    }
    for group in fmt.groups:
        group_rounds: list[list[RoundGame]] = []
        stages[group.stage_id].append(group_rounds)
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
                if not finished:
                    continue
                mvp_org_person = None
                if game.detail_level in DETAILED:
                    candidates = []
                    org_people: dict[uuid.UUID, uuid.UUID] = {}
                    for line, org_person_id, person in lines.get(game.id, []):
                        stat = stat_line(line)
                        candidate = Candidate(
                            player=person.id,
                            sort_name=f"{person.last_name} {person.first_name}",
                            efficiency=efficiency(stat),
                            points=stat.points,
                            won=winner is not None and line.registration_id == winner,
                        )
                        candidates.append(candidate)
                        org_people[person.id] = org_person_id
                        round_lines.append(RoundLine(game=game.id, candidate=candidate))
                        by_key[(person.id, game.id)] = AwardLine(
                            org_person_id=org_person_id,
                            registration_id=line.registration_id,
                            game_id=game.id,
                            line=stat,
                        )
                    mvp = game_mvp(candidates)
                    if mvp is not None and isinstance(mvp.player, uuid.UUID):
                        mvp_org_person = org_people[mvp.player]
                awards.games[game.id] = AwardedGame(
                    game_id=game.id,
                    home_registration_id=game.home.registration_id,
                    home_label=game.home.label,
                    away_registration_id=game.away.registration_id,
                    away_label=game.away.label,
                    mvp=mvp_org_person,
                )
            group_rounds.append(round_games)
            if not round_complete(round_games):
                continue
            team = tuple(
                by_key[(line.candidate.player, line.game)]
                for line in ideal_team(round_lines)
                if isinstance(line.candidate.player, uuid.UUID)
                and isinstance(line.game, uuid.UUID)
            )
            if not team:
                continue
            closest = closest_game(round_games)
            awards.rounds.append(
                RoundAwards(
                    round_id=round_.id,
                    group_id=group.id,
                    ideal_team=team,
                    closest_game_id=closest if isinstance(closest, uuid.UUID) else None,
                )
            )
    awards.finished = tournament_finished(list(stages.values()))
    return awards


# --- La proyección guardada -----------------------------------------------------------


def refresh_tournament(session: Session, tournament_id: uuid.UUID) -> None:
    """Reescribe los premios guardados del torneo. Sin commit."""
    tournament = session.get(Tournament, tournament_id)
    if tournament is None:
        return
    for model in (AwardRoundPlayer, AwardRound, AwardGame, AwardTournament):
        session.exec(delete(model).where(col(model.tournament_id) == tournament_id))
    awards = tournament_awards(session, tournament)
    now = get_datetime_utc()
    session.add(
        AwardTournament(
            tournament_id=tournament_id, finished=awards.finished, updated_at=now
        )
    )
    for game in awards.games.values():
        session.add(
            AwardGame(
                game_id=game.game_id,
                tournament_id=tournament_id,
                home_registration_id=game.home_registration_id,
                home_label=game.home_label,
                away_registration_id=game.away_registration_id,
                away_label=game.away_label,
                mvp_org_person_id=game.mvp,
            )
        )
    for index, round_ in enumerate(awards.rounds):
        session.add(
            AwardRound(
                round_id=round_.round_id,
                tournament_id=tournament_id,
                group_id=round_.group_id,
                position=index,
                closest_game_id=round_.closest_game_id,
            )
        )
    # Las fechas antes que su equipo ideal (la clave foránea).
    session.flush()
    for round_ in awards.rounds:
        for position, line in enumerate(round_.ideal_team, start=1):
            session.add(
                AwardRoundPlayer(
                    round_id=round_.round_id,
                    position=position,
                    tournament_id=tournament_id,
                    org_person_id=line.org_person_id,
                    registration_id=line.registration_id,
                    game_id=line.game_id,
                    **{name: getattr(line.line, name) for name in COUNTED},
                )
            )
    session.flush()


def stored_awards(
    session: Session, tournament_id: uuid.UUID
) -> TournamentAwards | None:
    """Los premios guardados del torneo, o None si no tiene (nunca se calcularon)."""
    state = session.get(AwardTournament, tournament_id)
    if state is None:
        return None
    awards = TournamentAwards(finished=state.finished)
    for game in session.exec(
        select(AwardGame).where(AwardGame.tournament_id == tournament_id)
    ):
        awards.games[game.game_id] = AwardedGame(
            game_id=game.game_id,
            home_registration_id=game.home_registration_id,
            home_label=game.home_label,
            away_registration_id=game.away_registration_id,
            away_label=game.away_label,
            mvp=game.mvp_org_person_id,
        )
    players: dict[uuid.UUID, list[AwardLine]] = defaultdict(list)
    for player in session.exec(
        select(AwardRoundPlayer)
        .where(AwardRoundPlayer.tournament_id == tournament_id)
        .order_by(col(AwardRoundPlayer.round_id), col(AwardRoundPlayer.position))
    ):
        players[player.round_id].append(
            AwardLine(
                org_person_id=player.org_person_id,
                registration_id=player.registration_id,
                game_id=player.game_id,
                line=stat_line(player),
            )
        )
    awards.rounds = [
        RoundAwards(
            round_id=round_.round_id,
            group_id=round_.group_id,
            ideal_team=tuple(players[round_.round_id]),
            closest_game_id=round_.closest_game_id,
        )
        for round_ in session.exec(
            select(AwardRound)
            .where(AwardRound.tournament_id == tournament_id)
            .order_by(col(AwardRound.position))
        )
    ]
    return awards


@dataclass(frozen=True)
class PersonAwards:
    """Los premios de varios torneos por persona (para los logros, E12.3): el MVP de
    cada partido y, por (persona, partido), el MVP de la fecha y el equipo ideal."""

    game_mvps: dict[uuid.UUID, uuid.UUID] = field(default_factory=dict)
    round_mvps: set[tuple[uuid.UUID, uuid.UUID]] = field(default_factory=set)
    ideal_teams: set[tuple[uuid.UUID, uuid.UUID]] = field(default_factory=set)


def person_awards(
    session: Session, tournament_ids: Collection[uuid.UUID]
) -> PersonAwards:
    """Los premios guardados de esos torneos, por persona: dos consultas, sin importar
    cuántos torneos sean. Un torneo sin premios guardados no suma ninguno."""
    result = PersonAwards()
    if not tournament_ids:
        return result
    ids = set(tournament_ids)
    for game_id, person_id in session.exec(
        select(AwardGame.game_id, OrgPerson.person_id)
        .join(OrgPerson, col(OrgPerson.id) == col(AwardGame.mvp_org_person_id))
        .where(col(AwardGame.tournament_id).in_(ids))
    ).all():
        result.game_mvps[game_id] = person_id
    for position, game_id, person_id in session.exec(
        select(AwardRoundPlayer.position, AwardRoundPlayer.game_id, OrgPerson.person_id)
        .join(OrgPerson, col(OrgPerson.id) == col(AwardRoundPlayer.org_person_id))
        .where(col(AwardRoundPlayer.tournament_id).in_(ids))
    ).all():
        result.ideal_teams.add((person_id, game_id))
        if position == 1:
            result.round_mvps.add((person_id, game_id))
    return result


def is_finished(session: Session, tournament_id: uuid.UUID) -> bool:
    """Si terminó el torneo, según sus premios guardados (sin guardar, no se sabe: no)."""
    state = session.get(AwardTournament, tournament_id)
    return state is not None and state.finished


def games_public(
    session: Session,
    tournament: Tournament,
    awards: TournamentAwards,
    game_ids: Collection[uuid.UUID],
    team_names: Mapping[uuid.UUID, str],
) -> dict[uuid.UUID, TournamentGamePublic]:
    """Esos partidos terminados como los muestra el fixture, sin volver a armarlo: los
    lados guardados (con el nombre de hoy de cada equipo) y el resto, del partido. Sin
    los nombres de la sede ni de los árbitros (`schedule.annotate`)."""
    ids = [game_id for game_id in game_ids if game_id in awards.games]
    if not ids:
        return {}
    referees: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for game_id, person_id in session.exec(
        select(GameReferee.game_id, OrgPerson.person_id)
        .join(OrgPerson, col(OrgPerson.id) == col(GameReferee.org_person_id))
        .where(col(GameReferee.game_id).in_(ids))
        .order_by(col(GameReferee.created_at))
    ).all():
        referees[game_id].append(person_id)

    def side(registration_id: uuid.UUID | None, label: str) -> MatchupSidePublic:
        return MatchupSidePublic(
            slot_id=None,
            from_matchup_id=None,
            from_result=None,
            label=team_names.get(registration_id, label) if registration_id else label,
            registration_id=registration_id,
        )

    result = {}
    for game, round_name, group_name, stage in session.exec(
        select(Game, Round.name, Group.name, Stage)
        .join(Round, col(Round.id) == col(Game.round_id))
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .where(col(Game.id).in_(ids))
    ).all():
        sides = awards.games[game.id]
        result[game.id] = TournamentGamePublic(
            id=game.id,
            group_id=game.group_id,
            round_id=game.round_id,
            matchup_id=game.matchup_id,
            game_number=game.game_number,
            status=game.status,
            home=side(sides.home_registration_id, sides.home_label),
            away=side(sides.away_registration_id, sides.away_label),
            scheduled_at=game.scheduled_at,
            venue_id=game.venue_id,
            scorekeeper_user_id=game.scorekeeper_user_id,
            referee_ids=referees[game.id],
            home_score=game.home_score,
            away_score=game.away_score,
            periods=game.periods,
            outcome=game.outcome,
            loser_side=game.loser_side,
            detail_level=game.detail_level,
            tournament_id=tournament.id,
            tournament_name=tournament.name,
            stage_id=stage.id,
            stage_name=stage.name,
            group_name=group_name,
            round_name=round_name,
        )
    return result
