"""Carga del resultado por la API (E4.2): jugado con parciales, W.O., derrota por
default, correcciones de un partido cerrado, permisos y acceso cruzado."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from tests.api.routes.test_game_status import Partido
from tests.utils.liga import Liga


@pytest.fixture
def p(client: TestClient, db: Session) -> Partido:
    return Partido(client, db)


def test_scorekeeper_loads_the_result_with_periods(p: Partido) -> None:
    assert p.status("live", p.scorekeeper).status_code == 200
    periods = [[20, 18], [19, 17], [20, 20], [19, 16]]
    r = p.result(
        {"home_score": 78, "away_score": 71, "periods": periods}, p.scorekeeper
    )
    assert r.status_code == 200, r.text
    game = r.json()
    assert (game["home_score"], game["away_score"]) == (78, 71)
    assert game["periods"] == periods
    assert game["outcome"] == "played"
    assert game["loser_side"] is None
    # Se puede corregir mientras no esté cerrado, también finalizado.
    assert p.status("final", p.scorekeeper).status_code == 200
    r = p.result({"home_score": 78, "away_score": 72}, p.scorekeeper)
    assert r.status_code == 200, r.text
    assert r.json()["periods"] is None
    # En el fixture se ve igual.
    fixture = p.liga.ok("get", p.liga.t(f"groups/{p.group['id']}/fixture"))
    shown = fixture["rounds"][0]["games"][0]
    assert (shown["home_score"], shown["away_score"]) == (78, 72)


def test_validations(p: Partido) -> None:
    assert p.status("live").status_code == 200
    cases: list[tuple[dict[str, Any], str]] = [
        ({"home_score": 70, "away_score": 70}, "no hay empate"),
        ({"home_score": 70}, "Cargá los tantos"),
        (
            {"home_score": 10, "away_score": 5, "periods": [[5, 5], [5, 0]]},
            "Faltan parciales",
        ),
        (
            {
                "home_score": 10,
                "away_score": 5,
                "periods": [[5, 5], [5, 0], [0, 0], [1, 0]],
            },
            "no suman",
        ),
        ({"outcome": "forfeit"}, "W.O."),
    ]
    for body, message in cases:
        r = p.result(body)
        assert r.status_code == 400, (body, r.text)
        assert message in r.json()["detail"]
    invalid: list[dict[str, Any]] = [
        {"home_score": -1, "away_score": 3},
        {"outcome": "otro"},
        {"home_score": 1, "away_score": 0, "loser_side": "medio"},
    ]
    for body in invalid:
        assert p.result(body).status_code == 422
    game = p.liga.ok("get", p.liga.t(f"games/{p.game['id']}"))
    assert game["outcome"] is None and game["home_score"] is None


def test_forfeit_and_default(p: Partido) -> None:
    r = p.result({"outcome": "forfeit", "loser_side": "home"})
    assert r.status_code == 200, r.text
    game = r.json()
    assert (game["home_score"], game["away_score"]) == (0, 20)
    assert (game["outcome"], game["loser_side"]) == ("forfeit", "home")
    assert game["status"] == "final"
    # Derrota por default con el ganador abajo: 2 a 0.
    r = p.result(
        {
            "outcome": "default_loss",
            "loser_side": "home",
            "home_score": 40,
            "away_score": 31,
        }
    )
    assert r.status_code == 200, r.text
    assert (r.json()["home_score"], r.json()["away_score"]) == (0, 2)
    # Con el ganador arriba queda el resultado.
    r = p.result(
        {
            "outcome": "default_loss",
            "loser_side": "away",
            "home_score": 40,
            "away_score": 31,
        }
    )
    assert (r.json()["home_score"], r.json()["away_score"]) == (40, 31)


def test_correcting_a_closed_game_is_recorded(p: Partido) -> None:
    assert p.result({"home_score": 70, "away_score": 61}).status_code == 200
    assert p.status("closed").status_code == 200
    r = p.result({"home_score": 70, "away_score": 62}, p.scorekeeper)
    assert r.status_code == 403
    assert "cerrado" in r.json()["detail"]
    r = p.result({"home_score": 70, "away_score": 62})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "closed"
    [correction] = p.corrections().json()["data"]
    assert correction["field"] == "result"
    assert correction["before"]["away_score"] == 61
    assert correction["after"]["away_score"] == 62
    assert correction["after"]["outcome"] == "played"


def test_who_loads(p: Partido) -> None:
    assert p.status("live").status_code == 200
    body = {"home_score": 70, "away_score": 61}
    r = p.result(body, p.other_scorekeeper)
    assert r.status_code == 403
    assert "planillero del partido" in r.json()["detail"]


def test_cross_access(client: TestClient, db: Session, p: Partido) -> None:
    other = Liga(client, db)
    path = f"tournaments/{p.liga.tournament}/games/{p.game['id']}/result"
    body = {"home_score": 70, "away_score": 61}
    assert other.call("put", path, body).status_code == 404
    r = client.put(p.liga.url(path), headers=other.admin.headers, json=body)
    assert r.status_code == 404
    game = p.liga.ok("get", p.liga.t(f"games/{p.game['id']}"))
    assert game["outcome"] is None
