"""La ciudad y la provincia de la organización (E13.1, ADR 0014)."""

from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import OrgRole
from tests.utils.organization import create_member, create_organization, random_slug

API = settings.API_V1_STR
CORDOBA = "14"
VILLA_MARIA = "14042170"
ROSARIO = "82084270"
SANTA_FE = "82"

IN_VILLA_MARIA = {
    "city_code": VILLA_MARIA,
    "city_name": "Villa María",
    "province_code": CORDOBA,
    "province_name": "Córdoba",
}
NO_CITY = {
    "city_code": None,
    "city_name": None,
    "province_code": None,
    "province_name": None,
}


def city(body: dict[str, Any]) -> dict[str, Any]:
    return {key: body[key] for key in IN_VILLA_MARIA}


def test_existing_organizations_have_no_city(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    organization = create_organization(db)
    r = client.get(f"{API}/orgs/{organization.slug}", headers=superuser_token_headers)
    assert r.status_code == 200
    assert city(r.json()) == NO_CITY
    r = client.get(f"{API}/public/orgs/{organization.slug}")
    assert city(r.json()) == NO_CITY


def test_platform_admin_creates_with_city(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    slug = random_slug()
    r = client.post(
        f"{API}/organizations/",
        headers=superuser_token_headers,
        json={
            "name": "Liga de Villa María",
            "slug": slug,
            "province_code": CORDOBA,
            "city_code": VILLA_MARIA,
            # Los nombres los pone el servidor: lo que mande el navegador no cuenta.
            "city_name": "Otra",
        },
    )
    assert r.status_code == 200, r.text
    assert city(r.json()) == IN_VILLA_MARIA

    # Se ve en el inicio público de la organización.
    r = client.get(f"{API}/public/orgs/{slug}")
    assert r.status_code == 200
    assert city(r.json()) == IN_VILLA_MARIA


def test_city_is_validated_against_georef(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    cases = [
        (
            {"province_code": SANTA_FE, "city_code": VILLA_MARIA},
            "Villa María no es de Santa Fe",
        ),
        (
            {"province_code": CORDOBA, "city_code": "14999999"},
            "Esa ciudad no está en el listado de Georef",
        ),
        ({"province_code": "99", "city_code": VILLA_MARIA}, "Esa provincia no existe"),
        ({"province_code": CORDOBA}, "Elegí la ciudad"),
        ({"city_code": VILLA_MARIA}, "Elegí la provincia de la ciudad"),
    ]
    for body, detail in cases:
        r = client.post(
            f"{API}/organizations/",
            headers=superuser_token_headers,
            json={"name": "Liga", "slug": random_slug(), **body},
        )
        assert r.status_code == 422, body
        assert r.json()["detail"] == detail


def test_platform_admin_changes_and_clears_city(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    organization = create_organization(db)
    path = f"{API}/organizations/{organization.id}"
    r = client.patch(
        path,
        headers=superuser_token_headers,
        json={"province_code": SANTA_FE, "city_code": ROSARIO},
    )
    assert r.status_code == 200, r.text
    assert r.json()["city_name"] == "Rosario"
    assert r.json()["province_name"] == "Santa Fe"

    # Lo que no se manda no cambia.
    r = client.patch(path, headers=superuser_token_headers, json={"name": "Otra"})
    assert r.json()["city_code"] == ROSARIO

    r = client.patch(
        path,
        headers=superuser_token_headers,
        json={"province_code": None, "city_code": None},
    )
    assert r.status_code == 200
    assert city(r.json()) == NO_CITY


def test_org_admin_sets_city(client: TestClient, db: Session) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    r = client.patch(
        f"{API}/orgs/{organization.slug}",
        headers=admin.headers,
        json={"province_code": CORDOBA, "city_code": VILLA_MARIA},
    )
    assert r.status_code == 200, r.text
    assert city(r.json()) == IN_VILLA_MARIA
    r = client.get(f"{API}/orgs/{organization.slug}", headers=admin.headers)
    assert city(r.json()) == IN_VILLA_MARIA

    r = client.patch(
        f"{API}/orgs/{organization.slug}",
        headers=admin.headers,
        json={"province_code": SANTA_FE, "city_code": VILLA_MARIA},
    )
    assert r.status_code == 422


def test_only_the_org_admin_changes_the_city(client: TestClient, db: Session) -> None:
    """Ni el administrador de otra organización (acceso cruzado) ni otro rol."""
    org_a = create_organization(db)
    org_b = create_organization(db)
    admin_a = create_member(db, client, org_a, OrgRole.ORG_ADMIN)
    delegate_b = create_member(db, client, org_b, OrgRole.DELEGATE)
    body = {"province_code": CORDOBA, "city_code": VILLA_MARIA}

    r = client.patch(f"{API}/orgs/{org_b.slug}", headers=admin_a.headers, json=body)
    assert r.status_code == 404
    assert r.json()["detail"] == "Organización no encontrada"
    r = client.patch(
        f"{API}/organizations/{org_b.id}", headers=admin_a.headers, json=body
    )
    assert r.status_code == 403
    r = client.patch(f"{API}/orgs/{org_b.slug}", headers=delegate_b.headers, json=body)
    assert r.status_code == 403

    db.refresh(org_b)
    assert org_b.city_code is None
