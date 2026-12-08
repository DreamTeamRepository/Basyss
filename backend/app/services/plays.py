"""Jugadas del partido (E7.1 y E7.2): cargarlas una sola vez, validar sus vínculos,
ordenarlas por período + reloj + clave fraccional y corregirlas con anulaciones y
reemplazos, sin editar ni borrar nunca una jugada."""

import uuid
from typing import Any

from sqlmodel import Session, col, delete, func, select

from app.domain.game_status import Actor, GameStatus
from app.domain.ordering import key_between, play_order
from app.domain.play_projection import Projection, TimedPlay, project
from app.domain.plays import (
    PlayError,
    PlayFacts,
    PlayKind,
    Side,
    check_link,
    check_play,
    points,
)
from app.errors import (
    ConflictError,
    DomainError,
    ForbiddenError,
    NotFoundError,
    UnprocessableError,
)
from app.models import (
    BoxScoreLine,
    DetailLevel,
    Game,
    GamePlayStatsPublic,
    LineupPlayStats,
    Organization,
    Play,
    PlayBatch,
    PlayBatchPublic,
    PlayBatchResult,
    PlayCreate,
    PlayerPlayStats,
    PlayPublic,
    PlaysPublic,
    RosterEntry,
    TeamPlayStats,
    Tournament,
    User,
)
from app.models.common import get_datetime_utc
from app.services import lease, lineups, live, player_stats, projections

# Lo propio de cada tipo, guardado en `details`.
_DETAILS = (
    "points",
    "made",
    "free_throw_number",
    "free_throw_of",
    "rebound",
    "foul",
    "foul_on",
    "player_in_id",
    "starters",
)


def _details(data: PlayCreate) -> dict[str, Any]:
    dumped = data.model_dump(mode="json", include=set(_DETAILS))
    return {k: v for k, v in dumped.items() if v not in (None, [])}


def _facts_from_create(data: PlayCreate) -> PlayFacts:
    return PlayFacts(
        id=data.id,
        kind=data.kind,
        side=data.side,
        player=data.roster_entry_id,
        points=data.points,
        made=data.made,
        rebound=data.rebound,
        foul=data.foul,
        foul_on=data.foul_on,
        player_in=data.player_in_id,
        starters=tuple(data.starters),
        free_throw=(
            (data.free_throw_number, data.free_throw_of)
            if data.free_throw_number is not None and data.free_throw_of is not None
            else None
        ),
    )


def to_public(play: Play) -> PlayPublic:
    return PlayPublic.model_validate(
        {
            **play.details,
            "id": play.id,
            "kind": play.kind,
            "side": play.side,
            "roster_entry_id": play.roster_entry_id,
            "period": play.period,
            "clock_ms": play.clock_ms,
            "linked_play_id": play.linked_play_id,
            "corrects_play_id": play.corrects_play_id,
            "order_key": play.order_key,
            "conflict": play.conflict,
            "device_id": play.device_id,
            "lease_epoch": play.lease_epoch,
            "stale_lease": play.stale_lease,
            "tags": play.tags,
            "x": play.x,
            "y": play.y,
            "seq": play.seq,
            "created_at": play.created_at,
        }
    )


def _facts(play: Play) -> PlayFacts:
    return _facts_from_create(to_public(play))


# Lo que pone el servidor: no cuenta para saber si es la misma jugada reenviada.
_SERVER_FIELDS = {
    "seq",
    "created_at",
    "order_key",
    "conflict",
    "stale_lease",
    "effective",
    "corrected_by",
    "after_play_id",
}


def _same(play: Play, data: PlayCreate) -> bool:
    mine = to_public(play).model_dump(exclude=_SERVER_FIELDS)
    return mine == data.model_dump(exclude={"after_play_id"})


def _check_people(
    session: Session,
    data: PlayCreate,
    sides: dict[Side, uuid.UUID | None],
) -> None:
    """Que los jugadores sean del plantel del equipo de la jugada."""
    people = [data.roster_entry_id, data.player_in_id, *data.starters]
    ids = {p for p in people if p is not None}
    if not ids:
        return
    registration = sides.get(data.side) if data.side else None
    entries = session.exec(
        select(RosterEntry).where(col(RosterEntry.id).in_(ids))
    ).all()
    if len(entries) != len(ids) or any(
        e.registration_id != registration for e in entries
    ):
        raise UnprocessableError(
            "Los jugadores tienen que ser del plantel de ese equipo"
        )


