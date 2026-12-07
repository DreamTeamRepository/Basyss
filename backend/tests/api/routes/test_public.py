"""Páginas públicas (E4.6 y E6.6): sin iniciar sesión, solo datos públicos, solo si el
plan las incluye y sin acceso cruzado entre organizaciones."""

import json
import random
import string

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import Organization, Plan
from tests.api.routes.test_standings import Tabla

API = settings.API_V1_STR


@pytest.fixture
def tabla(client: TestClient, db: Session) -> Tabla:
    tabla = Tabla(client, db)
    tabla.result(tabla.games[0], {"home_score": 70, "away_score": 61})
    return tabla


def public(client: TestClient, slug: str, path: str = "") -> tuple[int, object]:
    r = client.get(f"{API}/public/orgs/{slug}{path}")
    return r.status_code, r.json()


def test_public_pages_without_login(client: TestClient, tabla: Tabla) -> None:
    liga = tabla.liga
    slug = liga.organization.slug
    status, org = public(client, slug)
    assert status == 200 and isinstance(org, dict)
    assert org["name"] == liga.organization.name and org["player_stats"] is True
    assert org["is_demo"] is False
    assert [t["id"] for t in org["tournaments"]] == [liga.tournament]

    status, detail = public(client, slug, f"/tournaments/{liga.tournament}")
    assert status == 200 and isinstance(detail, dict)
    assert [g["id"] for g in detail["groups"]] == [tabla.group["id"]]
    played = next(g for g in detail["games"] if g["id"] == tabla.games[0]["id"])
    assert (played["home_score"], played["away_score"]) == (70, 61)
    assert played["status"] == "final"
    # Sin datos privados: ni usuarios, ni documentos, ni el planillero.
    text = json.dumps(detail)
    for private in ("document", "birth", "email", "scorekeeper", "user_id", "@"):
        assert private not in text

    group = tabla.group["id"]
    status, standings = public(
        client, slug, f"/tournaments/{liga.tournament}/groups/{group}/standings"
    )
    assert status == 200 and isinstance(standings, dict)
    assert sum(r["played"] for r in standings["rows"]) == 2
    # Para la placa de la tabla (E11.7): las zonas y la fecha (a medias: ninguna).
    assert standings["zones"] == [] and standings["last_round"] is None

    game = tabla.games[0]["id"]
    status, one = public(client, slug, f"/tournaments/{liga.tournament}/games/{game}")
    assert status == 200 and isinstance(one, dict) and one["home_score"] == 70
    status, _ = public(
        client, slug, f"/tournaments/{liga.tournament}/games/{game}/box-score"
    )
    assert status == 200
    status, _ = public(client, slug, f"/tournaments/{liga.tournament}/leaders")
    assert status == 200


def test_public_byes(client: TestClient, tabla: Tabla) -> None:
    """La fecha libre de cada fecha (E11.9), para el fixture público y la placa de la
    previa: con siete equipos, uno por fecha y cada equipo una vez."""
    liga = tabla.liga
    status, detail = public(
        client, liga.organization.slug, f"/tournaments/{liga.tournament}"
    )
    assert status == 200 and isinstance(detail, dict)
    byes = detail["byes"]
    group = tabla.group["id"]
    expected = [
        (group, r["name"], bye["label"])
        for r in tabla.fixture["rounds"]
        for bye in r["byes"]
    ]
    assert [(b["group_id"], b["round_name"], b["label"]) for b in byes] == expected
    assert len(byes) == 7 and byes[0]["round_name"] == "Fecha 1"
    assert byes[0]["label"] == "Maxikiosco Tato"
    assert len({b["label"] for b in byes}) == 7


def test_not_public(client: TestClient, db: Session, tabla: Tabla) -> None:
    liga = tabla.liga
    slug = liga.organization.slug
    assert public(client, "no-existe")[0] == 404

    # Un plan con páginas públicas pero sin estadísticas por jugador.
    plan = Plan(
        code="publico-" + "".join(random.choices(string.ascii_lowercase, k=8)),
        name="Público",
        features=["public_site"],
    )
    db.add(plan)
    db.commit()
    organization = db.get(Organization, liga.organization.id)
    assert organization
    organization.plan_id = plan.id
    db.add(organization)
    db.commit()
    assert public(client, slug)[1]["player_stats"] is False  # type: ignore[index]
    game = tabla.games[0]["id"]
    t = f"/tournaments/{liga.tournament}"
    assert public(client, slug, f"{t}/games/{game}/box-score")[0] == 404
    assert public(client, slug, f"{t}/leaders")[0] == 404
    assert public(client, slug, t)[0] == 200

    # Sin páginas públicas en el plan, la organización no existe.
    plan.features = []
    db.add(plan)
    db.commit()
    assert public(client, slug)[0] == 404

    # Desactivada, tampoco.
    plan.features = ["public_site"]
    organization.is_active = False
    db.add_all([plan, organization])
    db.commit()
    assert public(client, slug)[0] == 404


def test_cross_organization(client: TestClient, db: Session, tabla: Tabla) -> None:
    other = Tabla(client, db)
    t = f"/tournaments/{tabla.liga.tournament}"
    slug = other.liga.organization.slug
    assert public(client, slug, t)[0] == 404
    group = tabla.group["id"]
    assert public(client, slug, f"{t}/groups/{group}/standings")[0] == 404
    game = tabla.games[0]["id"]
    assert public(client, slug, f"{t}/games/{game}")[0] == 404
    assert public(client, slug, f"{t}/games/{game}/box-score")[0] == 404
    assert public(client, slug, f"{t}/leaders")[0] == 404


def test_demo_organization(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
    tabla: Tabla,
) -> None:
    """Organización de demo (E11.1): la respuesta pública lo dice, para que las páginas
    muestren "Datos de ejemplo"; marcar una no cambia a las demás."""
    other = Tabla(client, db)
    demo = tabla.liga.organization
    r = client.patch(
        f"{API}/organizations/{demo.id}",
        headers=superuser_token_headers,
        json={"is_demo": True},
    )
    assert r.status_code == 200, r.text
    status, org = public(client, demo.slug)
    assert status == 200 and isinstance(org, dict) and org["is_demo"] is True
    status, org = public(client, other.liga.organization.slug)
    assert status == 200 and isinstance(org, dict) and org["is_demo"] is False
