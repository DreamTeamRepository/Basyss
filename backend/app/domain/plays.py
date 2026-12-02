"""Jugadas del partido (E7.1, ADR 0009): el catálogo de FIBA LiveStats y las reglas de
las jugadas vinculadas, como funciones puras.

Una jugada nunca se edita ni se borra (append-only). Las que describen a otra (asistencia,
tapa, rebote, robo, falta recibida y libre) apuntan a ella, y el servidor valida el
vínculo: la asistencia va a un tiro convertido de un compañero, la tapa a un tiro errado
del rival, el rebote a un tiro o libre errado, el robo a una pérdida del rival, la falta
recibida a una falta del rival y el libre a la falta que lo dio.
"""

import uuid
from dataclasses import dataclass
from enum import StrEnum


class PlayKind(StrEnum):
    PERIOD_START = "period_start"
    PERIOD_END = "period_end"
    JUMP_BALL = "jump_ball"
    SHOT = "shot"
    FREE_THROW = "free_throw"
    REBOUND = "rebound"
    ASSIST = "assist"
    BLOCK = "block"
    STEAL = "steal"
    TURNOVER = "turnover"
    FOUL = "foul"
    FOUL_DRAWN = "foul_drawn"
    SUBSTITUTION = "substitution"
    TIMEOUT = "timeout"
    STARTERS = "starters"
    # Anulación de otra jugada (E7.2): la corrige sin borrarla.
    VOID = "void"


class Side(StrEnum):
    HOME = "home"
    AWAY = "away"


class ReboundType(StrEnum):
    OFFENSIVE = "offensive"
    DEFENSIVE = "defensive"


class FoulType(StrEnum):
    PERSONAL = "personal"
    TECHNICAL = "technical"
    UNSPORTSMANLIKE = "unsportsmanlike"
    DISQUALIFYING = "disqualifying"


class FoulOn(StrEnum):
    """A quién se le cobra la falta."""

    PLAYER = "player"
    COACH = "coach"
    BENCH = "bench"


class PlayTag(StrEnum):
    FAST_BREAK = "fast_break"
    SECOND_CHANCE = "second_chance"
    FROM_TURNOVER = "from_turnover"
    IN_PAINT = "in_paint"


# Las que se cargan sin equipo (las del partido) y las que describen a otra.
GAME_KINDS = frozenset(
    {PlayKind.PERIOD_START, PlayKind.PERIOD_END, PlayKind.JUMP_BALL, PlayKind.VOID}
)
LINKED_KINDS = frozenset(
    {
        PlayKind.ASSIST,
        PlayKind.BLOCK,
        PlayKind.REBOUND,
        PlayKind.STEAL,
        PlayKind.FOUL_DRAWN,
        PlayKind.FREE_THROW,
    }
)
# Las que siempre son de un jugador (rebote y pérdida pueden ser de equipo; la falta,
# del entrenador o del banco).
PLAYER_KINDS = frozenset(
    {
        PlayKind.SHOT,
        PlayKind.FREE_THROW,
        PlayKind.ASSIST,
        PlayKind.BLOCK,
        PlayKind.STEAL,
        PlayKind.FOUL_DRAWN,
        PlayKind.SUBSTITUTION,
    }
)


class PlayError(ValueError):
    """Una jugada que no cumple el catálogo o un vínculo inválido."""


@dataclass(frozen=True)
class PlayFacts:
    """Lo que las reglas necesitan de una jugada."""

    id: uuid.UUID
    kind: PlayKind
    side: Side | None
    player: uuid.UUID | None
    points: int | None = None
    made: bool | None = None
    rebound: ReboundType | None = None
    foul: FoulType | None = None
    foul_on: FoulOn | None = None
    player_in: uuid.UUID | None = None
    starters: tuple[uuid.UUID, ...] = ()
    free_throw: tuple[int, int] | None = None  # n de m


def _other(side: Side | None) -> Side | None:
    return None if side is None else Side.AWAY if side == Side.HOME else Side.HOME


