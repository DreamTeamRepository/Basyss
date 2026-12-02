"""Proyecciones desde las jugadas por la API (E7.4): la planilla sale de las jugadas,
anular recalcula todo, reconstruir da lo mismo y acceso cruzado."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.services import plays as plays_service
from tests.api.routes.test_lineups import Alineacion
from tests.api.routes.test_plays import live, path, player, post
from tests.utils.liga import Liga


@pytest.fixture
def a(client: TestClient, db: Session) -> Alineacion:
    a = Alineacion(client, db)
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
    return a


def stats(a: Alineacion) -> dict[str, Any]:
    data: dict[str, Any] = a.liga.ok(
        "get", a.liga.t(f"games/{a.game['id']}/play-stats")
    )
    return data


def box(a: Alineacion) -> dict[str, Any]:
    data: dict[str, Any] = a.liga.ok("get", a.liga.t(f"games/{a.game['id']}/box-score"))
    return data


def test_box_score_comes_from_the_plays(a: Alineacion, db: Session) -> None:
    three = {
        "id": str(uuid.uuid7()),
        "kind": "shot",
        "side": "home",
        "roster_entry_id": player(a, a.home, 0),
        "period": 1,
        "clock_ms": 480_000,
        "points": 3,
        "made": True,
    }
    assert post(a, three).status_code == 201
    data = stats(a)
    assert data["version"] == 1 and data["warnings"] == []
    assert data["home"]["points"] == 3 and data["home"]["possessions"] == 1.0
    shooter = next(
        p for p in data["players"] if p["roster_entry_id"] == three["roster_entry_id"]
    )
    assert (shooter["points"], shooter["minutes"], shooter["plus_minus"]) == (3, 2.0, 3)
    assert {lu["side"] for lu in data["lineups"]} == {"home", "away"}
    # La planilla (E6.2) y las estadísticas del torneo la leen como cualquier otra.
    planilla = box(a)
    assert (
        planilla["detail_level"] == "play_by_play" and planilla["home"]["points"] == 3
    )
    totals = a.liga.ok("get", f"tournaments/{a.liga.tournament}/stats")
    assert (
        sum(p["points"] for p in totals["players"]) == 0
    )  # en juego: todavía no cuenta

    # Anular el triple recalcula todo.
    void = {
        "id": str(uuid.uuid7()),
        "kind": "void",
        "period": 1,
        "clock_ms": 480_000,
        "corrects_play_id": three["id"],
    }
    assert post(a, void).status_code == 201
    assert stats(a)["home"]["points"] == 0 and box(a)["home"]["points"] == 0

    # Reconstruir da lo mismo; el comando también.
    rebuilt = a.liga.ok("post", a.liga.t(f"games/{a.game['id']}/play-stats/rebuild"))
    assert rebuilt == stats(a)
    assert plays_service.rebuild_all(db) >= 1

    # La planilla posterior no se carga a mano en un partido jugada a jugada.
    r = a.liga.call(
        "put",
        a.liga.t(f"games/{a.game['id']}/box-score/{a.home}"),
        {"lines": [{"roster_entry_id": player(a, a.home, 0), "two_made": 1}]},
    )
    assert r.status_code == 409


def test_cross_access(client: TestClient, db: Session, a: Alineacion) -> None:
    other = Liga(client, db)
    p = f"tournaments/{a.liga.tournament}/games/{a.game['id']}/play-stats"
    assert other.call("get", p).status_code == 404
    assert other.call("post", f"{p}/rebuild").status_code == 404
    assert path(a)  # la misma ruta base de las jugadas
