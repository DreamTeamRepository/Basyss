"""Funciones según el plan (E10.5): el administrador de la plataforma define qué incluye
cada plan, y una organización sin la función recibe el error correspondiente."""

import random
import string

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import Feature
from tests.utils.liga import Liga

API = settings.API_V1_STR


def code() -> str:
    return "plan-" + "".join(random.choices(string.ascii_lowercase, k=8))


def test_platform_admin_defines_plans(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    new = code()
    r = client.post(
        f"{API}/plans/",
        headers=superuser_token_headers,
        json={
            "code": new,
            "name": "Básico",
            "features": ["public_site", "public_site"],
        },
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"code": new, "name": "Básico", "features": ["public_site"]}
    r = client.post(
        f"{API}/plans/",
        headers=superuser_token_headers,
        json={"code": new, "name": "Otro"},
    )
    assert r.status_code == 409

    r = client.patch(
        f"{API}/plans/{new}",
        headers=superuser_token_headers,
        json={"features": ["player_stats", "live"]},
    )
    assert r.status_code == 200
    assert r.json()["features"] == ["live", "player_stats"]
    assert r.json()["name"] == "Básico"

    r = client.get(f"{API}/plans/", headers=superuser_token_headers)
    plans = {p["code"]: p for p in r.json()["data"]}
    assert set(plans["gratis"]["features"]) == {f.value for f in Feature}
    assert plans[new]["features"] == ["live", "player_stats"]

    r = client.patch(
        f"{API}/plans/no-existe", headers=superuser_token_headers, json={"name": "X"}
    )
    assert r.status_code == 404


def test_only_the_platform_admin_manages_plans(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    assert (
        client.get(f"{API}/plans/", headers=normal_user_token_headers).status_code
        == 403
    )
    r = client.post(
        f"{API}/plans/",
        headers=normal_user_token_headers,
        json={"code": code(), "name": "Pirata", "features": list(Feature)},
    )
    assert r.status_code == 403


def test_organization_without_the_feature(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    liga = Liga(client, db)
    stats = f"tournaments/{liga.tournament}/stats"
    leaders = f"tournaments/{liga.tournament}/leaders"
    liga.ok("get", stats)
    liga.ok("get", leaders)

    # Un plan sin estadísticas por jugador: la organización ya no las ve.
    basic = code()
    client.post(
        f"{API}/plans/",
        headers=superuser_token_headers,
        json={"code": basic, "name": "Sin estadísticas", "features": ["public_site"]},
    )
    r = client.patch(
        f"{API}/organizations/{liga.organization.id}",
        headers=superuser_token_headers,
        json={"plan_code": basic},
    )
    assert r.status_code == 200 and r.json()["plan"]["code"] == basic
    for path in (stats, leaders):
        r = liga.call("get", path)
        assert r.status_code == 403
        assert r.json()["detail"] == "El plan de la organización no incluye esto"

    # Sumarle la función al plan la habilita para todas sus organizaciones.
    client.patch(
        f"{API}/plans/{basic}",
        headers=superuser_token_headers,
        json={"features": ["public_site", "player_stats"]},
    )
    liga.ok("get", stats)
