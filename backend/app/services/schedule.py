"""Programación de partidos (E3.9): día y hora, sede, árbitros y planillero.

Reglas que sostiene:
- Programa el administrador. Todo se busca dentro de la organización del contexto: un
  partido de otra organización o de otro torneo no existe (404); una sede, un planillero
  o un árbitro que no son de la organización no se pueden asignar (422).
- La sede es una de la organización; el planillero, un usuario con membresía
  `scorekeeper`; los árbitros, personas con rol árbitro (hasta `MAX_REFEREES`, sin
  repetir). Todo es opcional y se borra con null.
- Un partido que ya terminó (finalizado o cerrado) no se reprograma.
- Programar una fecha: todos sus partidos el mismo día, en el orden en que se muestran,
  con horarios escalonados (y la misma sede, si se elige).
- Los avisos no bloquean: se calculan al leer contra todos los partidos con día y hora
  de la organización, de todos sus torneos (`app/domain/scheduling.py`).
- Una sede, un planillero o un árbitro con partidos que todavía no terminaron no se
  borra ni pierde su rol (409, con cuántos): primero se reasignan esos partidos.
"""

import uuid
from collections import defaultdict
from collections.abc import Hashable, Iterable, Sequence
from datetime import UTC, date, datetime, timedelta

from sqlmodel import Session, col, func, or_, select
from sqlmodel.sql.expression import SelectOfScalar

from app.domain.ruleset import effective_ruleset
from app.domain.scheduling import (
    ARGENTINA,
    Conflict,
    ConflictKind,
    ScheduledGame,
    day_start,
    estimated_duration,
    find_conflicts,
    local_day,
    staggered_times,
)
from app.errors import ConflictError, NotFoundError, UnprocessableError
from app.models import (
    FixturePublic,
    Game,
    GamePublic,
    GameReferee,
    GameRefereePublic,
    GameRole,
    GameScheduleUpdate,
    GameStatus,
    GameWarning,
    Group,
    GroupFormat,
    GroupSlot,
    Matchup,
    Membership,
    Organization,
    OrgPerson,
    OrgPersonRole,
    OrgRole,
    Person,
    PersonRole,
    Registration,
    Round,
    RoundScheduleCreate,
    Stage,
    Team,
    Tournament,
    TournamentGamePublic,
    User,
    Venue,
    get_datetime_utc,
)
from app.services import fixtures, knockout_fixture
from app.services.stages import TournamentFormat, get_group, load_format
from app.services.tournaments import get_tournament

GAME_NOT_FOUND = "Ese partido no está en el torneo"
ROUND_NOT_FOUND = "Esa fecha no está en el cuadro"
# Los partidos que todavía no terminaron: los que se pueden reprogramar.
UNFINISHED = (GameStatus.SCHEDULED, GameStatus.LIVE)


def games_label(count: int) -> str:
    return "1 partido" if count == 1 else f"{count} partidos"


def _full_name(person: Person) -> str:
    return f"{person.first_name} {person.last_name}"


def _user_name(user: User) -> str:
    return user.full_name or user.email


# --- Lectura ----------------------------------------------------------------------------


def fixture_for(session: Session, fmt: TournamentFormat, group: Group) -> FixturePublic:
    """El fixture de un cuadro tal como se muestra (sin nombres ni avisos)."""
    labels = fmt.slot_labels(group)
    registrations = fmt.slot_registrations(group)
    if group.format == GroupFormat.KNOCKOUT:
        return knockout_fixture.fixture_public(
            session,
            group,
            labels,
            registrations,
            seeds=fmt.slot_seeds(group),
            team_names={reg: team.name for reg, team in fmt.teams.items()},
        )
    return fixtures.fixture_public(session, group, labels, registrations)


def group_fixture(
    session: Session, organization: Organization, tournament: Tournament, group: Group
) -> FixturePublic:
    """El fixture de un cuadro con la programación de cada partido y sus avisos."""
    fixture = fixture_for(session, load_format(session, tournament), group)
    annotate(
        session,
        organization,
        [game for round_ in fixture.rounds for game in round_.games],
    )
    return fixture


def _sorted_by_date(games: list[TournamentGamePublic]) -> list[TournamentGamePublic]:
    """Por día y hora; los que no tienen, al final. Con la misma hora, en el orden del
    torneo (fase, cuadro, fecha y como se muestran)."""
    never = datetime.max.replace(tzinfo=UTC)
    return sorted(
        games,
        key=lambda game: (
            game.scheduled_at is None,
            game.scheduled_at or never,
        ),
    )


