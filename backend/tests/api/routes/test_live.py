"""En vivo (E9.1): novedades desde el cursor, sin datos de la carga, y avisos por SSE con
LISTEN/NOTIFY de Postgres: al reconectar, el cliente recibe exactamente lo que le faltaba."""

import asyncio
import json
import uuid
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.core.db import engine
from app.models import Game
from app.services import live
from app.services import plays as plays_service
from tests.api.routes.test_lineups import Alineacion
from tests.api.routes.test_plays import live as set_live
from tests.api.routes.test_plays import post, shot
from tests.utils.liga import Liga

API = settings.API_V1_STR


@pytest.fixture
def a(client: TestClient, db: Session) -> Alineacion:
    a = Alineacion(client, db)
    set_live(a)
    return a


def public(a: Alineacion, after: int) -> Any:
    r = a.client.get(
        f"{API}/public/orgs/{a.liga.organization.slug}/tournaments/{a.liga.tournament}"
        f"/games/{a.game['id']}/plays?after={after}"
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_news_from_the_cursor(a: Alineacion) -> None:
    for side in ("home", "away", "home"):
        assert (
            post(a, {**shot(a, side, made=True), "device_id": None}).status_code == 201
        )
    every = public(a, 0)
    assert [p["seq"] for p in every["plays"]] == [1, 2, 3] and every["cursor"] == 3
    assert (every["home_score"], every["away_score"]) == (4, 2)
    assert "device_id" not in every["plays"][0]
    # En el inicio de la organización, el partido en juego con su marcador (E9.2).
    org = a.client.get(f"{API}/public/orgs/{a.liga.organization.slug}").json()
    [live_game] = [g for g in org["live_games"] if g["id"] == a.game["id"]]
    assert (live_game["home_score"], live_game["away_score"]) == (4, 2)
    news = public(a, 2)
    assert [p["seq"] for p in news["plays"]] == [3]
    assert public(a, 3)["plays"] == []


def test_sse_wakes_with_notify(a: Alineacion) -> None:
    game_id = uuid.UUID(a.game["id"])

    def read(cursor: int) -> Any:
        with Session(engine) as session:
            game = session.get(Game, game_id)
            assert game
            return plays_service.plays_after(session, game, cursor)

    def events(raw: str) -> dict[str, Any]:
        data = next(line for line in raw.splitlines() if line.startswith("data: "))
        payload: dict[str, Any] = json.loads(data.removeprefix("data: "))
        return payload

    async def scenario() -> None:
        assert post(a, shot(a, made=True)).status_code == 201
        # Un cliente que ya vio la jugada 1 se conecta: recibe nada nuevo, y espera.
        stream = live.stream(game_id, 1, read, heartbeat=10)
        first = events(await anext(stream))
        assert first["plays"] == [] and first["cursor"] == 1
        # Otra conexión (como otro proceso del backend) carga dos jugadas.
        await asyncio.to_thread(post, a, shot(a, "away", made=True))
        second = events(await asyncio.wait_for(anext(stream), timeout=10))
        third_shot = shot(a, made=False)
        if len(second["plays"]) == 1:
            await asyncio.to_thread(post, a, third_shot)
            more = events(await asyncio.wait_for(anext(stream), timeout=10))
            seqs = [p["seq"] for p in second["plays"] + more["plays"]]
        else:
            seqs = [p["seq"] for p in second["plays"]]
        assert seqs[0] == 2
        await stream.aclose()
        # Un NOTIFY desde una conexión de afuera (otro proceso del backend) despierta a
        # los que esperan ese partido en este proceso.
        dsn = str(settings.DATABASE_URL).replace(
            "postgresql+psycopg://", "postgresql://"
        )
        async with live.listener.watch(game_id) as event:
            with psycopg.connect(dsn, autocommit=True) as other:
                other.execute("SELECT pg_notify(%s, %s)", (live.CHANNEL, str(game_id)))
            await asyncio.wait_for(event.wait(), timeout=10)

    # En Windows, psycopg async necesita el loop de selectores (en Linux es el de siempre).
    asyncio.run(scenario(), loop_factory=asyncio.SelectorEventLoop)


def test_public_rules(client: TestClient, db: Session, a: Alineacion) -> None:
    other = Liga(client, db)
    r = client.get(
        f"{API}/public/orgs/{other.organization.slug}/tournaments/{a.liga.tournament}"
        f"/games/{a.game['id']}/plays"
    )
    assert r.status_code == 404
