"""MVP del público (E12.6): la votación de la página pública del partido.

Reglas que sostiene este módulo (las de la votación están en `app/domain/public_mvp.py`):
- Hay votación solo en partidos finalizados o cerrados **con planilla** (posterior o
  jugada a jugada), que no sean un W.O., de una organización que publica estadísticas
  por jugador (la planilla es pública). Leer la de un partido sin votación da null;
  votarlo, 404 (como un recurso que no existe). Sin estadísticas por jugador, 404.
- Se abre al leer (sin cron): la primera vez que se pide la votación con el partido en
  condiciones y con al menos una línea en la planilla. Cierra en `closes_at`; cerrada no
  se vota y recién ahí se ven los votos y el ganador.
- Un voto por celular: el celular manda un identificador al azar que guarda (la marca en
  el dispositivo); el servidor guarda su huella (HMAC del identificador y el
  user-agent) y rechaza un segundo voto con la misma. Además, un límite tolerante de
  votos por IP y por partido. No se guarda nada personal de quien vota.
- El ganador se calcula al leer, con los votos y la planilla de ese momento (`winners`):
  es la fuente del logro "MVP del público" (`app/services/achievements.py`).
- Un menor se puede votar y aparece con nombre e inicial; no tiene logro público ni
  placa individual.
"""

import hashlib
import hmac
import uuid
from collections import defaultdict
from collections.abc import Collection
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.core.config import settings
from app.domain import public_mvp as rules
from app.domain.box_score import COUNTED, StatLine
from app.domain.efficiency import efficiency
from app.domain.results import Outcome
from app.errors import (
    ConflictError,
    NotFoundError,
    TooManyRequestsError,
    UnprocessableError,
)
from app.models import (
    BoxScoreLine,
    BoxScoreLinePublic,
    DetailLevel,
    Game,
    GameStatus,
    Organization,
    OrgPerson,
    Person,
    PublicMvpPlayer,
    PublicMvpPoll,
    PublicMvpPollPublic,
    PublicMvpVote,
    PublicMvpVoteCreate,
    RosterEntry,
    Tournament,
    get_datetime_utc,
)
from app.services import box_scores, people

NO_POLL = "Este partido no tiene votación del MVP del público"
FINISHED = (GameStatus.FINAL, GameStatus.CLOSED)
DETAILED = (DetailLevel.BOX_SCORE, DetailLevel.PLAY_BY_PLAY)


def has_poll(game: Game, player_stats: bool) -> bool:
    """Si el partido puede tener votación (sin mirar todavía la planilla)."""
    return (
        player_stats
        and game.status in FINISHED
        and game.detail_level in DETAILED
        and game.outcome != Outcome.FORFEIT
    )


def _hash(*parts: object) -> str:
    message = "\x1f".join(str(part) for part in parts).encode()
    return hmac.new(settings.SECRET_KEY.encode(), message, hashlib.sha256).hexdigest()


def device_hash(poll: PublicMvpPoll, device_id: uuid.UUID, user_agent: str) -> str:
    return _hash("device", poll.id, device_id, user_agent)


def ip_hash(poll: PublicMvpPoll, ip: str) -> str:
    return _hash("ip", poll.id, ip)


def _open_poll(session: Session, game: Game) -> PublicMvpPoll | None:
    """La votación del partido; la abre si todavía no existe y corresponde."""
    poll = session.exec(
        select(PublicMvpPoll).where(PublicMvpPoll.game_id == game.id)
    ).first()
    if poll:
        return poll
    now = get_datetime_utc()
    if not rules.can_open(game.scheduled_at or game.updated_at, now):
        return None
    lines = session.exec(
        select(func.count())
        .select_from(BoxScoreLine)
        .where(BoxScoreLine.game_id == game.id)
    ).one()
    if not lines:
        return None
    # Dos lecturas a la vez: la segunda no hace nada (una votación por partido).
    session.exec(
        insert(PublicMvpPoll)
        .values(
            id=uuid.uuid4(),
            organization_id=game.organization_id,
            game_id=game.id,
            opened_at=now,
            closes_at=rules.closes_at(now),
        )
        .on_conflict_do_nothing(index_elements=["game_id"])
    )
    session.commit()
    return session.exec(
        select(PublicMvpPoll).where(PublicMvpPoll.game_id == game.id)
    ).first()


def _is_closed(poll: PublicMvpPoll) -> bool:
    return get_datetime_utc() >= poll.closes_at


