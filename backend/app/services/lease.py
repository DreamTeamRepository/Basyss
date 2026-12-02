"""La carga del partido y el reloj de juego (E7.3): un permiso de un solo dispositivo,
como en el modelo `specs/CargaSinConexion.tla`."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlmodel import Session, col, select

from app.domain.game_status import Actor, GameStatus
from app.domain.lease import LEASE_TTL, Grant, LeaseCheck, can_acquire, check, current
from app.errors import ConflictError, ForbiddenError
from app.models import (
    Game,
    GameClock,
    GameClockPublic,
    GameClockUpdate,
    GameLeasePublic,
    LeasePublic,
    LeaseRequest,
    ScoringLease,
    User,
)
from app.models.common import get_datetime_utc


def _leases(session: Session, game: Game) -> list[ScoringLease]:
    return list(
        session.exec(
            select(ScoringLease)
            .where(ScoringLease.game_id == game.id)
            .order_by(col(ScoringLease.epoch))
        ).all()
    )


def _grants(leases: list[ScoringLease]) -> list[Grant]:
    return [
        Grant(
            lease.epoch,
            lease.device_id,
            lease.expires_at,
            lease.released,
            lease.released_at,
        )
        for lease in leases
    ]


def _public(session: Session, lease: ScoringLease) -> LeasePublic:
    user = session.get(User, lease.user_id) if lease.user_id else None
    return LeasePublic(
        epoch=lease.epoch,
        device_id=lease.device_id,
        holder_name=(user.full_name or user.email) if user else None,
        expires_at=lease.expires_at,
    )


def read_lease(session: Session, game: Game) -> GameLeasePublic:
    leases = _leases(session, game)
    vigente = current(_grants(leases), get_datetime_utc())
    if vigente is None:
        return GameLeasePublic(lease=None)
    lease = next(lease for lease in leases if lease.epoch == vigente.epoch)
    return GameLeasePublic(lease=_public(session, lease))


def acquire(
    session: Session, game: Game, user: User, actor: Actor, data: LeaseRequest
) -> GameLeasePublic:
    """Toma la carga, o la renueva si ya la tiene ese dispositivo. Si la tiene otro, solo
    el administrador se la puede sacar (`take_over`): es pasar la carga."""
    if actor not in (Actor.ADMIN, Actor.SCOREKEEPER):
        raise ForbiddenError("La carga la toma el planillero del partido")
    if game.status in (GameStatus.FINAL, GameStatus.CLOSED) and actor != Actor.ADMIN:
        raise ConflictError("El partido ya terminó")
    # Un permiso por vez: se bloquea el partido.
    session.exec(select(Game).where(Game.id == game.id).with_for_update()).one()
    now = get_datetime_utc()
    leases = _leases(session, game)
    grants = _grants(leases)
    vigente = current(grants, now)
    if vigente and vigente.device_id == data.device_id:
        lease = next(lease for lease in leases if lease.epoch == vigente.epoch)
        lease.expires_at = now + LEASE_TTL
    else:
        if not can_acquire(grants, data.device_id, now):
            if not (data.take_over and actor == Actor.ADMIN):
                raise ConflictError(
                    "La carga la tiene otro dispositivo: pedísela o que la suelte"
                )
            old = next(
                lease for lease in leases if vigente and lease.epoch == vigente.epoch
            )
            old.released = True
            old.released_at = now
            session.add(old)
        lease = ScoringLease(
            game_id=game.id,
            epoch=max((g.epoch for g in grants), default=0) + 1,
            device_id=data.device_id,
            user_id=user.id,
            expires_at=now + LEASE_TTL,
        )
    session.add(lease)
    session.commit()
    session.refresh(lease)
    return GameLeasePublic(lease=_public(session, lease))


def release(session: Session, game: Game, device_id: str) -> GameLeasePublic:
    """Suelta la carga (para pasarla a otro dispositivo)."""
    leases = _leases(session, game)
    vigente = current(_grants(leases), get_datetime_utc())
    if vigente is None or vigente.device_id != device_id:
        raise ConflictError("Este dispositivo no tiene la carga")
    lease = next(lease for lease in leases if lease.epoch == vigente.epoch)
    lease.released = True
    lease.released_at = get_datetime_utc()
    session.add(lease)
    session.commit()
    return GameLeasePublic(lease=None)


def played_at(play_id: uuid.UUID) -> datetime:
    """La hora del dispositivo al cargar la jugada: los primeros 48 bits del UUIDv7."""
    return datetime.fromtimestamp((play_id.int >> 80) / 1000, tz=UTC)


def check_play(
    session: Session,
    game: Game,
    actor: Actor,
    device_id: str | None,
    epoch: int | None,
    play_id: uuid.UUID | None = None,
) -> bool:
    """Si la jugada puede entrar y si viene con un permiso viejo (se marca). Sin ningún
    permiso de ese dispositivo, no entra. El administrador puede cargar sin la carga
    (por ejemplo, corregir después del partido)."""
    result = check(
        _grants(_leases(session, game)),
        device_id,
        epoch,
        get_datetime_utc(),
        played_at(play_id) if play_id is not None and play_id.version == 7 else None,
    )
    if result == LeaseCheck.LATE:
        raise ConflictError(
            "Este dispositivo ya no tenía la carga cuando cargó la jugada: la pasaron a "
            "otro o venció"
        )
    if result == LeaseCheck.FORBIDDEN:
        if actor == Actor.ADMIN and device_id is None:
            return False
        raise ForbiddenError("Tomá la carga del partido antes de cargar jugadas")
    return result == LeaseCheck.STALE


def _clock_public(clock: GameClock) -> GameClockPublic:
    remaining = clock.remaining_ms
    if clock.running:
        elapsed = get_datetime_utc() - clock.updated_at
        remaining = max(0, remaining - elapsed // timedelta(milliseconds=1))
    return GameClockPublic(
        period=clock.period,
        remaining_ms=remaining,
        running=clock.running,
        updated_at=clock.updated_at,
    )


def read_clock(session: Session, game: Game) -> GameClockPublic | None:
    clock = session.get(GameClock, game.id)
    return _clock_public(clock) if clock else None


def set_clock(
    session: Session, game: Game, actor: Actor, data: GameClockUpdate
) -> GameClockPublic:
    """Arranca o frena el reloj de juego. Solo con la carga vigente: con una vieja no se
    toca el reloj (el modelo no lo cubre; se prueba en el código)."""
    stale = check_play(session, game, actor, data.device_id, data.lease_epoch)
    if stale:
        raise ConflictError("Este dispositivo ya no tiene la carga: tomala de nuevo")
    clock = session.get(GameClock, game.id) or GameClock(
        game_id=game.id, remaining_ms=0
    )
    clock.period = data.period
    clock.remaining_ms = data.remaining_ms
    clock.running = data.running
    clock.updated_at = get_datetime_utc()
    session.add(clock)
    session.commit()
    session.refresh(clock)
    return _clock_public(clock)
