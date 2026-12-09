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


def test_player_line_for_the_placa(a: Alineacion) -> None:
    """E11.6: la planilla pública y la página del jugador dicen quién es menor (sin
    placa individual) y en qué partidos terminados tiene planilla."""
    minor = a.liga.ok(
        "post",
        a.liga.t(f"registrations/{a.home}/roster/new-player"),
        {
            "first_name": "Juana",
            "last_name": "Chiquita",
            "birth_date": "2013-03-01",
            "document_type": "dni",
            "document_number": str(random.randint(10_000_000, 99_999_999)),
            "jersey_number": 88,
        },
    )
    a.roster[a.home].insert(0, minor)
    assert a.save(a.home, a.body(a.home, count=8)).status_code == 200
    game = a.game["id"]
    a.liga.ok("post", a.liga.t(f"games/{game}/status"), {"status": "live"})
    finish(a, 30, 21)
    assert box(a, a.home, lines(a, a.home, [10, 10, 5, 5])).status_code == 200
    assert box(a, a.away, lines(a, a.away, [11, 10])).status_code == 200

    # En juego todavía no cuenta: sin partidos, sin página.
    adult = a.roster[a.home][1]["person_id"]
    assert public(a, f"players/{adult}").status_code == 404

    a.liga.ok("post", a.liga.t(f"games/{game}/status"), {"status": "final"})
    home = public(a, f"games/{game}/box-score").json()["home"]["lines"]
    by_person = {line["person_id"]: line for line in home}
    assert by_person[minor["person_id"]]["is_minor"] is True
    assert by_person[minor["person_id"]]["last_name"] == "C."
    assert by_person[adult]["is_minor"] is False
    assert by_person[adult]["jersey_number"] == 1

    player = public(a, f"players/{adult}").json()
    assert player["is_minor"] is False and player["game_ids"] == [game]
    young = public(a, f"players/{minor['person_id']}").json()
    assert young["is_minor"] is True and young["name"] == "Juana C."
    # Uno de la alineación sin planilla no tiene página: no hay partido para la placa.
    bench = a.roster[a.home][6]["person_id"]
    assert public(a, f"players/{bench}").status_code == 404


def test_leaders_with_brand_and_minor(a: Alineacion) -> None:
    """Líderes públicos (E11.8): cada uno trae la sigla y la marca de su equipo (para la
    placa) y un menor sale con nombre e inicial del apellido, aunque tenga nombre
    compuesto."""
    minor = a.liga.ok(
        "post",
        a.liga.t(f"registrations/{a.home}/roster/new-player"),
        {
            "first_name": "Juan Pablo",
            "last_name": "Pérez",
            "birth_date": "2011-03-01",
            "document_type": "dni",
            "document_number": str(random.randint(10_000_000, 99_999_999)),
            "jersey_number": 78,
        },
    )
    home = [minor, *a.roster[a.home][:7]]
    assert (
        a.save(
            a.home,
            {
                "players": [
                    {"roster_entry_id": e["id"], "starter": i < 5}
                    for i, e in enumerate(home)
                ]
            },
        ).status_code
        == 200
    )
    a.liga.ok("post", a.liga.t(f"games/{a.game['id']}/status"), {"status": "live"})
    finish(a, 30, 21)
    a.liga.ok("post", a.liga.t(f"games/{a.game['id']}/status"), {"status": "final"})
    a.roster[a.home] = home
    assert box(a, a.home, lines(a, a.home, [12, 10, 4, 4])).status_code == 200
    assert box(a, a.away, lines(a, a.away, [11, 10])).status_code == 200

    r = public(a, "leaders")
    assert r.status_code == 200, r.text
    points = next(s for s in r.json()["stats"] if s["stat"] == "points")["leaders"]
    first = points[0]
    assert first["name"] == "Juan Pablo P." and first["total"] == 12
    assert "Pérez" not in r.text
    assert first["registration_id"] == a.home
    home_team = next(reg["team"] for reg in a.liga.registrations if reg["id"] == a.home)
    assert first["team_short_name"] == home_team["short_name"]
    assert first["team_brand"]["primary_color"].startswith("#")
    assert first["team_brand"]["crest_url"] is None
    # Los mayores, con el nombre completo.
    assert any(p["name"] == "Jugador 1 Prueba" for p in points[1:])


def test_team_id_to_follow_the_team(a: Alineacion) -> None:
    """Favoritos (E13.5): el equipo se sigue por su id, el mismo en todos sus torneos,
    así que la página del equipo y cada partido lo dicen (no solo la inscripción)."""
    team_of = {reg["id"]: reg["team"]["id"] for reg in a.liga.registrations}
    r = public(a, f"teams/{a.home}")
    assert r.status_code == 200, r.text
    assert r.json()["team_id"] == team_of[a.home]
    game = public(a, f"games/{a.game['id']}").json()
    assert game["home_team_id"] == team_of[a.home]
    assert game["away_team_id"] == team_of[a.away]
    detail = a.client.get(
        f"{API}/public/orgs/{a.liga.organization.slug}/tournaments/{a.liga.tournament}"
    ).json()
    played = next(g for g in detail["games"] if g["id"] == a.game["id"])
    assert (played["home_team_id"], played["away_team_id"]) == (
        team_of[a.home],
        team_of[a.away],
    )
