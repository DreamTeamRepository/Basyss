"""La carga del partido (E7.3, ADR 0004 y 0009, modelo `specs/CargaSinConexion.tla`).

Un solo dispositivo tiene la carga: un permiso numerado (epoch) que da el servidor, que
vence si el dispositivo no lo renueva y que se puede soltar o pasar a otro. Las reglas,
como en el modelo:

- Con el permiso vigente, la jugada entra normal.
- Con un permiso que el servidor le dio a ese mismo dispositivo pero que ya no es el
  vigente (venció o se pasó sin que se enterara), la jugada se acepta y se marca para
  que la revise el planillero: nunca se rechaza ni se corrige sola.
- Con un permiso que nunca fue de ese dispositivo (o sin permiso), no se carga.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

# Lo que dura el permiso sin renovarlo. La mesa lo renueva mientras está abierta.
LEASE_TTL = timedelta(minutes=10)


@dataclass(frozen=True)
class Grant:
    epoch: int
    device_id: str
    expires_at: datetime
    released: bool = False

    def active(self, now: datetime) -> bool:
        return not self.released and now < self.expires_at


class LeaseCheck(StrEnum):
    CURRENT = "current"
    STALE = "stale"
    FORBIDDEN = "forbidden"


def current(grants: list[Grant], now: datetime) -> Grant | None:
    """El permiso vigente: el último, si no venció ni se soltó."""
    last = max(grants, key=lambda g: g.epoch, default=None)
    return last if last and last.active(now) else None


def check(
    grants: list[Grant], device_id: str | None, epoch: int | None, now: datetime
) -> LeaseCheck:
    """Cómo entra una jugada cargada por `device_id` con el permiso `epoch`."""
    if device_id is None or epoch is None:
        return LeaseCheck.FORBIDDEN
    grant = next((g for g in grants if g.epoch == epoch), None)
    if grant is None or grant.device_id != device_id:
        return LeaseCheck.FORBIDDEN
    vigente = current(grants, now)
    return LeaseCheck.CURRENT if vigente == grant else LeaseCheck.STALE


def can_acquire(grants: list[Grant], device_id: str, now: datetime) -> bool:
    """Se toma (o renueva) si nadie la tiene o si ya la tiene ese dispositivo."""
    vigente = current(grants, now)
    return vigente is None or vigente.device_id == device_id