def _votes(
    session: Session, poll_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, dict[uuid.UUID, int]]:
    """Los votos de cada votación, por persona."""
    found: dict[uuid.UUID, dict[uuid.UUID, int]] = defaultdict(dict)
    if not poll_ids:
        return found
    for poll_id, person_id, count in session.exec(
        select(PublicMvpVote.poll_id, PublicMvpVote.person_id, func.count())
        .where(col(PublicMvpVote.poll_id).in_(set(poll_ids)))
        .group_by(col(PublicMvpVote.poll_id), col(PublicMvpVote.person_id))
    ).all():
        found[poll_id][person_id] = count
    return found


def _player(
    person_id: uuid.UUID, first: str, last: str, line: StatLine
) -> rules.Player:
    return rules.Player(
        player=person_id,
        sort_name=f"{last} {first}",
        efficiency=efficiency(line),
        points=line.points,
    )


def winners(
    session: Session, game_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, tuple[uuid.UUID, int]]:
    """El MVP del público (persona y votos) de cada partido con la votación cerrada y
    algún voto, entre `game_ids`. Los partidos que ya no tienen votación (corregidos a
    solo resultado o a W.O.) no tienen ganador."""
    if not game_ids:
        return {}
    polls = {
        poll.id: poll.game_id
        for poll in session.exec(
            select(PublicMvpPoll)
            .join(Game, col(Game.id) == col(PublicMvpPoll.game_id))
            .where(
                col(PublicMvpPoll.game_id).in_(set(game_ids)),
                col(PublicMvpPoll.closes_at) <= get_datetime_utc(),
                col(Game.status).in_(FINISHED),
                col(Game.detail_level).in_(DETAILED),
                (col(Game.outcome).is_(None)) | (col(Game.outcome) != Outcome.FORFEIT),
            )
        )
    }
    votes = _votes(session, polls)
    voted_games = {polls[poll_id] for poll_id in votes}
    players: dict[uuid.UUID, list[rules.Player]] = defaultdict(list)
    if voted_games:
        for line, person_id, first, last in session.exec(
            select(
                BoxScoreLine, OrgPerson.person_id, Person.first_name, Person.last_name
            )
            .join(RosterEntry, col(RosterEntry.id) == col(BoxScoreLine.roster_entry_id))
            .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
            .join(Person, col(Person.id) == col(OrgPerson.person_id))
            .where(col(BoxScoreLine.game_id).in_(voted_games))
        ).all():
            stat_line = StatLine(**{name: getattr(line, name) for name in COUNTED})
            players[line.game_id].append(_player(person_id, first, last, stat_line))
    result = {}
    for poll_id, game_id in polls.items():
        won = rules.winner(players.get(game_id, []), votes.get(poll_id, {}))
        if won and isinstance(won[0].player, uuid.UUID):
            result[game_id] = (won[0].player, won[1])
    return result


def _box_players(
    session: Session, organization: Organization, tournament: Tournament, game: Game
) -> list[tuple[BoxScoreLinePublic, PublicMvpPlayer]]:
    """Los que jugaron (la planilla), de mayor a menor valoración."""
    box = box_scores.read_box_score(session, organization, tournament, game)
    sided = [
        (side, team, line)
        for side, team in (("home", box.home), ("away", box.away))
        if team
        for line in team.lines
    ]
    persons = {
        person.id: person
        for person in session.exec(
            select(Person).where(
                col(Person.id).in_({line.person_id for *_, line in sided})
            )
        )
    }
    by_person = {}
    for side, team, line in sided:
        person = persons[line.person_id]
        minor = people.is_minor(person)
        by_person[line.person_id] = (
            line,
            PublicMvpPlayer(
                person_id=line.person_id,
                first_name=line.first_name,
                last_name=f"{line.last_name[:1]}." if minor else line.last_name,
                is_minor=minor,
                profile_hidden=person.profile_hidden,
                jersey_number=line.jersey_number,
                side="home" if side == "home" else "away",
                team_name=team.team_name,
                points=line.points,
                rebounds=line.rebounds,
                assists=line.assists,
                efficiency=line.efficiency,
            ),
        )
    order = rules.ranked(
        [
            rules.Player(
                player=person_id,
                sort_name=f"{line.last_name} {line.first_name}",
                efficiency=line.efficiency,
                points=line.points,
            )
            for person_id, (line, _) in by_person.items()
        ]
    )
    return [by_person[p.player] for p in order if isinstance(p.player, uuid.UUID)]


