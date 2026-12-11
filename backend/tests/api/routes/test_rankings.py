"""Ranking de jugadores por categoría de ranking y zona (E13.3), por la API pública.

La base de pruebas es una sola para toda la corrida: cada prueba mira solo a sus
jugadores (con nombres propios) y usa una categoría de ranking distinta para que el
orden no dependa de lo que cargaron las demás."""

import itertools
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.domain.ranking import MIN_GAMES
from tests.api.routes.test_career import mark_demo
from tests.utils.ranking import (
    CORDOBA,
    ROSARIO,
    SANTA_FE,
    VILLA_MARIA,
    VILLA_NUEVA,
    LigaDeZona,
    adults,
    ranking_category_id,
)

API = settings.API_V1_STR


_tags = itertools.count(100_000)


def tag() -> str:
    """Un apellido que no usa otra prueba (la base de pruebas es una por corrida)."""
    return f"R{next(_tags)}"


def ranking(
    client: TestClient, category: str, zone: str, code: str, status: int = 200
) -> dict[str, Any]:
    r = client.get(
        f"{API}/public/rankings",
        params={
            "ranking_category_id": ranking_category_id(client, category),
            "zone": zone,
            "code": code,
        },
    )
    assert r.status_code == status, r.text
    body: dict[str, Any] = r.json()
    return body


def mine(body: dict[str, Any], last_name: str) -> list[tuple[str, int, float]]:
    """Los de esta prueba, en el orden del ranking: nombre, partidos y promedio."""
    return [
        (e["name"], e["games"], e["efficiency_average"])
        for e in body["entries"]
        if e["name"].endswith(last_name)
    ]


def test_ranking_by_city_and_province(client: TestClient, db: Session) -> None:
    last = tag()
    villa_maria = LigaDeZona(
        client,
        db,
        adults(
            *(f"{n} {last}" for n in ("Ana", "Bruno", "Ceci", "Dani", "Eze", "Fede"))
        ),
        ranking="Maxi +40",
    )
    # Fede juega solo cuatro partidos: no llega al mínimo.
    for n in range(MIN_GAMES):
        villa_maria.play([5, 4, 3, 2, 1, None if n == 4 else 9], game=n)
    villa_nueva = LigaDeZona(
        client,
        db,
        adults(*(f"{n} {last}" for n in ("Gabi", "Hugo", "Iván", "Juan", "Kevin"))),
        city=VILLA_NUEVA,
        ranking="Maxi +40",
    )
    villa_nueva.season([6, 0, 0, 0, 0])
    rosario = LigaDeZona(
        client,
        db,
        adults(*(f"{n} {last}" for n in ("Lucas", "Mati", "Nico", "Omar", "Pablo"))),
        province=SANTA_FE,
        city=ROSARIO,
        ranking="Maxi +40",
    )
    rosario.season([20, 20, 20, 20, 20])

    city = ranking(client, "Maxi +40", "city", VILLA_MARIA)
    assert city["zone"] == {
        "kind": "city",
        "code": VILLA_MARIA,
        "name": "Villa María",
        "province_name": "Córdoba",
    }
    assert city["ranking_category"]["label"] == "Maxi +40 masculino"
    assert city["min_games"] == MIN_GAMES
    assert mine(city, last) == [
        (f"Ana {last}", 5, 10.0),
        (f"Bruno {last}", 5, 8.0),
        (f"Ceci {last}", 5, 6.0),
        (f"Dani {last}", 5, 4.0),
        (f"Eze {last}", 5, 2.0),
    ]
    first = next(e for e in city["entries"] if e["name"] == f"Ana {last}")
    assert first["organization_slug"] == villa_maria.liga.organization.slug
    assert first["team_name"] == "Maxikiosco Tato"
    assert first["person_id"] == villa_maria.person_id(0)
    # Enlaza al perfil de carrera por su link propio (E13.2).
    profile = client.get(f"{API}/public/profiles/{first['profile_link']}")
    assert profile.status_code == 200, profile.text
    assert profile.json()["person_id"] == first["person_id"]
    positions = [e["position"] for e in city["entries"]]
    assert positions == list(range(1, len(positions) + 1))

    # La provincia suma Villa Nueva, pero no Rosario (Santa Fe).
    province = ranking(client, "Maxi +40", "province", CORDOBA)
    assert province["zone"]["name"] == "Córdoba"
    assert [name for name, *_ in mine(province, last)] == [
        f"Gabi {last}",
        f"Ana {last}",
        f"Bruno {last}",
        f"Ceci {last}",
        f"Dani {last}",
        f"Eze {last}",
    ] + [f"{n} {last}" for n in ("Hugo", "Iván", "Juan", "Kevin")]
    santa_fe = ranking(client, "Maxi +40", "province", SANTA_FE)
    assert [name for name, *_ in mine(santa_fe, last)] == [
        f"{n} {last}" for n in ("Lucas", "Mati", "Nico", "Omar", "Pablo")
    ]

    # Otra categoría de ranking no tiene a nadie de esta prueba.
    assert mine(ranking(client, "Maxi +45", "city", VILLA_MARIA), last) == []

    # Los selectores: la categoría con sus ciudades y provincias.
    options = client.get(f"{API}/public/rankings/options").json()
    assert options["min_games"] == MIN_GAMES
    found = next(c for c in options["categories"] if c["label"] == "Maxi +40 masculino")
    assert {(z["code"], z["name"]) for z in found["cities"]} >= {
        (VILLA_MARIA, "Villa María"),
        (VILLA_NUEVA, "Villa Nueva"),
        (ROSARIO, "Rosario"),
    }
    assert {z["code"] for z in found["provinces"]} >= {CORDOBA, SANTA_FE}

    # El lugar de cada uno, en su ciudad y su provincia.
    r = client.get(f"{API}/public/rankings/people/{villa_maria.person_id(0)}")
    assert r.status_code == 200, r.text
    places = [
        (p["zone"]["kind"], p["zone"]["name"], p["ranking_category"]["label"])
        for p in r.json()["places"]
    ]
    assert places == [
        ("city", "Villa María", "Maxi +40 masculino"),
        ("province", "Córdoba", "Maxi +40 masculino"),
    ]
    city_place, province_place = r.json()["places"]
    assert city_place["position"] == next(
        e["position"] for e in city["entries"] if e["name"] == f"Ana {last}"
    )
    assert city_place["total"] == len(city["entries"])
    assert province_place["position"] == next(
        e["position"] for e in province["entries"] if e["name"] == f"Ana {last}"
    )
    assert province_place["total"] == len(province["entries"])
    # Fede no llegó al mínimo: no tiene lugar.
    r = client.get(f"{API}/public/rankings/people/{villa_maria.person_id(5)}")
    assert r.json()["places"] == []


