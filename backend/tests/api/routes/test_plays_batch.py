"""Lotes de jugadas (E8.3): reenviar el mismo lote deja la base igual, el orden se
respeta y una jugada que no entra no corta el lote."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, func, select

from app.models import Play
from tests.api.routes.test_lineups import Alineacion
from tests.api.routes.test_plays import live, path, shot
from tests.utils.liga import Liga


@pytest.fixture
def a(client: TestClient, db: Session) -> Alineacion:
    a = Alineacion(client, db)
    live(a)
    return a


def batch(a: Alineacion, plays: list[dict[str, Any]]) -> Any:
    return a.liga.call("post", f"{path(a)}/batch", {"plays": plays})


def test_resending_a_batch_changes_nothing(a: Alineacion, db: Session) -> None:
    made = shot(a, made=True)
    missed = shot(a, "away", made=False)
    plays = [made, missed]
    r = batch(a, plays)
    assert r.status_code == 200, r.text
    first = r.json()["results"]
    assert [x["status"] for x in first] == ["created", "created"]
    assert [x["seq"] for x in first] == [1, 2]

    def count() -> int:
        return db.exec(
            select(func.count())
            .select_from(Play)
            .where(Play.game_id == uuid.UUID(a.game["id"]))
        ).one()

    before = (count(), a.liga.ok("get", path(a)))
    again = batch(a, plays).json()["results"]
    assert [x["status"] for x in again] == ["duplicate", "duplicate"]
    assert [x["seq"] for x in again] == [1, 2]
    assert (count(), a.liga.ok("get", path(a))) == before

    # Una que no entra (otra con el mismo id y otros datos) no corta el lote.
    third = shot(a, made=True)
    r = batch(a, [{**made, "points": 3}, third]).json()["results"]
    assert r[0]["status"] == "rejected" and "otros datos" in r[0]["detail"]
    assert r[1]["status"] == "created" and r[1]["seq"] == 3


def test_cross_access(client: TestClient, db: Session, a: Alineacion) -> None:
    other = Liga(client, db)
    p = f"tournaments/{a.liga.tournament}/games/{a.game['id']}/plays/batch"
    assert other.call("post", p, {"plays": [shot(a, made=True)]}).status_code == 404