def _check_correction(session: Session, game: Game, data: PlayCreate) -> bool:
    """Valida la anulación o el reemplazo y devuelve si es un conflicto: la jugada ya
    tenía una corrección (se acepta igual y se marca, como en el modelo TLA+)."""
    if data.corrects_play_id is None:
        if data.kind == PlayKind.VOID:
            raise UnprocessableError("Una anulación lleva la jugada que anula")
        return False
    target = session.get(Play, data.corrects_play_id)
    if not target or target.game_id != game.id:
        raise UnprocessableError("La jugada que se corrige no es de este partido")
    if target.kind == PlayKind.VOID:
        raise UnprocessableError(
            "Una anulación no se corrige: cargá de nuevo la jugada que corresponde"
        )
    return (
        session.exec(
            select(Play.id).where(Play.corrects_play_id == target.id).limit(1)
        ).first()
        is not None
    )


def _order_key(session: Session, game: Game, data: PlayCreate) -> str:
    """La clave para el mismo período y el mismo instante del reloj: al final, o justo
    después de `after_play_id` (una jugada olvidada)."""
    keys = sorted(
        session.exec(
            select(Play.order_key).where(
                Play.game_id == game.id,
                Play.period == data.period,
                Play.clock_ms == data.clock_ms,
            )
        ).all()
    )
    if data.after_play_id is None:
        return key_between(keys[-1] if keys else None, None)
    after = session.get(Play, data.after_play_id)
    if (
        not after
        or after.game_id != game.id
        or (after.period, after.clock_ms) != (data.period, data.clock_ms)
    ):
        raise UnprocessableError(
            "La jugada de referencia tiene que ser del mismo período e instante del reloj"
        )
    following = [k for k in keys if k > after.order_key]
    return key_between(after.order_key, following[0] if following else None)


def create_play(
    session: Session,
    organization: Organization,
    tournament: Tournament,
    game: Game,
    user: User,
    actor: Actor,
    data: PlayCreate,
    *,
    sides: tuple[uuid.UUID | None, uuid.UUID | None] | None = None,
    refresh: bool = True,
) -> tuple[Play, bool]:
    """Carga una jugada. Devuelve la jugada y si es nueva: mandar la misma de nuevo (mismo
    id y mismos datos) devuelve la que ya estaba; con otros datos, 409.

    Un lote (`create_batch`) pasa los equipos del partido (`sides`, que no cambian entre
    jugadas) y `refresh=False`: la planilla y el aviso en vivo se rehacen una vez al
    final del lote, no en cada jugada."""
    if data.id.version != 7:
        raise UnprocessableError(
            "El id de la jugada tiene que ser un UUIDv7 generado en el dispositivo"
        )
    existing = session.get(Play, data.id)
    if existing:
        if existing.game_id != game.id or not _same(existing, data):
            raise ConflictError("Ya hay una jugada con ese id y otros datos")
        return existing, False
    if actor not in (Actor.ADMIN, Actor.SCOREKEEPER):
        raise ForbiddenError("Las jugadas las carga el planillero del partido")
    if game.status == GameStatus.SCHEDULED:
        raise ConflictError("Poné el partido en juego antes de cargar jugadas")
    if game.status == GameStatus.CLOSED and actor != Actor.ADMIN:
        raise ForbiddenError("El partido está cerrado: lo corrige el administrador")
    if (
        game.detail_level == DetailLevel.BOX_SCORE
        and session.exec(
            select(BoxScoreLine.id).where(BoxScoreLine.game_id == game.id).limit(1)
        ).first()
    ):
        raise ConflictError(
            "Este partido ya tiene planilla posterior: no lleva jugadas"
        )

    facts = _facts_from_create(data)
    linked = None
    if data.linked_play_id is not None:
        linked_play = session.get(Play, data.linked_play_id)
        if not linked_play or linked_play.game_id != game.id:
            raise UnprocessableError("La jugada vinculada no es de este partido")
        if session.exec(
            select(Play.id).where(Play.corrects_play_id == linked_play.id).limit(1)
        ).first():
            raise UnprocessableError(
                "La jugada vinculada está anulada o reemplazada: vinculá la que vale"
            )
        linked = _facts(linked_play)
    try:
        check_play(facts)
        check_link(facts, linked)
    except PlayError as e:
        raise UnprocessableError(str(e)) from e
    conflict = _check_correction(session, game, data)
    stale = lease.check_play(
        session, game, actor, data.device_id, data.lease_epoch, data.id
    )
    home, away = sides or lineups.sides(session, organization, tournament, game)
    _check_people(session, data, {Side.HOME: home, Side.AWAY: away})

    # Un número de secuencia por partido, sin huecos: se bloquea el partido.
    session.exec(select(Game).where(Game.id == game.id).with_for_update()).one()
    seq = session.exec(
        select(func.coalesce(func.max(Play.seq), 0)).where(Play.game_id == game.id)
    ).one()
    order_key = _order_key(session, game, data)
    play = Play(
        id=data.id,
        game_id=game.id,
        seq=seq + 1,
        kind=data.kind,
        side=data.side,
        roster_entry_id=data.roster_entry_id,
        period=data.period,
        clock_ms=data.clock_ms,
        linked_play_id=data.linked_play_id,
        order_key=order_key,
        corrects_play_id=data.corrects_play_id,
        conflict=conflict,
        device_id=data.device_id,
        lease_epoch=data.lease_epoch,
        stale_lease=stale,
        details=_details(data),
        tags=[t.value for t in data.tags],
        x=data.x,
        y=data.y,
        created_by_id=user.id,
    )
    game.detail_level = DetailLevel.PLAY_BY_PLAY
    session.add_all([play, game])
    session.flush()
    if refresh:
        rebuild(session, organization, tournament, game)
        live.notify(session, game.id)
    session.commit()
    session.refresh(play)
    return play, True


