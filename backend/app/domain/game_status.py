"""Estados del partido y quién los cambia (E4.1).

Es puro: no sabe de la base ni de HTTP. El partido va de programado a en juego, a
finalizado y a cerrado:

- El planillero asignado (o el administrador) lo pone en juego y lo finaliza.
- El administrador puede finalizarlo sin pasar por "en juego" (un resultado que llega
  después, un W.O.) y es el único que lo cierra.
- Un partido cerrado solo lo reabre el administrador (vuelve a finalizado), y eso queda
  registrado como corrección.

No se vuelve atrás de otra forma: un partido en juego o finalizado no vuelve a
programado, porque ya puede tener resultado.
"""

from enum import StrEnum

from app.errors import ConflictError, ForbiddenError


class GameStatus(StrEnum):
    SCHEDULED = "scheduled"
    LIVE = "live"
    FINAL = "final"
    CLOSED = "closed"


class Actor(StrEnum):
    """Quién pide el cambio, con respecto a ese partido."""

    ADMIN = "admin"
    SCOREKEEPER = "scorekeeper"
    OTHER = "other"


STATE_NAMES = {
    GameStatus.SCHEDULED: "programado",
    GameStatus.LIVE: "en juego",
    GameStatus.FINAL: "finalizado",
    GameStatus.CLOSED: "cerrado",
}

# (desde, hacia) -> quiénes pueden hacerlo.
TRANSITIONS: dict[tuple[GameStatus, GameStatus], frozenset[Actor]] = {
    (GameStatus.SCHEDULED, GameStatus.LIVE): frozenset(
        {Actor.ADMIN, Actor.SCOREKEEPER}
    ),
    (GameStatus.LIVE, GameStatus.FINAL): frozenset({Actor.ADMIN, Actor.SCOREKEEPER}),
    (GameStatus.SCHEDULED, GameStatus.FINAL): frozenset({Actor.ADMIN}),
    (GameStatus.FINAL, GameStatus.CLOSED): frozenset({Actor.ADMIN}),
    (GameStatus.CLOSED, GameStatus.FINAL): frozenset({Actor.ADMIN}),
}


def allowed_targets(current: GameStatus, actor: Actor) -> list[GameStatus]:
    """Los estados a los que `actor` puede llevar un partido en `current`, en orden."""
    return [
        target
        for target in GameStatus
        if actor in TRANSITIONS.get((current, target), frozenset())
    ]


def check_transition(current: GameStatus, target: GameStatus, actor: Actor) -> None:
    """Valida el cambio de estado: 409 si no existe ese paso, 403 si existe pero no le
    toca a quien lo pide."""
    actors = TRANSITIONS.get((current, target))
    if actors is None:
        raise ConflictError(
            f"Un partido {STATE_NAMES[current]} no puede pasar a {STATE_NAMES[target]}"
        )
    if actor not in actors:
        raise ForbiddenError(
            f"Pasar un partido de {STATE_NAMES[current]} a {STATE_NAMES[target]} "
            "le toca al administrador"
            if actors == {Actor.ADMIN}
            else "Solo el planillero del partido o el administrador cambian su estado"
        )


def is_correction(current: GameStatus) -> bool:
    """Cambiar algo de un partido cerrado es una corrección: queda registrada."""
    return current == GameStatus.CLOSED
