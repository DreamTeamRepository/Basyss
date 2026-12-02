"""Fechas de alta y de baja de un jugador en un plantel, hasta cuándo hay altas y el
cuerpo técnico. Es puro: no sabe de la base ni de HTTP.

Cada paso de un jugador por un plantel va del día del alta (`joined_on`) al día de la
baja (`left_on`, sin incluir) o, si sigue, sin fin. Así un jugador que se va del plantel
el 10 de mayo puede volver a ese mismo plantel ese día. A otro equipo del mismo torneo no
puede pasar nunca: no hay pases a mitad de torneo (lo controla el servicio).

Las altas de jugadores cierran el día en que empiezan los playoffs (`closes_on`: el día
del primer partido programado de la primera fase con un cuadro de eliminación). Las bajas
siguen abiertas siempre.

El plantel también tiene su cuerpo técnico (E3.16): a lo sumo un DT (el entrenador
principal) y hasta `MAX_ASSISTANT_COACHES` asistentes activos. No llevan camiseta, no
cuentan como jugadores y se pueden cambiar siempre, también en los playoffs (un equipo
puede cambiar de DT). La regla sin pases vale igual para ellos.
"""

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from app.errors import ConflictError, UnprocessableError

LEFT_BEFORE_JOINED = "La fecha de baja no puede ser anterior a la de alta"
LEFT_IN_THE_FUTURE = "La fecha de baja no puede ser posterior a hoy"
STAFF_WITHOUT_JERSEY = "El cuerpo técnico no lleva camiseta"

# FIBA anota en la planilla un asistente además del DT; el plantel admite dos para tener
# un reemplazo cargado.
MAX_ASSISTANT_COACHES = 2


class RosterRole(StrEnum):
    """El rol de una persona en un plantel."""

    PLAYER = "player"
    HEAD_COACH = "head_coach"
    ASSISTANT_COACH = "assistant_coach"

    @property
    def is_staff(self) -> bool:
        """Si es del cuerpo técnico."""
        return self is not RosterRole.PLAYER


STAFF_ROLES = (RosterRole.HEAD_COACH, RosterRole.ASSISTANT_COACH)


def check_jersey_allowed(role: RosterRole, jersey_number: int | None) -> None:
    """Solo los jugadores llevan camiseta (422)."""
    if role.is_staff and jersey_number is not None:
        raise UnprocessableError(STAFF_WITHOUT_JERSEY)


def check_staff_room(
    role: RosterRole, active_roles: Collection[RosterRole], adding: int = 1
) -> None:
    """Hay lugar en el cuerpo técnico para `adding` personas más con ese rol (409): un
    DT y hasta `MAX_ASSISTANT_COACHES` asistentes activos. `active_roles` son los roles
    del cuerpo técnico activo del plantel."""
    current = sum(1 for active in active_roles if active == role)
    if role is RosterRole.HEAD_COACH and current + adding > 1:
        raise ConflictError(
            "El plantel ya tiene DT: dalo de baja antes de sumar otro"
            if current
            else "El plantel tiene un solo DT: elegí a una sola persona"
        )
    if role is RosterRole.ASSISTANT_COACH and current + adding > MAX_ASSISTANT_COACHES:
        raise ConflictError(
            f"El cuerpo técnico tiene hasta {MAX_ASSISTANT_COACHES} asistentes"
            + (": da de baja a uno antes de sumar otro" if current else "")
        )


def closes_with_playoffs(role: RosterRole) -> bool:
    """Si las altas con ese rol cierran cuando empiezan los playoffs: solo las de
    jugadores. El cuerpo técnico se puede cambiar siempre."""
    return not role.is_staff


@dataclass(frozen=True)
class Stint:
    """El paso de un jugador por un plantel."""

    joined_on: date
    left_on: date | None = None

    @property
    def active(self) -> bool:
        return self.left_on is None

    @property
    def empty(self) -> bool:
        """Alta y baja el mismo día: un paso de cero días."""
        return self.left_on is not None and self.left_on <= self.joined_on

    def overlaps(self, other: Stint) -> bool:
        """Si los dos pasos comparten algún día. Uno de cero días no comparte ninguno."""
        if self.empty or other.empty:
            return False
        return (other.left_on is None or self.joined_on < other.left_on) and (
            self.left_on is None or other.joined_on < self.left_on
        )


def check_stint(stint: Stint, today: date) -> None:
    """La baja va desde el alta y no puede ser futura (dar de baja es algo que ya pasó)."""
    if stint.left_on is None:
        return
    if stint.left_on < stint.joined_on:
        raise UnprocessableError(LEFT_BEFORE_JOINED)
    if stint.left_on > today:
        raise UnprocessableError(LEFT_IN_THE_FUTURE)


def first_overlap[T](stint: Stint, others: Iterable[tuple[T, Stint]]) -> T | None:
    """El primero de `others` que se pisa con `stint`, o None."""
    for key, other in others:
        if stint.overlaps(other):
            return key
    return None


def short_date(value: date) -> str:
    """El día y el mes: "07/03"."""
    return value.strftime("%d/%m")


def roster_closed(today: date, closes_on: date | None) -> bool:
    """Si las altas ya cerraron: hoy es el día en que empiezan los playoffs, o después.
    Sin playoffs programados, siguen abiertas."""
    return closes_on is not None and today >= closes_on


def check_roster_open(joined_on: date, today: date, closes_on: date | None) -> None:
    """Un alta entra solo antes de los playoffs, por el día de hoy y por su fecha de
    alta (409)."""
    if closes_on is not None and roster_closed(today, closes_on):
        raise ConflictError(
            f"Las altas cerraron: la fase de playoffs empezó el {short_date(closes_on)}"
        )
    check_joined_before(joined_on, closes_on)


def check_joined_before(joined_on: date, closes_on: date | None) -> None:
    """La fecha de alta va antes del día en que empiezan los playoffs (409). Vale también
    al corregir la fecha de alta de un jugador que ya estaba."""
    if closes_on is not None and joined_on >= closes_on:
        raise ConflictError(
            f"La fecha de alta tiene que ser anterior al {short_date(closes_on)}, "
            "cuando empiezan los playoffs"
        )
