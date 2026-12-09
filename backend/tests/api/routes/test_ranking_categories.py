"""El catálogo de categorías de ranking y su asociación desde cada categoría (E13.1,
ADR 0014)."""

from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import OrgRole
from tests.utils.organization import Member, create_member, create_organization
from tests.utils.utils import random_lower_string

API = settings.API_V1_STR
CATALOG = f"{API}/ranking-categories"


def catalog(client: TestClient) -> list[dict[str, Any]]:
    r = client.get(CATALOG)
    assert r.status_code == 200
    data: list[dict[str, Any]] = r.json()["data"]
    return data


def ranking_id(client: TestClient, gender: str, name: str) -> str:
    return next(
        item["id"]
        for item in catalog(client)
        if item["gender"] == gender and item["name"] == name
    )


def test_initial_catalog_from_the_migration(client: TestClient) -> None:
    """La migración carga el catálogo; se lee sin iniciar sesión, por rama y edad."""
    initial = [
        (item["gender"], item["name"], item["min_age"])
        for item in catalog(client)
        if not item["name"].startswith("Prueba")
    ]
    assert initial == [
        ("male", "Libre", None),
        ("male", "Maxi +30", 30),
        ("male", "Maxi +35", 35),
        ("male", "Maxi +40", 40),
        ("male", "Maxi +45", 45),
        ("male", "Maxi +50", 50),
        ("male", "Maxi +55", 55),
        ("male", "Maxi +60", 60),
        ("female", "Libre", None),
        ("female", "Maxi +30", 30),
        ("female", "Maxi +35", 35),
        ("female", "Maxi +40", 40),
    ]


