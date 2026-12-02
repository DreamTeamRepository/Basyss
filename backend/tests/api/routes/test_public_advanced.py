"""Estadísticas avanzadas públicas (E10.2) y mapa de tiros (E10.6): solo con partidos
jugada a jugada; las jugadas sin posición no rompen el mapa."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from tests.api.routes.test_lineups import Alineacion
from tests.api.routes.test_plays import live, player, post, shot

API = settings.API_V1_STR


@pytest.fixture
def a(client: TestClient, db: Session) -> Alineacion:
    return Alineacion(client, db)


def public(a: Alineacion, path: str) -> Any:
    r = a.client.get(
        f"{API}/public/orgs/{a.liga.organization.slug}/tournaments/{a.liga.tournament}/{path}"
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_no_play_by_play_no_section(a: Alineacion) -> None:
    assert public(a, f"teams/{a.home}/advanced") is None
    assert public(a, f"teams/{a.home}/shots") == []


def test_advanced_and_shots(a: Alineacion) -> None:
    live(a)
    base = {"period": 1, "clock_ms": 600_000}
    assert (
        post(a, {**base, "id": str(uuid.uuid7()), "kind": "period_start"}).status_code
        == 201
    )
    for side, reg in (("home", a.home), ("away", a.away)):
        body = {
            **base,
            "id": str(uuid.uuid7()),
            "kind": "starters",
            "side": side,
            "starters": [player(a, reg, n) for n in range(5)],
        }
        assert post(a, body).status_code == 201
    three = {**shot(a, made=True), "points": 3, "clock_ms": 500_000}
    assert post(a, three).status_code == 201
    # Un tiro sin posición: cuenta, pero no está en el mapa.
    no_spot = {**shot(a, made=False), "clock_ms": 400_000, "x": None, "y": None}
    assert post(a, no_spot).status_code == 201

    advanced = public(a, f"teams/{a.home}/advanced")
    assert advanced["games"] == 1 and advanced["possessions"] == 2.0
    assert advanced["efficiency"] == 150.0
    [lineup] = advanced["lineups"]
    assert len(lineup["players"]) == 5 and lineup["plus_minus"] == 3

    shots = public(a, f"teams/{a.home}/shots")
    assert shots == [{"x": 0.3, "y": 0.6, "points": 3, "made": True}]
    shooter = a.roster[a.home][0]["person_id"]
    assert public(a, f"players/{shooter}/shots") == shots
    assert public(a, f"teams/{a.away}/shots") == []
