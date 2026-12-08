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
from app.domain.efficiency import (
    LEADER_STATS,
    Candidate,
    LeaderCandidate,
    SeasonCandidate,
    efficiency,
    game_mvp,
    leaders,
    tournament_mvp,
)
from app.domain.ruleset import effective_ruleset
from app.models import (
    BoxScoreLine,
    Game,
    GameStatus,
    Group,
    LeaderPublic,
    OrgPerson,
    Person,
    PlayerStatsPublic,
    PlayerTournamentStats,
    Registration,
    RosterEntry,
    Round,
    RoundMvpPublic,
    Stage,
    StatLeadersPublic,
    StatTotals,
    Team,
    TeamStatsPublic,
    Tournament,
    TournamentLeadersPublic,
    TournamentStatsPublic,
    get_datetime_utc,
)
from app.services.teams import team_brands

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
        eff = efficiency(Totals(**values))
        players.append(
            PlayerStatsPublic(
                **values,
                **_derived(stats),
                efficiency=eff,
                efficiency_average=round(eff / stats.games, 1) if stats.games else 0.0,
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
    min_percent = effective_ruleset(tournament.ruleset).leaders_min_games_percent
    season = tournament_mvp(
        [
            SeasonCandidate(
                player=index,
                sort_name=f"{p.last_name} {p.first_name}",
                games=p.games,
                team_games=len(team_games[p.registration_id]),
                total_efficiency=p.efficiency,
                points=p.points,
            )
            for index, p in enumerate(players)
        ],
        min_percent,
    )
    return TournamentStatsPublic(
        tournament_id=tournament.id,
        players=players,
        teams=team_list,
        mvp=players[season.player]
        if season and isinstance(season.player, int)
        else None,
        round_mvps=_round_mvps(session, tournament),
    )


def _round_mvps(session: Session, tournament: Tournament) -> list[RoundMvpPublic]:
    """El MVP de cada fecha o ronda con planillas, en el orden del torneo. "Ganador" para
    el desempate: el equipo con más puntos en la planilla de ese partido."""
    rows = session.exec(
        select(BoxScoreLine, Round)
        .join(Game, col(Game.id) == col(BoxScoreLine.game_id))
        .join(Round, col(Round.id) == col(Game.round_id))
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .where(
            Stage.tournament_id == tournament.id,
            col(Game.status).in_(COUNTED_STATUS),
        )
        .order_by(col(Stage.order), col(Group.created_at), col(Round.number))
    ).all()
    if not rows:
        return []
    people = dict(
        session.exec(
            select(RosterEntry.id, Person)
            .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
            .join(Person, col(Person.id) == col(OrgPerson.person_id))
            .where(col(RosterEntry.id).in_({line.roster_entry_id for line, _ in rows}))
        ).all()
    )
    teams = dict(
        session.exec(
            select(Registration.id, Team.name)
            .join(Team, col(Team.id) == col(Registration.team_id))
            .where(Registration.tournament_id == tournament.id)
        ).all()
    )
    groups = dict(session.exec(select(Group.id, Group.name)).all())
    game_points: dict[uuid.UUID, dict[uuid.UUID, int]] = defaultdict(
        lambda: defaultdict(int)
    )
    stats = []
    for line, round_ in rows:
        stat = StatLine(**{name: getattr(line, name) for name in COUNTED})
        game_points[line.game_id][line.registration_id] += stat.points
        stats.append((line, round_, stat))
    by_round: dict[uuid.UUID, list[tuple[Candidate, RoundMvpPublic]]] = {}
    for line, round_, stat in stats:
        points = game_points[line.game_id]
        won = points[line.registration_id] > max(
            (v for k, v in points.items() if k != line.registration_id), default=0
        )
        person = people[line.roster_entry_id]
        entries = by_round.setdefault(round_.id, [])
        eff = efficiency(stat)
        entries.append(
            (
                Candidate(
                    player=len(entries),
                    sort_name=f"{person.last_name} {person.first_name}",
                    efficiency=eff,
                    points=stat.points,
                    won=won,
                ),
                RoundMvpPublic(
                    round_id=round_.id,
                    round_name=round_.name,
                    group_name=groups.get(round_.group_id, ""),
                    person_id=person.id,
                    name=f"{person.first_name} {person.last_name}",
                    team_name=teams.get(line.registration_id, ""),
                    efficiency=eff,
                ),
            )
        )
    result: list[RoundMvpPublic] = []
    for entries in by_round.values():
        best = game_mvp([candidate for candidate, _ in entries])
        if best is not None and isinstance(best.player, int):
            result.append(entries[best.player][1])
    return result


def read_leaders(
    session: Session, tournament: Tournament, limit: int | None = 5
) -> TournamentLeadersPublic:
    """Los líderes del torneo en cada estadística (E6.5), desde la proyección. Con
    `limit=None`, el ranking entero (para el lugar de cada uno en su resumen, E12.7)."""
    data = read_tournament_stats(session, tournament)
    team_games = {t.registration_id: t.games for t in data.teams}
    candidates = [
        LeaderCandidate(
            player=index,
            sort_name=f"{p.last_name} {p.first_name}",
            games=p.games,
            team_games=team_games.get(p.registration_id, p.games),
            totals={stat: getattr(p, stat) for stat in LEADER_STATS},
        )
        for index, p in enumerate(data.players)
    ]
    percent = effective_ruleset(tournament.ruleset).leaders_min_games_percent
    # La sigla y la marca de cada equipo inscripto, para la placa de líderes (E11.8).
    brands = team_brands(session, tournament.organization_id)
    sides = {
        registration_id: (short_name, brands.get(team_id))
        for registration_id, team_id, short_name in session.exec(
            select(Registration.id, Registration.team_id, Team.short_name)
            .join(Team, col(Team.id) == col(Registration.team_id))
            .where(Registration.tournament_id == tournament.id)
        ).all()
    }
    stats = []
    for stat in LEADER_STATS:
        ranking = []
        for position, (candidate, average) in enumerate(
            leaders(
                candidates,
                stat,
                percent,
                limit=len(candidates) if limit is None else limit,
            ),
            start=1,
        ):
            assert isinstance(candidate.player, int)
            player = data.players[candidate.player]
            short_name, brand = sides.get(player.registration_id, (None, None))
            ranking.append(
                LeaderPublic(
                    position=position,
                    person_id=player.person_id,
                    name=f"{player.first_name} {player.last_name}",
                    team_name=player.team_name,
                    games=player.games,
                    total=candidate.totals[stat],
                    average=average,
                    registration_id=player.registration_id,
                    team_short_name=short_name,
                    team_brand=brand,
                )
            )
        stats.append(StatLeadersPublic(stat=stat, leaders=ranking))
    return TournamentLeadersPublic(
        tournament_id=tournament.id, min_games_percent=percent, stats=stats
    )


def player_game_ids(
    session: Session, tournament: Tournament, person_id: uuid.UUID
) -> list[uuid.UUID]:
    """Los partidos terminados del torneo en los que la persona tiene planilla, del
    primero al último (fase, fecha y hora). De ahí sale la placa de su línea (E11.6)."""
    rows = session.exec(
        select(BoxScoreLine.game_id)
        .join(Game, col(Game.id) == col(BoxScoreLine.game_id))
        .join(Round, col(Round.id) == col(Game.round_id))
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .join(RosterEntry, col(RosterEntry.id) == col(BoxScoreLine.roster_entry_id))
        .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
        .where(
            Stage.tournament_id == tournament.id,
            OrgPerson.person_id == person_id,
            col(Game.status).in_(COUNTED_STATUS),
        )
        .order_by(
            col(Stage.order),
            col(Round.number),
            col(Game.scheduled_at).asc().nulls_last(),
            col(Game.game_number),
        )
    ).all()
    return list(dict.fromkeys(rows))