def test_platform_admin_adds_and_edits(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    name = f"Prueba {random_lower_string()[:8]}"
    r = client.post(
        CATALOG,
        headers=superuser_token_headers,
        json={"name": f"  {name} ", "gender": "female", "min_age": 45},
    )
    assert r.status_code == 200, r.text
    created = r.json()
    assert (created["name"], created["gender"], created["min_age"]) == (
        name,
        "female",
        45,
    )
    assert created["id"] in {item["id"] for item in catalog(client)}

    # El mismo nombre en la misma rama, no; en la otra, sí.
    r = client.post(
        CATALOG,
        headers=superuser_token_headers,
        json={"name": name.upper(), "gender": "female"},
    )
    assert r.status_code == 409
    r = client.post(
        CATALOG, headers=superuser_token_headers, json={"name": name, "gender": "male"}
    )
    assert r.status_code == 200
    other_id = r.json()["id"]

    r = client.patch(
        f"{CATALOG}/{created['id']}",
        headers=superuser_token_headers,
        json={"min_age": None, "name": None},
    )
    assert r.status_code == 200
    assert (r.json()["name"], r.json()["min_age"]) == (name, None)

    # Pasarla a la rama de la otra con el mismo nombre choca.
    r = client.patch(
        f"{CATALOG}/{other_id}",
        headers=superuser_token_headers,
        json={"gender": "female"},
    )
    assert r.status_code == 409

    r = client.patch(
        f"{CATALOG}/{created['id']}",
        headers=superuser_token_headers,
        json={"name": f"{name} bis", "gender": "male"},
    )
    assert r.status_code == 200
    assert r.json()["gender"] == "male"

    r = client.patch(
        f"{CATALOG}/00000000-0000-0000-0000-000000000000",
        headers=superuser_token_headers,
        json={"name": "X"},
    )
    assert r.status_code == 404


def test_mixed_ranking_categories_are_rejected(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    r = client.post(
        CATALOG,
        headers=superuser_token_headers,
        json={"name": "Prueba mixta", "gender": "mixed"},
    )
    assert r.status_code == 422
    assert "las mixtas no rankean" in r.json()["detail"][0]["msg"]
    libre = ranking_id(client, "male", "Libre")
    r = client.patch(
        f"{CATALOG}/{libre}", headers=superuser_token_headers, json={"gender": "mixed"}
    )
    assert r.status_code == 422


def test_only_platform_admin_manages_the_catalog(
    client: TestClient, db: Session
) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    libre = ranking_id(client, "male", "Libre")
    body = {"name": "Prueba de admin", "gender": "male"}
    assert client.post(CATALOG, headers=admin.headers, json=body).status_code == 403
    assert client.post(CATALOG, json=body).status_code == 401
    r = client.patch(f"{CATALOG}/{libre}", headers=admin.headers, json=body)
    assert r.status_code == 403


# --- La asociación desde las categorías de cada organización ---------------------------


def categories_url(slug: str, category_id: str = "") -> str:
    path = f"{API}/orgs/{slug}/categories"
    return f"{path}/{category_id}" if category_id else path


def create_category(
    client: TestClient, slug: str, member_headers: dict[str, str], **body: Any
) -> Any:
    return client.post(
        categories_url(slug),
        headers=member_headers,
        json={"name": random_lower_string()[:10], "gender": "male", **body},
    )


def test_org_admin_associates_a_category(client: TestClient, db: Session) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    maxi_35 = ranking_id(client, "male", "Maxi +35")
    libre = ranking_id(client, "male", "Libre")

    r = create_category(
        client, organization.slug, admin.headers, ranking_category_id=maxi_35
    )
    assert r.status_code == 200, r.text
    category = r.json()
    assert category["ranking_category_id"] == maxi_35

    # Sin asociar por defecto.
    r = create_category(client, organization.slug, admin.headers)
    assert r.json()["ranking_category_id"] is None

    url = categories_url(organization.slug, category["id"])
    r = client.patch(url, headers=admin.headers, json={"ranking_category_id": libre})
    assert r.json()["ranking_category_id"] == libre
    # Lo que no se manda no cambia.
    r = client.patch(url, headers=admin.headers, json={"name": "Masters"})
    assert r.json()["ranking_category_id"] == libre
    r = client.get(url, headers=admin.headers)
    assert r.json()["ranking_category_id"] == libre
    # En null, queda fuera del ranking.
    r = client.patch(url, headers=admin.headers, json={"ranking_category_id": None})
    assert r.status_code == 200
    assert r.json()["ranking_category_id"] is None


def test_association_follows_the_gender(client: TestClient, db: Session) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    male_libre = ranking_id(client, "male", "Libre")
    female_libre = ranking_id(client, "female", "Libre")

    r = create_category(
        client,
        organization.slug,
        admin.headers,
        gender="female",
        ranking_category_id=male_libre,
    )
    assert r.status_code == 422
    assert r.json()["detail"] == (
        "Una categoría femenina solo se asocia a una categoría de ranking femenina"
    )
    r = create_category(
        client,
        organization.slug,
        admin.headers,
        gender="mixed",
        ranking_category_id=male_libre,
    )
    assert r.status_code == 422
    assert "mixtas no entran en el ranking" in r.json()["detail"]
    r = create_category(
        client,
        organization.slug,
        admin.headers,
        ranking_category_id="00000000-0000-0000-0000-000000000000",
    )
    assert r.status_code == 422

    # Cambiar la rama también se valida contra la asociación que tiene.
    r = create_category(
        client, organization.slug, admin.headers, ranking_category_id=male_libre
    )
    url = categories_url(organization.slug, r.json()["id"])
    r = client.patch(url, headers=admin.headers, json={"gender": "mixed"})
    assert r.status_code == 422
    r = client.patch(
        url,
        headers=admin.headers,
        json={"gender": "female", "ranking_category_id": female_libre},
    )
    assert r.status_code == 200
    r = client.patch(
        url,
        headers=admin.headers,
        json={"gender": "mixed", "ranking_category_id": None},
    )
    assert r.status_code == 200
    assert r.json()["ranking_category_id"] is None


def test_platform_admin_associates_and_gender_change_is_blocked(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    """El administrador de la plataforma también asocia; una categoría de ranking con
    categorías asociadas no cambia de rama."""
    organization = create_organization(db)
    r = client.post(
        CATALOG,
        headers=superuser_token_headers,
        json={"name": f"Prueba {random_lower_string()[:8]}", "gender": "male"},
    )
    ranking = r.json()
    r = create_category(
        client,
        organization.slug,
        superuser_token_headers,
        ranking_category_id=ranking["id"],
    )
    assert r.status_code == 200, r.text
    r = client.patch(
        f"{CATALOG}/{ranking['id']}",
        headers=superuser_token_headers,
        json={"gender": "female"},
    )
    assert r.status_code == 409
    r = client.patch(
        f"{CATALOG}/{ranking['id']}",
        headers=superuser_token_headers,
        json={"min_age": 70},
    )
    assert r.status_code == 200


def test_cross_organization_association(client: TestClient, db: Session) -> None:
    """El administrador de A no asocia las categorías de B."""
    org_a = create_organization(db)
    org_b = create_organization(db)
    admin_a = create_member(db, client, org_a, OrgRole.ORG_ADMIN)
    admin_b: Member = create_member(db, client, org_b, OrgRole.ORG_ADMIN)
    libre = ranking_id(client, "male", "Libre")
    category_b = create_category(client, org_b.slug, admin_b.headers).json()
    body = {"ranking_category_id": libre}

    for slug in (org_b.slug, org_a.slug):
        r = client.patch(
            categories_url(slug, category_b["id"]), headers=admin_a.headers, json=body
        )
        assert r.status_code == 404, slug
    r = client.get(
        categories_url(org_b.slug, category_b["id"]), headers=admin_b.headers
    )
    assert r.json()["ranking_category_id"] is None

    # Un miembro que no administra tampoco.
    coach_b = create_member(db, client, org_b, OrgRole.COACH)
    r = client.patch(
        categories_url(org_b.slug, category_b["id"]),
        headers=coach_b.headers,
        json=body,
    )
    assert r.status_code == 403
