"""Un partido cargado jugada a jugada termina con el resultado que suman sus jugadas
(lo encontró la aceptación E7.6: no se podía finalizar sin cargar el resultado a mano)."""

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from tests.api.routes.test_lineups import Alineacion
from tests.api.routes.test_plays import live, post, shot


@pytest.fixture
def a(client: TestClient, db: Session) -> Alineacion:
    a = Alineacion(client, db)
    live(a)
    return a


def status(a: Alineacion, target: str) -> object:
    return a.liga.call(
        "post", a.liga.t(f"games/{a.game['id']}/status"), {"status": target}
    )


def test_finishes_with_the_plays_score(a: Alineacion) -> None:
    assert post(a, {**shot(a, made=True), "points": 3}).status_code == 201
    assert post(a, {**shot(a, "away", made=True), "period": 4}).status_code == 201
    r = status(a, "final")
    assert r.status_code == 200, r.text
    game = r.json()
    assert (game["home_score"], game["away_score"]) == (3, 2)
    assert game["periods"] == [[3, 0], [0, 0], [0, 0], [0, 2]]
    assert status(a, "closed").status_code == 200


def test_a_tie_cannot_finish(a: Alineacion) -> None:
    assert post(a, shot(a, made=True)).status_code == 201
    assert post(a, shot(a, "away", made=True)).status_code == 201
    r = status(a, "final")
    assert r.status_code == 400 and "empat" in r.json()["detail"].lower()


def test_without_every_period_no_partials(a: Alineacion) -> None:
    assert post(a, {**shot(a, made=True), "points": 3}).status_code == 201
    r = status(a, "final")
    assert r.status_code == 200, r.text
    assert (r.json()["home_score"], r.json()["periods"]) == (3, None)
