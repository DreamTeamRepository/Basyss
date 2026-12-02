"""La carga del partido (E7.3 y E8.5, ADR 0004 y 0009, modelo
`specs/CargaSinConexion.tla`).

Un solo dispositivo tiene la carga: un permiso numerado (epoch) que da el servidor, que
vence si el dispositivo no lo renueva y que se puede soltar o pasar a otro. Las reglas,
como en el modelo:

- Con el permiso vigente, la jugada entra normal.
- Con un permiso que el servidor le dio a ese mismo dispositivo pero que ya no es el
  vigente (venció o se pasó sin que se enterara), la jugada se acepta y se marca para
  que la revise el planillero: nunca se rechaza ni se corrige sola.
- Con un permiso que nunca fue de ese dispositivo (o sin permiso), no se carga.
- Traspaso (E8.5): la jugada con un permiso viejo se acepta solo si el dispositivo la
  cargó antes de que el permiso dejara de valer (la hora sale de su UUIDv7, con un margen
  por el reloj del dispositivo). Si la cargó después, el dispositivo ya sabía (o debía
  saber) que no tenía la carga, y no entra: en el modelo, un dispositivo solo carga
  mientras cree tener el permiso.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

# Lo que dura el permiso sin renovarlo. La mesa lo renueva mientras está abierta.
LEASE_TTL = timedelta(minutes=10)
# Lo que se le tolera al reloj del dispositivo al comparar la hora de una jugada.
CLOCK_MARGIN = timedelta(seconds=30)


@dataclass(frozen=True)
class Grant:
    epoch: int
    device_id: str
    expires_at: datetime
    released: bool = False
    released_at: datetime | None = None

    def active(self, now: datetime) -> bool:
        return not self.released and now < self.expires_at

    @property
    def ended_at(self) -> datetime:
        """Cuándo dejó de valer: cuando se soltó o se pasó, o cuando venció."""
        if self.released and self.released_at is not None:
            return min(self.released_at, self.expires_at)
        return self.expires_at


class LeaseCheck(StrEnum):
    CURRENT = "current"
    STALE = "stale"
    FORBIDDEN = "forbidden"
    # Un permiso viejo usado después de que dejó de valer (E8.5).
    LATE = "late"


def current(grants: list[Grant], now: datetime) -> Grant | None:
    """El permiso vigente: el último, si no venció ni se soltó."""
    last = max(grants, key=lambda g: g.epoch, default=None)
    return last if last and last.active(now) else None


def check(
    grants: list[Grant],
    device_id: str | None,
    epoch: int | None,
    now: datetime,
    played_at: datetime | None = None,
) -> LeaseCheck:
    """Cómo entra una jugada cargada por `device_id` con el permiso `epoch`, a la hora
    `played_at` del dispositivo."""
    if device_id is None or epoch is None:
        return LeaseCheck.FORBIDDEN
    grant = next((g for g in grants if g.epoch == epoch), None)
    if grant is None or grant.device_id != device_id:
        return LeaseCheck.FORBIDDEN
    if current(grants, now) == grant:
        return LeaseCheck.CURRENT
    if played_at is not None and played_at > grant.ended_at + CLOCK_MARGIN:
        return LeaseCheck.LATE
    return LeaseCheck.STALE


def can_acquire(grants: list[Grant], device_id: str, now: datetime) -> bool:
    """Se toma (o renueva) si nadie la tiene o si ya la tiene ese dispositivo."""
    vigente = current(grants, now)
    return vigente is None or vigente.device_id == device_id
