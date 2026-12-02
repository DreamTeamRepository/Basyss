"""Estadísticas acumuladas (E6.3): se actualizan con cada planilla, reconstruirlas da lo
mismo, solo cuentan partidos terminados y acceso cruzado."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.models import Tournament
from app.services import player_stats
from tests.api.routes.test_box_scores import box, finish, lines
from tests.api.routes.test_lineups import Alineacion
from tests.utils.liga import Liga


@pytest.fixture
def a(client: TestClient, db: Session) -> Alineacion:
    a = Alineacion(client, db)
    for registration in (a.home, a.away):
        assert a.save(registration, a.body(registration, count=8)).status_code == 200
    return a


def stats(a: Alineacion) -> dict[str, object]:
    data: dict[str, object] = a.liga.ok("get", f"tournaments/{a.liga.tournament}/stats")
    return data


def test_box_scores_feed_the_stats(a: Alineacion, db: Session) -> None:
    a.liga.ok("post", a.liga.t(f"games/{a.game['id']}/status"), {"status": "live"})
    # En juego todavía no cuenta.
    finish(a, 30, 21)
    a.liga.ok("post", a.liga.t(f"games/{a.game['id']}/status"), {"status": "final"})
    assert box(a, a.home, lines(a, a.home, [10, 10, 5, 5])).status_code == 200
    assert box(a, a.away, lines(a, a.away, [11, 10])).status_code == 200
    data = stats(a)
    players = data["players"]
    assert isinstance(players, list)
    assert len(players) == 6
    assert sorted(p["points"] for p in players) == [5, 5, 10, 10, 10, 11]
    assert all(p["games"] == 1 and p["rebounds"] == 3 for p in players)
    teams = {t["registration_id"]: t for t in data["teams"]}  # type: ignore[attr-defined]
    assert teams[a.home]["points"] == 30 and teams[a.home]["games"] == 1
    assert teams[a.away]["points"] == 21 and teams[a.away]["assists"] == 2

    # Reconstruir desde cero da lo mismo.
    db.expire_all()
    tournament = db.get(Tournament, a.liga.tournament)
    assert tournament
    computed = player_stats.compute(db, tournament.id)
    assert sum(t.points for t in computed.values()) == 51
    player_stats.rebuild_all(db)
    assert stats(a) == data

    # Corregir la planilla actualiza en la misma operación.
    assert box(a, a.home, lines(a, a.home, [10, 10, 10])).status_code == 200
    teams = {t["registration_id"]: t for t in stats(a)["teams"]}  # type: ignore[attr-defined]
    assert teams[a.home]["points"] == 30


def test_cross_access(client: TestClient, db: Session, a: Alineacion) -> None:
    other = Liga(client, db)
    assert (
        other.call("get", f"tournaments/{a.liga.tournament}/stats").status_code == 404
    )
    r = client.get(
        a.liga.url(f"tournaments/{a.liga.tournament}/stats"),
        headers=other.admin.headers,
    )
    assert r.status_code == 404


def test_efficiency_and_mvps(a: Alineacion) -> None:
    finish(a, 30, 21)
    assert box(a, a.home, lines(a, a.home, [10, 10, 5, 5])).status_code == 200
    r = box(a, a.away, lines(a, a.away, [11, 10]))
    data = r.json()
    # Cada línea: puntos + 3 rebotes + 1 asistencia − 2 dobles errados.
    eff = {
        line["points"]: line["efficiency"]
        for team in (data["home"], data["away"])
        for line in team["lines"]
    }
    assert eff[10] == 10 + 3 + 1 - 2
    # 11 puntos (el mejor) pero perdió; empata en valoración con nadie: es el MVP.
    assert data["mvp"]["points"] == 11
    stats_data: Any = stats(a)
    assert stats_data["mvp"]["points"] == 11
    [round_mvp] = stats_data["round_mvps"]
    assert round_mvp["round_name"] == "Fecha 1"
    assert round_mvp["efficiency"] == 11 + 3 + 1 - 2


def test_leaders_by_hand(a: Alineacion) -> None:
    """Un partido: local 10, 10, 5, 5 y visitante 11, 10 (todos con 3 rebotes y 1
    asistencia). Líderes en puntos: 11, 10, 10, 10, 5. Con un mínimo del 100 % de los
    partidos, siguen todos (jugaron el único partido)."""
    a.liga.ok(
        "patch",
        f"tournaments/{a.liga.tournament}",
        {"ruleset": {"leaders_min_games_percent": 100}},
    )
    finish(a, 30, 21)
    assert box(a, a.home, lines(a, a.home, [10, 10, 5, 5])).status_code == 200
    assert box(a, a.away, lines(a, a.away, [11, 10])).status_code == 200
    data: Any = a.liga.ok("get", f"tournaments/{a.liga.tournament}/leaders")
    assert data["min_games_percent"] == 100
    by_stat = {s["stat"]: s["leaders"] for s in data["stats"]}
    assert [p["total"] for p in by_stat["points"]] == [11, 10, 10, 10, 5]
    assert by_stat["points"][0]["average"] == 11.0
    assert [p["total"] for p in by_stat["efficiency"]][0] == 13
    assert all(p["total"] == 3 for p in by_stat["rebounds"])