def _tournament_games(
    session: Session,
    tournament: Tournament,
    fmt: TournamentFormat,
    groups: Iterable[Group],
    keep: set[uuid.UUID] | None = None,
) -> list[TournamentGamePublic]:
    """Los partidos de esos cuadros del torneo, con dónde está cada uno."""
    games: list[TournamentGamePublic] = []
    for group in groups:
        stage = fmt.stage_by_id[group.stage_id]
        for round_ in fixture_for(session, fmt, group).rounds:
            for game in round_.games:
                if keep is not None and game.id not in keep:
                    continue
                games.append(
                    TournamentGamePublic(
                        **game.model_dump(),
                        tournament_id=tournament.id,
                        tournament_name=tournament.name,
                        stage_id=stage.id,
                        stage_name=stage.name,
                        group_name=group.name,
                        round_name=round_.name,
                    )
                )
    return games


def tournament_games(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    group_id: uuid.UUID | None = None,
) -> list[TournamentGamePublic]:
    """Los partidos del torneo por fecha calendario (los que no tienen día, al final).

    Con un rango de días (en la hora de Argentina, ambos incluidos), solo los partidos
    con día dentro del rango. Con `group_id`, solo los de ese cuadro.
    """
    tournament = get_tournament(session, organization, tournament_id)
    if group_id is not None:
        get_group(session, organization, tournament.id, group_id)
    fmt = load_format(session, tournament)
    groups = [g for g in fmt.groups if group_id is None or g.id == group_id]
    games = _tournament_games(session, tournament, fmt, groups)
    if date_from is not None or date_to is not None:
        games = [
            game
            for game in games
            if game.scheduled_at is not None
            and (date_from is None or local_day(game.scheduled_at) >= date_from)
            and (date_to is None or local_day(game.scheduled_at) <= date_to)
        ]
    games = _sorted_by_date(games)
    annotate(session, organization, games)
    return games


def tournament_byes(
    session: Session, organization: Organization, tournament_id: uuid.UUID
) -> list[tuple[uuid.UUID, str, str]]:
    """Las fechas libres de los cuadros todos contra todos del torneo (E11.9), en el orden
    del torneo: (cuadro, nombre de la fecha, equipo o cupo que no juega)."""
    tournament = get_tournament(session, organization, tournament_id)
    fmt = load_format(session, tournament)
    return [
        (group.id, round_.name, bye.label)
        for group in fmt.groups
        if group.format == GroupFormat.ROUND_ROBIN
        for round_ in fixture_for(session, fmt, group).rounds
        for bye in round_.byes
    ]


def games_by_ids(
    session: Session, organization: Organization, game_ids: Iterable[uuid.UUID]
) -> list[TournamentGamePublic]:
    """Esos partidos de la organización, con dónde está cada uno (torneo, fase, cuadro y
    fecha), por día y hora y sin los nombres ni los avisos (`annotate`)."""
    rows = session.exec(
        select(Game.id, Game.group_id, Stage.tournament_id)
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .where(
            Game.organization_id == organization.id, col(Game.id).in_(list(game_ids))
        )
    ).all()
    keep = {game_id for game_id, _, _ in rows}
    groups_by_tournament: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for _, group_id, tournament_id in rows:
        groups_by_tournament[tournament_id].add(group_id)

    games: list[TournamentGamePublic] = []
    for tournament_id, group_ids in groups_by_tournament.items():
        tournament = session.get(Tournament, tournament_id)
        assert tournament  # El partido es de un cuadro de este torneo.
        fmt = load_format(session, tournament)
        groups = [g for g in fmt.groups if g.id in group_ids]
        games.extend(_tournament_games(session, tournament, fmt, groups, keep))
    return _sorted_by_date(games)


