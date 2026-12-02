"""Planilla posterior por la API (E6.2): sube de nivel sin perder el resultado, avisa si
la suma no coincide, solo jugadores de la alineación, permisos y acceso cruzado."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.models import OrgRole
from tests.api.routes.test_lineups import Alineacion
from tests.utils.liga import Liga
from tests.utils.organization import create_member


@pytest.fixture
def a(client: TestClient, db: Session) -> Alineacion:
    a = Alineacion(client, db)
    for registration in (a.home, a.away):
        assert a.save(registration, a.body(registration, count=8)).status_code == 200
    return a


def lines(a: Alineacion, registration: str, points: list[int]) -> dict[str, Any]:
    """Una línea por jugador: sus puntos como dobles (y un libre si es impar)."""
    return {
        "lines": [
            {
                "roster_entry_id": entry["id"],
                "two_made": p // 2,
                "two_attempted": p // 2 + 2,
                "free_made": p % 2,
                "free_attempted": p % 2,
                "defensive_rebounds": 3,
                "assists": 1,
            }
            for entry, p in zip(a.roster[registration], points, strict=False)
        ]
    }


def box(
    a: Alineacion, registration: str, body: dict[str, Any], member: Any = None
) -> Any:
    return a.liga.call(
        "put",
        a.liga.t(f"games/{a.game['id']}/box-score/{registration}"),
        body,
        member=member,
    )


def finish(a: Alineacion, home: int, away: int) -> None:
    a.liga.ok(
        "put",
        a.liga.t(f"games/{a.game['id']}/result"),
        {"home_score": home, "away_score": away},
    )


def test_level_up_keeps_the_result(a: Alineacion) -> None:
    finish(a, 30, 21)
    r = box(a, a.home, lines(a, a.home, [10, 10, 5, 5]))
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["detail_level"] == "box_score"
    assert data["home"]["points"] == 30
    assert data["home"]["warning"] is None
    first = data["home"]["lines"][0]
    assert first["starter"] is True and first["rebounds"] == 3
    game = a.liga.ok("get", a.liga.t(f"games/{a.game['id']}"))
    assert (game["home_score"], game["away_score"]) == (30, 21)
    assert game["detail_level"] == "box_score"


def test_warns_when_the_sum_does_not_match(a: Alineacion) -> None:
    finish(a, 30, 21)
    r = box(a, a.away, lines(a, a.away, [10, 9]))
    assert r.status_code == 200, r.text
    assert "suma 19 puntos y el resultado dice 21" in r.json()["away"]["warning"]


def test_rules(a: Alineacion) -> None:
    r = box(a, a.home, lines(a, a.home, [10]))
    assert r.status_code == 409  # programado
    finish(a, 30, 21)
    outside = lines(a, a.home, [10])
    outside["lines"][0]["roster_entry_id"] = a.roster[a.home][12]["id"]
    assert box(a, a.home, outside).status_code == 422
    bad = lines(a, a.home, [10])
    bad["lines"][0]["two_made"] = 9
    bad["lines"][0]["two_attempted"] = 3
    r = box(a, a.home, bad)
    assert r.status_code == 400
    assert "convertidos" in r.json()["detail"]
    a.liga.ok(
        "put",
        a.liga.t(f"games/{a.game['id']}/result"),
        {"outcome": "forfeit", "loser_side": "home"},
    )
    r = box(a, a.home, lines(a, a.home, [10]))
    assert r.status_code == 409
    assert "W.O." in r.json()["detail"]


def test_who_loads(client: TestClient, db: Session, a: Alineacion) -> None:
    scorekeeper = create_member(db, client, a.liga.organization, OrgRole.SCOREKEEPER)
    a.liga.ok(
        "patch",
        a.liga.t(f"games/{a.game['id']}"),
        {"scorekeeper_user_id": str(scorekeeper.user.id)},
    )
    finish(a, 30, 21)
    delegate = create_member(db, client, a.liga.organization, OrgRole.DELEGATE)
    assert box(a, a.home, lines(a, a.home, [10]), delegate).status_code == 403
    assert box(a, a.home, lines(a, a.home, [10]), scorekeeper).status_code == 200


def test_cross_access(client: TestClient, db: Session, a: Alineacion) -> None:
    other = Liga(client, db)
    path = f"tournaments/{a.liga.tournament}/games/{a.game['id']}/box-score"
    assert other.call("get", path).status_code == 404
    r = client.put(
        a.liga.url(f"{path}/{a.home}"),
        headers=other.admin.headers,
        json=lines(a, a.home, [10]),
    )
    assert r.status_code == 404