def list_plays(session: Session, game: Game) -> PlaysPublic:
    """Las jugadas en orden de juego, con lo que cuenta (sin las anuladas, las
    reemplazadas ni las anulaciones) y el marcador que suman."""
    plays = sorted(
        session.exec(select(Play).where(Play.game_id == game.id)).all(),
        key=lambda p: (*play_order(p.period, p.clock_ms, p.order_key), p.seq),
    )
    corrected_by: dict[uuid.UUID, uuid.UUID] = {}
    for p in sorted(plays, key=lambda p: p.seq):
        if p.corrects_play_id is not None:
            corrected_by[p.corrects_play_id] = p.id
    score = {Side.HOME: 0, Side.AWAY: 0}
    public = []
    for p in plays:
        effective = p.kind != PlayKind.VOID and p.id not in corrected_by
        if effective and p.side:
            score[Side(p.side)] += points(_facts(p))
        public.append(
            to_public(p).model_copy(
                update={"effective": effective, "corrected_by": corrected_by.get(p.id)}
            )
        )
    return PlaysPublic(
        data=public,
        count=len(public),
        home_score=score[Side.HOME],
        away_score=score[Side.AWAY],
    )


def get_play(session: Session, game: Game, play_id: uuid.UUID) -> Play:
    play = session.get(Play, play_id)
    if not play or play.game_id != game.id:
        raise NotFoundError("Jugada no encontrada")
    return play


# --- Proyecciones (E7.4) --------------------------------------------------------------


def _effective(session: Session, game: Game) -> list[Play]:
    plays = session.exec(select(Play).where(Play.game_id == game.id)).all()
    corrected = {p.corrects_play_id for p in plays if p.corrects_play_id is not None}
    return sorted(
        (p for p in plays if p.kind != PlayKind.VOID and p.id not in corrected),
        key=lambda p: (*play_order(p.period, p.clock_ms, p.order_key), p.seq),
    )


def projection(session: Session, game: Game) -> Projection:
    return project(
        [
            TimedPlay(_facts(p), p.period, p.clock_ms, p.linked_play_id)
            for p in _effective(session, game)
        ]
    )


def rebuild(
    session: Session, organization: Organization, tournament: Tournament, game: Game
) -> Projection:
    """Rehace la planilla del partido desde sus jugadas: las estadísticas, los líderes
    y las páginas públicas la leen como cualquier otra (E6.2 a E6.6)."""
    result = projection(session, game)
    home, away = lineups.sides(session, organization, tournament, game)
    registration = {Side.HOME: home, Side.AWAY: away}
    session.exec(delete(BoxScoreLine).where(col(BoxScoreLine.game_id) == game.id))
    now = get_datetime_utc()
    for entry_id, line in result.players.items():
        reg = registration.get(result.player_side.get(entry_id, Side.HOME))
        if reg is None:
            continue
        stats = {
            k: v for k, v in vars(line).items() if k not in ("played_ms", "plus_minus")
        }
        session.add(
            BoxScoreLine(
                **stats,
                minutes=round(line.played_ms / 60_000),
                game_id=game.id,
                registration_id=reg,
                roster_entry_id=entry_id,
                updated_at=now,
            )
        )
    session.flush()
    # Las jugadas de un partido en vivo no tocan las proyecciones: no cuenta todavía.
    if projections.counts(game):
        projections.refresh_tournament(session, tournament.id)
    return result