def my_games(
    session: Session, organization: Organization, user: User
) -> list[TournamentGamePublic]:
    """Los partidos de la organización en los que el usuario es planillero o árbitro
    (por la persona que reclamó), por día y hora."""
    person = session.exec(select(Person).where(Person.user_id == user.id)).first()
    refereed: set[uuid.UUID] = set()
    if person:
        refereed = set(
            session.exec(
                select(GameReferee.game_id)
                .join(OrgPerson, col(OrgPerson.id) == col(GameReferee.org_person_id))
                .where(
                    OrgPerson.organization_id == organization.id,
                    OrgPerson.person_id == person.id,
                )
            ).all()
        )
    game_ids = session.exec(
        select(Game.id).where(
            Game.organization_id == organization.id,
            or_(
                Game.scorekeeper_user_id == user.id,
                col(Game.id).in_(refereed),
            ),
        )
    ).all()
    games = games_by_ids(session, organization, game_ids)
    for game in games:
        if game.scorekeeper_user_id == user.id:
            game.my_roles.append(GameRole.SCOREKEEPER)
        if game.id in refereed:
            game.my_roles.append(GameRole.REFEREE)
    annotate(session, organization, games)
    return games


# --- Nombres y avisos ---------------------------------------------------------------------


def annotate(
    session: Session, organization: Organization, games: Sequence[GamePublic]
) -> None:
    """Completa cada partido con los nombres de su sede, planillero y árbitros, y con
    los avisos de superposición."""
    venue_ids = {g.venue_id for g in games if g.venue_id}
    user_ids = {g.scorekeeper_user_id for g in games if g.scorekeeper_user_id}
    person_ids = {person_id for g in games for person_id in g.referee_ids}
    venues = (
        dict(
            session.exec(
                select(Venue.id, Venue.name).where(col(Venue.id).in_(venue_ids))
            ).all()
        )
        if venue_ids
        else {}
    )
    users = (
        {
            user.id: _user_name(user)
            for user in session.exec(
                select(User).where(col(User.id).in_(user_ids))
            ).all()
        }
        if user_ids
        else {}
    )
    people = (
        {
            person.id: _full_name(person)
            for person in session.exec(
                select(Person).where(col(Person.id).in_(person_ids))
            ).all()
        }
        if person_ids
        else {}
    )
    warnings = _warnings(
        session, organization, [g.id for g in games if g.scheduled_at is not None]
    )
    for game in games:
        game.venue_name = venues.get(game.venue_id) if game.venue_id else None
        game.scorekeeper_name = (
            users.get(game.scorekeeper_user_id) if game.scorekeeper_user_id else None
        )
        game.referees = [
            GameRefereePublic(person_id=person_id, name=people[person_id])
            for person_id in game.referee_ids
        ]
        game.warnings = warnings.get(game.id, [])


