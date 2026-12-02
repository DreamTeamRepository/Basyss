"""Estadísticas acumuladas por jugador y equipo (E6.3).

Reglas que sostiene este módulo (la suma está en `app/domain/box_score.aggregate`):
- Cuentan las planillas de los partidos finalizados o cerrados del torneo.
- `PlayerTournamentStats` se reescribe entera para el torneo en la misma transacción que
  cada planilla o cambio de estado (`refresh_tournament`, sin commit). `rebuild_all` la
  reconstruye desde cero para todos los torneos.
- Por partido, la planilla misma (`box_score_line`). Por equipo y por organización, se
  suman al leer desde la proyección del jugador.
"""

import uuid
from collections import defaultdict

from sqlmodel import Session, col, delete, select

from app.domain.box_score import COUNTED, StatLine, Totals, aggregate
from app.models import (
    BoxScoreLine,
    Game,
    GameStatus,
    Group,
    OrgPerson,
    Person,
    PlayerStatsPublic,
    PlayerTournamentStats,
    Registration,
    RosterEntry,
    Stage,
    StatTotals,
    Team,
    TeamStatsPublic,
    Tournament,
    TournamentStatsPublic,
    get_datetime_utc,
)

COUNTED_STATUS = (GameStatus.FINAL, GameStatus.CLOSED)
STAT_NAMES = ("games", *COUNTED)


def tournament_of_game(session: Session, game: Game) -> uuid.UUID:
    group = session.get(Group, game.group_id)
    assert group
    stage = session.get(Stage, group.stage_id)
    assert stage
    return stage.tournament_id


def compute(
    session: Session, tournament_id: uuid.UUID
) -> dict[tuple[uuid.UUID, uuid.UUID], Totals]:
    """Lo acumulado por (inscripción, persona en la organización), desde cero."""
    rows = session.exec(
        select(BoxScoreLine, RosterEntry.org_person_id)
        .join(Game, col(Game.id) == col(BoxScoreLine.game_id))
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .join(RosterEntry, col(RosterEntry.id) == col(BoxScoreLine.roster_entry_id))
        .where(
            Stage.tournament_id == tournament_id,
            col(Game.status).in_(COUNTED_STATUS),
        )
    ).all()
    return aggregate(
        (
            (line.registration_id, org_person_id),
            StatLine(**{name: getattr(line, name) for name in COUNTED}),
        )
        for line, org_person_id in rows
    )


def refresh_tournament(session: Session, tournament_id: uuid.UUID) -> None:
    """Reescribe la proyección del torneo. Sin commit."""
    session.exec(
        delete(PlayerTournamentStats).where(
            col(PlayerTournamentStats.tournament_id) == tournament_id
        )
    )
    now = get_datetime_utc()
    for (registration_id, org_person_id), totals in compute(
        session, tournament_id
    ).items():
        session.add(
            PlayerTournamentStats(
                tournament_id=tournament_id,
                registration_id=registration_id,
                org_person_id=org_person_id,
                updated_at=now,
                **{name: getattr(totals, name) for name in STAT_NAMES},
            )
        )


def rebuild_all(session: Session) -> int:
    ids = session.exec(select(Tournament.id)).all()
    for tournament_id in ids:
        refresh_tournament(session, tournament_id)
    session.commit()
    return len(ids)


def _derived(stats: StatTotals) -> dict[str, int]:
    points = 2 * stats.two_made + 3 * stats.three_made + stats.free_made
    return {
        "points": points,
        "rebounds": stats.offensive_rebounds + stats.defensive_rebounds,
    }


def read_tournament_stats(
    session: Session, tournament: Tournament
) -> TournamentStatsPublic:
    rows = session.exec(
        select(PlayerTournamentStats, Person, Team)
        .join(OrgPerson, col(OrgPerson.id) == col(PlayerTournamentStats.org_person_id))
        .join(Person, col(Person.id) == col(OrgPerson.person_id))
        .join(
            Registration,
            col(Registration.id) == col(PlayerTournamentStats.registration_id),
        )
        .join(Team, col(Team.id) == col(Registration.team_id))
        .where(PlayerTournamentStats.tournament_id == tournament.id)
        .order_by(col(Team.name), col(Person.last_name), col(Person.first_name))
    ).all()
    players: list[PlayerStatsPublic] = []
    teams: dict[uuid.UUID, Totals] = defaultdict(Totals)
    team_names: dict[uuid.UUID, str] = {}
    team_games: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for stats, person, team in rows:
        values = {name: getattr(stats, name) for name in STAT_NAMES}
        players.append(
            PlayerStatsPublic(
                **values,
                **_derived(stats),
                person_id=person.id,
                first_name=person.first_name,
                last_name=person.last_name,
                registration_id=stats.registration_id,
                team_name=team.name,
            )
        )
        total = teams[stats.registration_id]
        for name in COUNTED:
            setattr(total, name, getattr(total, name) + getattr(stats, name))
        team_names[stats.registration_id] = team.name
    # Partidos del equipo: los partidos con planilla de ese equipo.
    for game_id, registration_id in session.exec(
        select(BoxScoreLine.game_id, BoxScoreLine.registration_id)
        .join(Game, col(Game.id) == col(BoxScoreLine.game_id))
        .where(
            col(BoxScoreLine.registration_id).in_(list(teams)),
            col(Game.status).in_(COUNTED_STATUS),
        )
    ).all():
        team_games[registration_id].add(game_id)
    team_list = []
    for registration_id, total in teams.items():
        total.games = len(team_games[registration_id])
        team_stats = StatTotals(**{name: getattr(total, name) for name in STAT_NAMES})
        team_list.append(
            TeamStatsPublic(
                **team_stats.model_dump(),
                **_derived(team_stats),
                registration_id=registration_id,
                team_name=team_names[registration_id],
            )
        )
    team_list.sort(key=lambda t: t.team_name)
    return TournamentStatsPublic(
        tournament_id=tournament.id, players=players, teams=team_list
    )