def check_play(play: PlayFacts) -> None:
    """Que la jugada tenga lo que su tipo pide, sin mirar las demás."""
    if play.kind in GAME_KINDS:
        if play.side is not None or play.player is not None:
            raise PlayError("Esta jugada es del partido: va sin equipo ni jugador")
        return
    if play.side is None:
        raise PlayError("Falta el equipo de la jugada")
    if play.kind in PLAYER_KINDS and play.player is None:
        raise PlayError("Falta el jugador de la jugada")
    if play.kind == PlayKind.SHOT:
        if play.points not in (2, 3) or play.made is None:
            raise PlayError("Un tiro es de 2 o de 3, convertido o errado")
    if play.kind == PlayKind.FREE_THROW:
        if play.made is None or play.free_throw is None:
            raise PlayError("Un libre lleva si entró y cuál es (n de m)")
        n, m = play.free_throw
        if not 1 <= n <= m <= 3:
            raise PlayError("Un libre es el 1, 2 o 3 de 1, 2 o 3 tiros")
    if play.kind == PlayKind.REBOUND and play.rebound is None:
        raise PlayError("Falta si el rebote es ofensivo o defensivo")
    if play.kind == PlayKind.FOUL:
        if play.foul is None or play.foul_on is None:
            raise PlayError("Falta el tipo de falta y a quién se cobra")
        if (play.foul_on == FoulOn.PLAYER) != (play.player is not None):
            raise PlayError(
                "La falta de un jugador lleva el jugador; la del entrenador o el banco, no"
            )
        if play.foul_on != FoulOn.PLAYER and play.foul == FoulType.UNSPORTSMANLIKE:
            raise PlayError("La antideportiva es siempre de un jugador")
    if play.kind == PlayKind.SUBSTITUTION and (
        play.player_in is None or play.player_in == play.player
    ):
        raise PlayError("Un cambio lleva el jugador que sale y otro que entra")
    if play.kind == PlayKind.STARTERS and (
        len(play.starters) != 5 or len(set(play.starters)) != 5
    ):
        raise PlayError("Los titulares son cinco jugadores distintos")


def check_link(play: PlayFacts, linked: PlayFacts | None) -> None:
    """Que el vínculo de la jugada sea el que corresponde (ADR 0009)."""
    if play.kind not in LINKED_KINDS:
        if linked is not None:
            raise PlayError("Esta jugada no se vincula a otra")
        return
    if linked is None:
        if play.kind == PlayKind.REBOUND:
            return  # el rebote del salto o de un tiro fuera de la planilla
        raise PlayError("Falta la jugada a la que se vincula")
    rival = _other(play.side)
    if play.kind == PlayKind.ASSIST:
        if not (
            linked.kind == PlayKind.SHOT
            and linked.made
            and linked.side == play.side
            and linked.player != play.player
        ):
            raise PlayError("La asistencia va a un tiro convertido de un compañero")
    elif play.kind == PlayKind.BLOCK:
        if not (
            linked.kind == PlayKind.SHOT
            and linked.made is False
            and linked.side == rival
        ):
            raise PlayError("La tapa va a un tiro errado del rival")
    elif play.kind == PlayKind.REBOUND:
        if not (
            linked.kind in (PlayKind.SHOT, PlayKind.FREE_THROW) and linked.made is False
        ):
            raise PlayError("El rebote va a un tiro o un libre errado")
        offensive = linked.side == play.side
        if offensive != (play.rebound == ReboundType.OFFENSIVE):
            raise PlayError(
                "El rebote del tiro propio es ofensivo; el del tiro rival, defensivo"
            )
    elif play.kind == PlayKind.STEAL:
        if not (linked.kind == PlayKind.TURNOVER and linked.side == rival):
            raise PlayError("El robo va a una pérdida del rival")
    elif play.kind == PlayKind.FOUL_DRAWN:
        if not (
            linked.kind == PlayKind.FOUL
            and linked.side == rival
            and linked.foul_on == FoulOn.PLAYER
        ):
            raise PlayError("La falta recibida va a una falta de un jugador rival")
    elif play.kind == PlayKind.FREE_THROW and not (
        linked.kind == PlayKind.FOUL and linked.side == rival
    ):
        raise PlayError("El libre va a la falta del rival que lo dio")


def points(play: PlayFacts) -> int:
    """Los puntos que suma la jugada a su equipo."""
    if play.kind == PlayKind.SHOT and play.made:
        return play.points or 0
    if play.kind == PlayKind.FREE_THROW and play.made:
        return 1
    return 0