def _warnings(
    session: Session, organization: Organization, game_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[GameWarning]]:
    """Los avisos de esos partidos contra todos los de la organización con día y hora
    cercanos (del día anterior al siguiente: alcanza para superposiciones y mismo día)."""
    if not game_ids:
        return {}
    days = [
        local_day(start)
        for start in session.exec(
            select(Game.scheduled_at).where(col(Game.id).in_(game_ids))
        ).all()
        if start is not None
    ]
    since = day_start(min(days)) - timedelta(days=1)
    until = day_start(max(days)) + timedelta(days=2)
    rows = session.exec(
        select(Game, Round.name, Group.name, Stage.tournament_id)
        .join(Round, col(Round.id) == col(Game.round_id))
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .where(
            Game.organization_id == organization.id,
            col(Game.scheduled_at) >= since,
            col(Game.scheduled_at) < until,
        )
    ).all()
    if len(rows) < 2:
        return {}

    ids = [game.id for game, *_ in rows]
    tournaments = {
        tournament.id: tournament
        for tournament in session.exec(
            select(Tournament).where(col(Tournament.id).in_({row[3] for row in rows}))
        ).all()
    }
    # En eliminación, los cupos salen del cruce.
    matchup_ids = {game.matchup_id for game, *_ in rows if game.matchup_id}
    matchup_slots = (
        {
            matchup_id: (home, away)
            for matchup_id, home, away in session.exec(
                select(Matchup.id, Matchup.home_slot_id, Matchup.away_slot_id).where(
                    col(Matchup.id).in_(matchup_ids)
                )
            ).all()
        }
        if matchup_ids
        else {}
    )
    slots_by_game: dict[uuid.UUID, set[uuid.UUID]] = {}
    for game, *_ in rows:
        home, away = (
            matchup_slots.get(game.matchup_id, (None, None))
            if game.matchup_id
            else (None, None)
        )
        slots_by_game[game.id] = {
            slot_id
            for slot_id in (game.home_slot_id or home, game.away_slot_id or away)
            if slot_id
        }
    all_slots = set().union(*slots_by_game.values())
    team_by_slot: dict[uuid.UUID, uuid.UUID] = (
        dict(
            session.exec(
                select(GroupSlot.id, Registration.team_id)
                .join(
                    Registration,
                    col(Registration.id) == col(GroupSlot.registration_id),
                )
                .where(col(GroupSlot.id).in_(all_slots))
            ).all()
        )
        if all_slots
        else {}
    )
    referees: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for game_id, person_id in session.exec(
        select(GameReferee.game_id, OrgPerson.person_id)
        .join(OrgPerson, col(OrgPerson.id) == col(GameReferee.org_person_id))
        .where(col(GameReferee.game_id).in_(ids))
    ).all():
        referees[game_id].add(person_id)

    durations: dict[uuid.UUID, timedelta] = {}
    scheduled: list[ScheduledGame] = []
    info: dict[uuid.UUID, tuple[Game, str, Tournament]] = {}
    for game, round_name, group_name, tournament_id in rows:
        assert game.scheduled_at is not None  # Filtrado por la consulta.
        tournament = tournaments[tournament_id]
        if tournament.id not in durations:
            rules = effective_ruleset(tournament.ruleset)
            durations[tournament.id] = estimated_duration(
                rules.period_count,
                rules.period_minutes,
                rules.schedule_margin_minutes,
            )
        info[game.id] = (game, f"{round_name} de {group_name}", tournament)
        scheduled.append(
            ScheduledGame(
                id=game.id,
                start=game.scheduled_at,
                duration=durations[tournament.id],
                venue_id=game.venue_id,
                team_ids=frozenset(
                    team_by_slot[slot]
                    for slot in slots_by_game[game.id]
                    if slot in team_by_slot
                ),
                referee_ids=frozenset(referees[game.id]),
                scorekeeper_id=game.scorekeeper_user_id,
            )
        )

    wanted = set(game_ids)
    conflicts = [c for c in find_conflicts(scheduled) if c.game_id in wanted]
    if not conflicts:
        return {}
    names = _subject_names(session, conflicts)

    result: dict[uuid.UUID, list[GameWarning]] = defaultdict(list)
    for conflict in conflicts:
        assert isinstance(conflict.game_id, uuid.UUID)
        assert isinstance(conflict.other_id, uuid.UUID)
        _, _, tournament = info[conflict.game_id]
        other, where, other_tournament = info[conflict.other_id]
        assert other.scheduled_at is not None
        if other_tournament.id != tournament.id:
            where += f" ({other_tournament.name})"
        when = other.scheduled_at.astimezone(ARGENTINA).strftime("%H:%M")
        subject = names[conflict.kind].get(conflict.subject_id, "")
        result[conflict.game_id].append(
            GameWarning(
                kind=conflict.kind,
                other_game_id=conflict.other_id,
                message=_WARNING_TEXT[conflict.kind].format(
                    subject=subject, other=f"{where}, a las {when}"
                ),
            )
        )
    return result


_WARNING_TEXT = {
    ConflictKind.VENUE_OVERLAP: "{subject} tiene otro partido a la misma hora: {other}",
    ConflictKind.TEAM_SAME_DAY: "{subject} juega otro partido el mismo día: {other}",
    ConflictKind.REFEREE_OVERLAP: "{subject} arbitra otro partido a la misma hora: "
    "{other}",
    ConflictKind.SCOREKEEPER_OVERLAP: "{subject} es planillero de otro partido a la "
    "misma hora: {other}",
}


def _subject_names(
    session: Session, conflicts: list[Conflict]
) -> dict[ConflictKind, dict[Hashable, str]]:
    """Cómo se llama lo que comparten: la sede, el equipo, el árbitro o el planillero."""
    ids: dict[ConflictKind, set[Hashable]] = defaultdict(set)
    for conflict in conflicts:
        ids[conflict.kind].add(conflict.subject_id)
    names: dict[ConflictKind, dict[Hashable, str]] = defaultdict(dict)
    if ids[ConflictKind.VENUE_OVERLAP]:
        for venue in session.exec(
            select(Venue).where(col(Venue.id).in_(ids[ConflictKind.VENUE_OVERLAP]))
        ).all():
            names[ConflictKind.VENUE_OVERLAP][venue.id] = venue.name
    if ids[ConflictKind.TEAM_SAME_DAY]:
        for team in session.exec(
            select(Team).where(col(Team.id).in_(ids[ConflictKind.TEAM_SAME_DAY]))
        ).all():
            names[ConflictKind.TEAM_SAME_DAY][team.id] = team.name
    if ids[ConflictKind.REFEREE_OVERLAP]:
        for person in session.exec(
            select(Person).where(col(Person.id).in_(ids[ConflictKind.REFEREE_OVERLAP]))
        ).all():
            names[ConflictKind.REFEREE_OVERLAP][person.id] = _full_name(person)
    if ids[ConflictKind.SCOREKEEPER_OVERLAP]:
        for user in session.exec(
            select(User).where(col(User.id).in_(ids[ConflictKind.SCOREKEEPER_OVERLAP]))
        ).all():
            names[ConflictKind.SCOREKEEPER_OVERLAP][user.id] = _user_name(user)
    return names