def play_stats_public(result: Projection) -> GamePlayStatsPublic:
    def team(side: Side) -> TeamPlayStats:
        t = result.teams[side]
        return TeamPlayStats(
            points=t.points,
            possessions=round(t.possessions, 1),
            efficiency=t.efficiency,
        )

    return GamePlayStatsPublic(
        version=result.version,
        players=[
            PlayerPlayStats(
                roster_entry_id=entry_id,
                side=result.player_side.get(entry_id, Side.HOME),
                points=line.points,
                minutes=round(line.played_ms / 60_000, 1),
                plus_minus=line.plus_minus,
            )
            for entry_id, line in result.players.items()
        ],
        lineups=[
            LineupPlayStats(
                side=lu.side,
                roster_entry_ids=sorted(lu.players),
                minutes=round(lu.played_ms / 60_000, 1),
                points_for=lu.points_for,
                points_against=lu.points_against,
                plus_minus=lu.plus_minus,
            )
            for lu in result.lineups
        ],
        home=team(Side.HOME),
        away=team(Side.AWAY),
        warnings=result.warnings,
    )


def rebuild_all(session: Session) -> int:
    """Rehace las proyecciones de todos los partidos jugada a jugada (el comando)."""
    games = session.exec(
        select(Game).where(Game.detail_level == DetailLevel.PLAY_BY_PLAY)
    ).all()
    for game in games:
        organization = session.get(Organization, game.organization_id)
        assert organization
        tournament_id = player_stats.tournament_of_game(session, game)
        tournament = session.get(Tournament, tournament_id)
        assert tournament
        rebuild(session, organization, tournament, game)
    session.commit()
    return len(games)


def effective_plays(session: Session, game: Game) -> list[Play]:
    """Las jugadas que cuentan, en orden de juego (para el mapa de tiros, E10.6)."""
    return _effective(session, game)


# --- Lotes (E8.3) ---------------------------------------------------------------------


def create_batch(
    session: Session,
    organization: Organization,
    tournament: Tournament,
    game: Game,
    user: User,
    actor: Actor,
    batch: PlayBatch,
) -> PlayBatchPublic:
    """Carga un lote de la cola de salida, en orden, una jugada por vez y por el mismo
    camino que la carga de a una: reenviar el lote entero deja la base igual. Una jugada
    que no entra no corta el lote: vuelve con su motivo para que la revise el planillero.

    La planilla y el aviso en vivo se rehacen una sola vez, al final del lote (rehacerlos
    en cada jugada hacía que un lote de 200 tardara minutos)."""
    results = []
    sides = lineups.sides(session, organization, tournament, game)
    for data in batch.plays:
        try:
            play, created = create_play(
                session,
                organization,
                tournament,
                game,
                user,
                actor,
                data,
                sides=sides,
                refresh=False,
            )
        except DomainError as e:
            session.rollback()
            results.append(
                PlayBatchResult(id=data.id, status="rejected", detail=str(e))
            )
            continue
        results.append(
            PlayBatchResult(
                id=play.id,
                status="created" if created else "duplicate",
                seq=play.seq,
                stale_lease=play.stale_lease,
            )
        )
    if any(r.status == "created" for r in results):
        rebuild(session, organization, tournament, game)
        live.notify(session, game.id)
        session.commit()
    return PlayBatchPublic(results=results)


# --- En vivo (E9.1) -------------------------------------------------------------------

# Lo que no se muestra al público: con qué dispositivo y permiso se cargó.
PRIVATE_FIELDS = {"device_id", "lease_epoch", "after_play_id"}


def plays_after(
    session: Session, game: Game, after: int
) -> tuple[list[dict[str, object]], int, int]:
    """Las jugadas con `seq` mayor al cursor, en el orden en que llegaron (así el
    cliente puede seguir desde la última), y el marcador de las que cuentan."""
    every = list_plays(session, game)
    news = sorted((p for p in every.data if p.seq > after), key=lambda p: p.seq)
    return (
        [p.model_dump(mode="json", exclude=PRIVATE_FIELDS) for p in news],
        every.home_score,
        every.away_score,
    )


def result_from_plays(
    session: Session, game: Game
) -> tuple[int, int, list[tuple[int, int]]]:
    """El marcador y los parciales que suman las jugadas que cuentan (E7.6): son el
    resultado del partido cargado jugada a jugada."""
    per_period: dict[int, list[int]] = {}
    for p in _effective(session, game):
        scored = per_period.setdefault(p.period, [0, 0])
        if p.side:
            scored[0 if p.side == Side.HOME else 1] += points(_facts(p))
    periods = [
        (per_period.get(n, [0, 0])[0], per_period.get(n, [0, 0])[1])
        for n in range(1, max(per_period, default=0) + 1)
    ]
    return sum(h for h, _ in periods), sum(a for _, a in periods), periods