def _public(
    session: Session,
    organization: Organization,
    tournament: Tournament,
    game: Game,
    poll: PublicMvpPoll,
    device: str | None,
) -> PublicMvpPollPublic:
    players = _box_players(session, organization, tournament, game)
    closed = _is_closed(poll)
    voted = (
        session.exec(
            select(PublicMvpVote.person_id).where(
                PublicMvpVote.poll_id == poll.id, PublicMvpVote.device_hash == device
            )
        ).first()
        if device
        else None
    )
    result = PublicMvpPollPublic(
        game_id=game.id,
        status="closed" if closed else "open",
        closes_at=poll.closes_at,
        candidates=[p for _, p in players[: rules.CANDIDATES]],
        others=[p for _, p in players[rules.CANDIDATES :]],
        voted_person_id=voted,
    )
    if closed:
        votes = _votes(session, [poll.id]).get(poll.id, {})
        for _, player in players:
            player.votes = votes.get(player.person_id, 0)
        result.total_votes = sum(p.votes or 0 for _, p in players)
        won = winners(session, [game.id]).get(game.id)
        result.winner = next(
            (p for _, p in players if won and p.person_id == won[0]), None
        )
    return result


def _poll_for(session: Session, game: Game, player_stats: bool) -> PublicMvpPoll:
    poll = _open_poll(session, game) if has_poll(game, player_stats) else None
    if not poll:
        raise NotFoundError(NO_POLL)
    return poll


def read_poll(
    session: Session,
    organization: Organization,
    player_stats: bool,
    tournament: Tournament,
    game: Game,
    device_id: uuid.UUID | None,
    user_agent: str,
) -> PublicMvpPollPublic | None:
    """La votación del partido, o None si el partido no la tiene (solo resultado, W.O.,
    sin terminar, viejo): la página del partido la pide siempre y un 404 ensuciaba la
    consola. Sin estadísticas por jugador, 404 (la planilla no es pública)."""
    if not player_stats:
        raise NotFoundError(NO_POLL)
    poll = _open_poll(session, game) if has_poll(game, player_stats) else None
    if not poll:
        return None
    device = device_hash(poll, device_id, user_agent) if device_id else None
    return _public(session, organization, tournament, game, poll, device)


def vote(
    session: Session,
    organization: Organization,
    player_stats: bool,
    tournament: Tournament,
    game: Game,
    data: PublicMvpVoteCreate,
    user_agent: str,
    ip: str,
) -> PublicMvpPollPublic:
    poll = _poll_for(session, game, player_stats)
    if _is_closed(poll):
        raise ConflictError("La votación del MVP del público ya cerró")
    played = session.exec(
        select(BoxScoreLine.id)
        .join(RosterEntry, col(RosterEntry.id) == col(BoxScoreLine.roster_entry_id))
        .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
        .where(BoxScoreLine.game_id == game.id, OrgPerson.person_id == data.person_id)
    ).first()
    if not played:
        raise UnprocessableError("Ese jugador no está en la planilla del partido")
    device = device_hash(poll, data.device_id, user_agent)
    if session.exec(
        select(PublicMvpVote.id).where(
            PublicMvpVote.poll_id == poll.id, PublicMvpVote.device_hash == device
        )
    ).first():
        raise ConflictError("Ya votaste desde este celular")
    connection = ip_hash(poll, ip)
    from_ip = session.exec(
        select(func.count())
        .select_from(PublicMvpVote)
        .where(PublicMvpVote.poll_id == poll.id, PublicMvpVote.ip_hash == connection)
    ).one()
    if from_ip >= rules.MAX_VOTES_PER_IP:
        raise TooManyRequestsError(
            "Desde esta conexión ya se votó muchas veces en este partido"
        )
    session.add(
        PublicMvpVote(
            organization_id=game.organization_id,
            poll_id=poll.id,
            person_id=data.person_id,
            device_hash=device,
            ip_hash=connection,
        )
    )
    try:
        session.commit()
    except IntegrityError:
        # Dos votos a la vez desde el mismo celular: entra uno solo.
        session.rollback()
        raise ConflictError("Ya votaste desde este celular")
    return _public(session, organization, tournament, game, poll, device)


def move_closing(session: Session, game_id: uuid.UUID, closes_at: datetime) -> None:
    """Solo para las pruebas (ruta privada de desarrollo): mueve el cierre."""
    poll = session.exec(
        select(PublicMvpPoll).where(PublicMvpPoll.game_id == game_id)
    ).first()
    if not poll:
        raise NotFoundError(NO_POLL)
    poll.closes_at = closes_at
    session.add(poll)
    session.commit()