# --- Programar --------------------------------------------------------------------------


def get_game(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
) -> tuple[Tournament, Game]:
    tournament = get_tournament(session, organization, tournament_id)
    game = session.exec(
        select(Game)
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .where(
            Game.id == game_id,
            Game.organization_id == organization.id,
            Stage.tournament_id == tournament.id,
        )
    ).first()
    if not game:
        raise NotFoundError(GAME_NOT_FOUND)
    return tournament, game


def game_public(
    session: Session, organization: Organization, tournament: Tournament, game: Game
) -> GamePublic:
    """Un partido como se muestra en su cuadro, con su programación y sus avisos."""
    group = session.get(Group, game.group_id)
    assert group  # Clave obligatoria.
    fixture = group_fixture(session, organization, tournament, group)
    return next(
        public
        for round_ in fixture.rounds
        for public in round_.games
        if public.id == game.id
    )


def ensure_teams_known(
    session: Session, organization: Organization, tournament: Tournament, game: Game
) -> None:
    """E4.5: un partido se juega cuando se saben sus dos equipos (cupos de posición
    resueltos, cruces anteriores definidos). 409 si no."""
    public = game_public(session, organization, tournament, game)
    if public.home.registration_id is None or public.away.registration_id is None:
        raise ConflictError(
            "Todavía no se sabe quién juega este partido: "
            f"{public.home.label} vs. {public.away.label}"
        )


def _check_venue(
    session: Session, organization: Organization, venue_id: uuid.UUID
) -> None:
    venue = session.get(Venue, venue_id)
    if not venue or venue.organization_id != organization.id:
        raise UnprocessableError("Esa sede no está en la organización")


def _check_scorekeeper(
    session: Session, organization: Organization, user_id: uuid.UUID
) -> None:
    membership = session.exec(
        select(Membership.id).where(
            Membership.organization_id == organization.id,
            Membership.user_id == user_id,
            Membership.role == OrgRole.SCOREKEEPER,
        )
    ).first()
    if not membership:
        raise UnprocessableError(
            "El planillero tiene que ser un usuario con el rol planillero en la "
            "organización"
        )


def _referees(
    session: Session, organization: Organization, person_ids: list[uuid.UUID]
) -> list[OrgPerson]:
    """Las personas de la organización con rol árbitro, en el orden pedido."""
    if not person_ids:
        return []
    found = {
        org_person.person_id: org_person
        for org_person in session.exec(
            select(OrgPerson)
            .join(OrgPersonRole, col(OrgPersonRole.org_person_id) == col(OrgPerson.id))
            .where(
                OrgPerson.organization_id == organization.id,
                col(OrgPerson.person_id).in_(person_ids),
                OrgPersonRole.role == PersonRole.REFEREE,
            )
        ).all()
    }
    if len(found) != len(person_ids):
        raise UnprocessableError(
            "Los árbitros tienen que ser personas con el rol árbitro en la organización"
        )
    return [found[person_id] for person_id in person_ids]


def _ensure_unfinished(game: Game) -> None:
    if game.status not in UNFINISHED:
        raise ConflictError("Ese partido ya terminó: no se puede reprogramar")


