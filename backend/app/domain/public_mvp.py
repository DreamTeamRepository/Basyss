"""MVP del público (E12.6): las reglas de la votación, sin base ni HTTP.

- **Cuándo cierra**: al día siguiente de abrirse, a las 12:00 de Argentina. La votación
  se abre cuando el partido terminado tiene planilla (la primera vez que alguien la mira:
  no hay cron), así que un partido de la noche cierra al mediodía siguiente y uno con
  planilla posterior cargada tarde tiene igual su día de votación.
- **Partidos viejos**: un partido de hace más de `MAX_OPEN_DELAY` no abre votación (al
  estrenar el MVP del público no se abren las de todos los partidos jugados).
- **Candidatos**: los `CANDIDATES` de mayor valoración; los demás que jugaron se votan
  como "otro". Empatados en valoración: más puntos y después el orden alfabético
  (apellido y nombre), el mismo orden con el que se desempata el ganador.
- **Ganador**: el de más votos. Empatados: mayor valoración en el partido, más puntos y el
  orden alfabético (y la persona, para que siempre haya uno solo). Sin votos no hay
  ganador. Solo cuentan los votos a alguien que está en la planilla: si una corrección
  lo saca, sus votos no cuentan.
- **Límite por conexión**: `MAX_VOTES_PER_IP` votos por partido desde una misma IP. Es
  tolerante porque en una cancha muchos celulares comparten la IP (el wifi del club, la
  red del celular); un voto por celular lo sostiene la marca del dispositivo.
"""

from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from typing import Any

from app.domain.scheduling import ARGENTINA, local_day

CANDIDATES = 5
CLOSING_TIME = time(12, 0)
MAX_OPEN_DELAY = timedelta(days=7)
MAX_VOTES_PER_IP = 25


def closes_at(opened_at: datetime) -> datetime:
    """Las 12:00 de Argentina del día siguiente a la apertura, en UTC."""
    day = local_day(opened_at) + timedelta(days=1)
    return datetime.combine(day, CLOSING_TIME, tzinfo=ARGENTINA).astimezone(UTC)


def can_open(played_at: datetime, now: datetime) -> bool:
    """Si un partido jugado en `played_at` todavía abre su votación."""
    return now - played_at <= MAX_OPEN_DELAY


@dataclass(frozen=True)
class Player:
    """Un jugador del partido (una línea de su planilla)."""

    player: Hashable
    # "Apellido Nombre", para el último desempate.
    sort_name: str
    efficiency: int
    points: int


def _rank(p: Player) -> tuple[int, int, str, str]:
    return (-p.efficiency, -p.points, p.sort_name, str(p.player))


def ranked(players: Sequence[Player]) -> list[Player]:
    """Los jugadores de mayor a menor valoración: los primeros `CANDIDATES` son los
    candidatos y el resto va en "otro"."""
    return sorted(players, key=_rank)


def winner(
    players: Sequence[Player], votes: Mapping[Any, int]
) -> tuple[Player, int] | None:
    """El MVP del público y sus votos (None si nadie votó a alguien de la planilla)."""
    voted = [(p, votes.get(p.player, 0)) for p in players]
    voted = [(p, n) for p, n in voted if n > 0]
    if not voted:
        return None
    return min(voted, key=lambda pair: (-pair[1], *_rank(pair[0])))
