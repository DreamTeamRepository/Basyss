"""Páginas públicas de equipo y jugador (E6.6): plantel, partidos y estadísticas, la
valoración explicada y los menores con nombre e inicial."""

import random
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from tests.api.routes.test_box_scores import box, finish, lines
from tests.api.routes.test_lineups import Alineacion
from tests.utils.liga import Liga

API = settings.API_V1_STR


@pytest.fixture
def a(client: TestClient, db: Session) -> Alineacion:
    a = Alineacion(client, db)
    # Un menor en el plantel local.
    a.liga.ok(
        "post",
        a.liga.t(f"registrations/{a.home}/roster/new-player"),
        {
            "first_name": "Tomás",
            "last_name": "Pequeño",
            "birth_date": "2012-05-01",
            "document_type": "dni",
            "document_number": str(random.randint(10_000_000, 99_999_999)),
            "jersey_number": 77,
        },
    )
    for registration in (a.home, a.away):
        assert a.save(registration, a.body(registration, count=8)).status_code == 200
    return a


def public(a: Alineacion, path: str) -> Any:
    return a.client.get(
        f"{API}/public/orgs/{a.liga.organization.slug}/tournaments/{a.liga.tournament}/{path}"
    )


def test_team_and_player(a: Alineacion) -> None:
    r = public(a, f"teams/{a.home}")
    assert r.status_code == 200, r.text
    team = r.json()
    names = {p["name"] for p in team["players"]}
    assert "Tomás P." in names and "Tomás Pequeño" not in names
    assert len(team["games"]) >= 1 and team["player_stats"] is True

    # Sin partidos jugados, el jugador no tiene página todavía.
    person = team["players"][0]["person_id"]
    assert public(a, f"players/{person}").status_code == 404

    a.liga.ok("post", a.liga.t(f"games/{a.game['id']}/status"), {"status": "live"})
    finish(a, 30, 21)
    a.liga.ok("post", a.liga.t(f"games/{a.game['id']}/status"), {"status": "final"})
    assert box(a, a.home, lines(a, a.home, [10, 10, 5, 5])).status_code == 200
    assert box(a, a.away, lines(a, a.away, [11, 10])).status_code == 200

    shooter = a.liga.ok("get", f"tournaments/{a.liga.tournament}/stats")["players"]
    best = max(shooter, key=lambda p: p["points"])
    r = public(a, f"players/{best['person_id']}")
    assert r.status_code == 200, r.text
    player = r.json()
    assert player["points"] == best["points"] and player["games"] == 1
    assert "Valoración FIBA" in player["efficiency_explained"]
    assert public(a, f"teams/{a.home}").json()["points"] == 30


def test_not_found_and_cross_access(
    client: TestClient, db: Session, a: Alineacion
) -> None:
    other = Liga(client, db)
    assert public(a, f"teams/{other.registrations[0]['id']}").status_code == 404
    r = client.get(
        f"{API}/public/orgs/{other.organization.slug}/tournaments/{a.liga.tournament}/teams/{a.home}"
    )
    assert r.status_code == 404