def update_schedule(
    session: Session, organization: Organization, game: Game, data: GameScheduleUpdate
) -> None:
    """Programa el partido: solo cambia lo que se manda, y null lo borra."""
    _ensure_unfinished(game)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("venue_id") is not None:
        _check_venue(session, organization, changes["venue_id"])
    if changes.get("scorekeeper_user_id") is not None:
        _check_scorekeeper(session, organization, changes["scorekeeper_user_id"])
    if "referee_ids" in changes:
        referees = _referees(session, organization, changes.pop("referee_ids") or [])
        for old in session.exec(
            select(GameReferee).where(GameReferee.game_id == game.id)
        ).all():
            session.delete(old)
        session.flush()
        # El orden de carga es el orden en que se muestran.
        now = get_datetime_utc()
        for index, org_person in enumerate(referees):
            session.add(
                GameReferee(
                    game_id=game.id,
                    org_person_id=org_person.id,
                    created_at=now + timedelta(microseconds=index),
                )
            )
    game.sqlmodel_update(changes)
    game.updated_at = get_datetime_utc()
    session.add(game)
    session.commit()


def schedule_round(
    session: Session,
    organization: Organization,
    tournament: Tournament,
    group: Group,
    round_id: uuid.UUID,
    data: RoundScheduleCreate,
) -> None:
    """Programa todos los partidos de una fecha o ronda el mismo día, escalonados en el
    orden en que se muestran (y en la misma sede, si se eligió)."""
    round_ = session.get(Round, round_id)
    if not round_ or round_.group_id != group.id:
        raise NotFoundError(ROUND_NOT_FOUND)
    if data.venue_id is not None:
        _check_venue(session, organization, data.venue_id)
    fixture = fixture_for(session, load_format(session, tournament), group)
    shown = next(r for r in fixture.rounds if r.id == round_.id)
    games = {
        game.id: game
        for game in session.exec(select(Game).where(Game.round_id == round_.id)).all()
    }
    pending = [games[public.id] for public in shown.games]
    for game in pending:
        _ensure_unfinished(game)
    times = staggered_times(
        data.day, data.start_time, data.interval_minutes, len(pending)
    )
    now = get_datetime_utc()
    for game, start in zip(pending, times, strict=True):
        game.scheduled_at = start
        if data.venue_id is not None:
            game.venue_id = data.venue_id
        game.updated_at = now
        session.add(game)
    session.commit()


# --- Lo que no se borra con partidos asignados -----------------------------------------


def _unfinished_count(session: Session, query: SelectOfScalar[int]) -> int:
    count: int = session.exec(query.where(col(Game.status).in_(UNFINISHED))).one()
    return count


def ensure_venue_unused(session: Session, venue: Venue) -> None:
    """409 si la sede tiene partidos que todavía no terminaron."""
    count = _unfinished_count(
        session,
        select(func.count()).select_from(Game).where(Game.venue_id == venue.id),
    )
    if count:
        raise ConflictError(
            f"No se puede borrar {venue.name}: tiene {games_label(count)} sin terminar. "
            "Cambiales la sede primero"
        )


def ensure_not_scorekeeping(
    session: Session, organization: Organization, user: User
) -> None:
    """409 si el usuario es planillero de partidos de la organización que todavía no
    terminaron."""
    count = _unfinished_count(
        session,
        select(func.count())
        .select_from(Game)
        .where(
            Game.organization_id == organization.id,
            Game.scorekeeper_user_id == user.id,
        ),
    )
    if count:
        raise ConflictError(
            f"{_user_name(user)} es planillero de {games_label(count)} sin terminar. "
            "Asignales otro planillero antes de quitarle el rol"
        )


def refereed_games(
    session: Session, org_person: OrgPerson, *, only_unfinished: bool
) -> int:
    """En cuántos partidos (todos, o los que no terminaron) arbitra la persona."""
    query = (
        select(func.count())
        .select_from(GameReferee)
        .join(Game, col(Game.id) == col(GameReferee.game_id))
        .where(GameReferee.org_person_id == org_person.id)
    )
    if only_unfinished:
        return _unfinished_count(session, query)
    count: int = session.exec(query).one()
    return count


def move_referee_assignments(
    session: Session, source: OrgPerson, target: OrgPerson
) -> None:
    """Fusión de personas: los partidos que arbitra `source` pasan a `target` (si los
    dos arbitraban el mismo, queda uno). No hace commit."""
    taken = set(
        session.exec(
            select(GameReferee.game_id).where(GameReferee.org_person_id == target.id)
        ).all()
    )
    for referee in session.exec(
        select(GameReferee).where(GameReferee.org_person_id == source.id)
    ).all():
        if referee.game_id in taken:
            session.delete(referee)
        else:
            referee.org_person_id = target.id
            session.add(referee)
    session.flush()
