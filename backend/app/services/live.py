"""En vivo para el público (E9.1, ADR 0009): avisos por SSE con LISTEN/NOTIFY de Postgres
y lectura de novedades desde el cursor del cliente.

- Cada jugada aceptada hace `NOTIFY basyss_plays, '<game_id>'` dentro de su transacción,
  así el aviso sale recién cuando la jugada está guardada.
- Cada proceso del backend tiene un solo `LISTEN` (una conexión) que despierta a los
  clientes conectados a ese partido. Como el aviso pasa por Postgres, funciona con
  varios procesos o máquinas.
- El cliente manda su cursor (el último `seq` que vio). El aviso solo despierta: lo que
  se manda siempre es "todo lo que tiene `seq` mayor al cursor", así que al reconectar
  recibe exactamente lo que le faltaba, ni más ni menos.
"""

import asyncio
import contextlib
import json
import logging
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator, Callable

import psycopg
from sqlalchemy import text
from sqlmodel import Session

from app.core.config import settings

CHANNEL = "basyss_plays"
HEARTBEAT_S = 15

logger = logging.getLogger(__name__)


def notify(session: Session, game_id: uuid.UUID) -> None:
    """Avisa que el partido tiene novedades (sale al hacer commit)."""
    session.connection().execute(
        text("SELECT pg_notify(:channel, :game)"),
        {"channel": CHANNEL, "game": str(game_id)},
    )


def _dsn() -> str:
    return str(settings.DATABASE_URL).replace(
        "postgresql+psycopg://", "postgresql://", 1
    )


class Listener:
    """Un `LISTEN` por proceso que reparte los avisos a quienes esperan cada partido."""

    def __init__(self) -> None:
        self._waiters: defaultdict[str, set[asyncio.Event]] = defaultdict(set)
        self._task: asyncio.Task[None] | None = None
        self._ready = asyncio.Event()

    def _ensure(self) -> None:
        loop = asyncio.get_running_loop()
        if self._task is None or self._task.done() or self._task.get_loop() is not loop:
            self._ready = asyncio.Event()
            self._task = loop.create_task(self._run())

    async def _run(self) -> None:
        while True:
            try:
                async with await psycopg.AsyncConnection.connect(
                    _dsn(), autocommit=True
                ) as conn:
                    await conn.execute(f"LISTEN {CHANNEL}")
                    self._ready.set()
                    async for note in conn.notifies():
                        for event in self._waiters.get(note.payload, set()):
                            event.set()
            except Exception:  # la base se reinició o se cortó: reintenta
                logger.exception("Se cortó el LISTEN de jugadas; reintento")
                # Que nadie se quede esperando un aviso que no va a llegar.
                for events in self._waiters.values():
                    for event in events:
                        event.set()
                await asyncio.sleep(1)

    @contextlib.asynccontextmanager
    async def watch(self, game_id: uuid.UUID) -> AsyncIterator[asyncio.Event]:
        self._ensure()
        event = asyncio.Event()
        key = str(game_id)
        self._waiters[key].add(event)
        # Escuchando antes de leer: así no se pierde un aviso entre la lectura y el LISTEN.
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._ready.wait(), timeout=5)
        try:
            yield event
        finally:
            self._waiters[key].discard(event)


listener = Listener()


async def stream(
    game_id: uuid.UUID,
    after: int,
    read: Callable[[int], tuple[list[dict[str, object]], int, int]],
    *,
    heartbeat: float = HEARTBEAT_S,
    max_events: int | None = None,
) -> AsyncIterator[str]:
    """Los eventos SSE del partido: primero lo que le falta al cliente desde `after`, y
    después cada vez que hay novedades. `read(after)` devuelve las jugadas con `seq`
    mayor, y el marcador. Un comentario cada `heartbeat` segundos mantiene viva la
    conexión."""
    cursor = after
    sent = 0
    async with listener.watch(game_id) as event:
        while True:
            event.clear()
            plays, home, away = await asyncio.to_thread(read, cursor)
            if plays or sent == 0:
                if plays:
                    cursor = int(str(plays[-1]["seq"]))
                payload = {
                    "plays": plays,
                    "cursor": cursor,
                    "home_score": home,
                    "away_score": away,
                }
                yield f"id: {cursor}\nevent: plays\ndata: {json.dumps(payload, default=str)}\n\n"
                sent += 1
                if max_events is not None and sent >= max_events:
                    return
            try:
                await asyncio.wait_for(event.wait(), timeout=heartbeat)
            except TimeoutError:
                yield ": sigo acá\n\n"