def test_demo_organizations_never_count(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    last = tag()
    real = LigaDeZona(
        client, db, adults(*(f"{n} {last}" for n in "ABCDE")), ranking="Maxi +45"
    )
    real.season([1, 1, 1, 1, 1], games=3)
    # Las mismas personas juegan en una de demo de la misma ciudad.
    demo = LigaDeZona(
        client,
        db,
        [(*p[:3], doc) for p, doc in zip(real.players, real.documents, strict=True)],
        ranking="Maxi +45",
    )
    mark_demo(client, superuser_token_headers, demo.liga.organization)
    demo.season([9, 9, 9, 9, 9])
    # Con los de demo llegarían a ocho partidos; sin ellos, tres: nadie aparece.
    assert mine(ranking(client, "Maxi +45", "city", VILLA_MARIA), last) == []
    # Una de demo sola tampoco arma su propio ranking.
    only_demo = LigaDeZona(
        client, db, adults(*(f"Z{n} {last}" for n in "ABCDE")), ranking="Maxi +45"
    )
    mark_demo(client, superuser_token_headers, only_demo.liga.organization)
    only_demo.season([3, 3, 3, 3, 3])
    assert mine(ranking(client, "Maxi +45", "city", VILLA_MARIA), last) == []
    r = client.get(f"{API}/public/rankings/people/{only_demo.person_id(0)}")
    assert r.json()["places"] == []

    # Con dos partidos reales más, aparecen con lo de la real.
    real.play([1, 1, 1, 1, 1], game=3)
    real.play([1, 1, 1, 1, 1], game=4)
    assert mine(ranking(client, "Maxi +45", "city", VILLA_MARIA), last) == [
        (f"{n} {last}", 5, 2.0) for n in "ABCDE"
    ]


def test_what_does_not_count(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    last = tag()
    # Una categoría sin asociar a una categoría de ranking no suma.
    loose = LigaDeZona(
        client, db, adults(*(f"Suelto{n} {last}" for n in "ABCDE")), ranking=None
    )
    loose.season([4, 4, 4, 4, 4])
    # Un partido de hace 13 meses no cuenta: le quedan cuatro.
    old = LigaDeZona(
        client, db, adults(*(f"Viejo{n} {last}" for n in "ABCDE")), ranking="Maxi +50"
    )
    old.season([4, 4, 4, 4, 4], games=4)
    old.play([4, 4, 4, 4, 4], game=4, played_at=datetime.now(UTC) - timedelta(days=396))
    # Un menor juega con mayores: nunca aparece.
    young = LigaDeZona(
        client,
        db,
        [
            ("Chico", last, "2012-01-01", None),
            *adults(*(f"Grande{n} {last}" for n in "ABCD")),
        ],
        ranking="Maxi +50",
    )
    young.season([9, 1, 1, 1, 1])
    # Una organización que no publica estadísticas por jugador no suma.
    hidden = LigaDeZona(
        client, db, adults(*(f"Oculto{n} {last}" for n in "ABCDE")), ranking="Maxi +50"
    )
    hidden.season([4, 4, 4, 4, 4])
    plan = f"sin-estadisticas-{uuid.uuid4().hex[:6]}"
    client.post(
        f"{API}/plans/",
        headers=superuser_token_headers,
        json={"code": plan, "name": "Sin estadísticas", "features": ["public_site"]},
    )
    r = client.patch(
        f"{API}/organizations/{hidden.liga.organization.id}",
        headers=superuser_token_headers,
        json={"plan_code": plan},
    )
    assert r.status_code == 200, r.text
    # Una organización sin ciudad no entra en ninguna zona.
    nowhere = LigaDeZona(
        client, db, adults(*(f"Nadie{n} {last}" for n in "ABCDE")), ranking="Maxi +50"
    )
    nowhere.season([4, 4, 4, 4, 4])
    r = client.patch(
        f"{API}/orgs/{nowhere.liga.organization.slug}",
        headers=nowhere.liga.admin.headers,
        json={"province_code": None, "city_code": None},
    )
    assert r.status_code == 200, r.text

    for category in ("Libre", "Maxi +35", "Maxi +50"):
        assert [
            name
            for name, *_ in mine(ranking(client, category, "province", CORDOBA), last)
        ] == ([f"Grande{n} {last}" for n in "ABCD"] if category == "Maxi +50" else [])
    r = client.get(f"{API}/public/rankings/people/{young.person_id(0)}")
    assert r.json()["places"] == []
    r = client.get(f"{API}/public/rankings/people/{old.person_id(0)}")
    assert r.json()["places"] == []


def test_order_and_tiebreak(client: TestClient, db: Session) -> None:
    """Mismo promedio: más partidos primero; mismos partidos, por apellido (sin
    tildes) y nombre."""
    last = tag()
    liga = LigaDeZona(
        client,
        db,
        [
            ("Ana", f"Zapata {last}", "1980-01-01", None),
            ("Bea", f"Álvarez {last}", "1980-01-01", None),
            ("Ceci", f"Gómez {last}", "1980-01-01", None),
            ("Dora", f"Gómez {last}", "1980-01-01", None),
            ("Eva", f"Bravo {last}", "1980-01-01", None),
            ("Flor", f"Bravo {last}", "1980-01-01", None),
        ],
        ranking="Maxi +55",
        tournaments=2,
    )
    # Todos promedian 6; Eva no juega el partido del segundo torneo (tiene cinco).
    liga.season([3] * 6)
    liga.play([3, 3, 3, 3, None, 3], tournament=1)
    body = ranking(client, "Maxi +55", "city", VILLA_MARIA)
    assert mine(body, last) == [
        (f"Bea Álvarez {last}", 6, 6.0),
        (f"Flor Bravo {last}", 6, 6.0),
        (f"Ceci Gómez {last}", 6, 6.0),
        (f"Dora Gómez {last}", 6, 6.0),
        (f"Ana Zapata {last}", 6, 6.0),
        (f"Eva Bravo {last}", 5, 6.0),
    ]


def test_a_player_in_two_ranking_categories(client: TestClient, db: Session) -> None:
    """Cuenta en cada categoría de ranking con los partidos de esa categoría."""
    last = tag()
    liga = LigaDeZona(
        client,
        db,
        adults(*(f"{n} {last}" for n in "ABCDE")),
        ranking="Maxi +60",
        tournaments=2,
    )
    # El segundo torneo es de otra categoría de la organización, asociada a Maxi +30.
    second = liga.tournaments[1]
    category = liga.liga.ok("get", second["t"])["category"]["id"]
    liga.liga.ok(
        "patch",
        f"categories/{category}",
        {"ranking_category_id": ranking_category_id(client, "Maxi +30")},
    )
    liga.season([2, 2, 2, 2, 2])
    liga.season([7, 7, 7, 7, 7], tournament=1)
    assert mine(ranking(client, "Maxi +60", "city", VILLA_MARIA), last)[0] == (
        f"A {last}",
        5,
        4.0,
    )
    assert mine(ranking(client, "Maxi +30", "city", VILLA_MARIA), last)[0] == (
        f"A {last}",
        5,
        14.0,
    )
    places = client.get(f"{API}/public/rankings/people/{liga.person_id(0)}").json()
    assert [
        (p["ranking_category"]["name"], p["zone"]["kind"]) for p in places["places"]
    ] == [
        ("Maxi +30", "city"),
        ("Maxi +30", "province"),
        ("Maxi +60", "city"),
        ("Maxi +60", "province"),
    ]


def test_errors(client: TestClient) -> None:
    r = client.get(
        f"{API}/public/rankings",
        params={"ranking_category_id": str(uuid.uuid4()), "zone": "city", "code": "1"},
    )
    assert r.status_code == 404
    assert ranking(client, "Libre", "city", "no-existe", status=404)["detail"] == (
        "Esa zona no existe"
    )
    assert ranking(client, "Libre", "province", "99", status=404)
    assert ranking(client, "Libre", "barrio", "14", status=422)
    # Una zona válida sin organizaciones: vacía, con su nombre.
    empty = ranking(client, "Libre", "city", "82084270")
    assert empty["zone"]["name"] == "Rosario"
    r = client.get(f"{API}/public/rankings/people/{uuid.uuid4()}")
    assert r.status_code == 404
