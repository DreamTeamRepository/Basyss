"""Sedes de una organización."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import OrgRole
from tests.utils.organization import create_member, create_organization

API = settings.API_V1_STR


def venue_data(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "name": "Sociedad Sportiva Devoto (SSD)",
        "address": "Belgrano 123",
        "city": "Devoto",
        "province": "Córdoba",
    }
    data.update(overrides)
    return data


@pytest.fixture
def org_admin(client: TestClient, db: Session) -> tuple[str, dict[str, str]]:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    return organization.slug, admin.headers


def create(client: TestClient, slug: str, headers: dict[str, str], **kw: Any) -> Any:
    r = client.post(f"{API}/orgs/{slug}/venues", headers=headers, json=venue_data(**kw))
    assert r.status_code == 200, r.text
    return r.json()


# --- Alta, lectura y validaciones ------------------------------------------------------


def test_create_and_list_venues(
    client: TestClient, org_admin: tuple[str, dict[str, str]]
) -> None:
    slug, headers = org_admin
    body = create(
        client,
        slug,
        headers,
        name="  Sociedad   Sportiva Devoto (SSD) ",
        maps_url="https://maps.app.goo.gl/ejemplo",
    )
    assert body["name"] == "Sociedad Sportiva Devoto (SSD)"
    assert body["city"] == "Devoto"
    assert body["province"] == "Córdoba"
    assert body["maps_url"] == "https://maps.app.goo.gl/ejemplo"
    create(client, slug, headers, name="Club Atlético Alicia", city="Alicia")

    r = client.get(f"{API}/orgs/{slug}/venues", headers=headers)
    assert r.status_code == 200
    listed = r.json()
    assert listed["count"] == 2
    # Ordenadas por nombre.
    assert [venue["name"] for venue in listed["data"]] == [
        "Club Atlético Alicia",
        "Sociedad Sportiva Devoto (SSD)",
    ]

    r = client.get(f"{API}/orgs/{slug}/venues/{body['id']}", headers=headers)
    assert r.status_code == 200
    assert r.json()["address"] == "Belgrano 123"


def test_maps_url_is_optional(
    client: TestClient, org_admin: tuple[str, dict[str, str]]
) -> None:
    slug, headers = org_admin
    body = create(client, slug, headers, maps_url="   ")
    assert body["maps_url"] is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": ""},
        {"name": "   "},
        {"name": None},
        {"address": ""},
        {"city": "  "},
        {"province": ""},
        {"name": "x" * 101},
        {"maps_url": "maps.google.com/algo"},
        {"maps_url": "javascript:alert(1)"},
    ],
)
def test_venue_validations(
    client: TestClient,
    org_admin: tuple[str, dict[str, str]],
    overrides: dict[str, Any],
) -> None:
    slug, headers = org_admin
    r = client.post(
        f"{API}/orgs/{slug}/venues", headers=headers, json=venue_data(**overrides)
    )
    assert r.status_code == 422


def test_name_is_unique_in_the_organization(
    client: TestClient, db: Session, org_admin: tuple[str, dict[str, str]]
) -> None:
    slug, headers = org_admin
    create(client, slug, headers)

    # El mismo nombre, con otras mayúsculas, choca.
    r = client.post(
        f"{API}/orgs/{slug}/venues",
        headers=headers,
        json=venue_data(name="sociedad sportiva devoto (ssd)"),
    )
    assert r.status_code == 409
    assert r.json()["detail"] == "Ya hay una sede con ese nombre en la organización"

    # Otra organización puede tener una sede con el mismo nombre.
    other = create_organization(db)
    other_admin = create_member(db, client, other, OrgRole.ORG_ADMIN)
    create(client, other.slug, other_admin.headers)


# --- Edición y borrado -----------------------------------------------------------------


def test_update_venue(
    client: TestClient, org_admin: tuple[str, dict[str, str]]
) -> None:
    slug, headers = org_admin
    body = create(client, slug, headers, maps_url="https://maps.app.goo.gl/ejemplo")
    url = f"{API}/orgs/{slug}/venues/{body['id']}"

    r = client.patch(url, headers=headers, json={"address": "Belgrano 456"})
    assert r.status_code == 200
    updated = r.json()
    assert updated["address"] == "Belgrano 456"
    assert updated["name"] == body["name"]
    assert updated["maps_url"] == "https://maps.app.goo.gl/ejemplo"

    # Cambiar solo las mayúsculas de su propio nombre no es un conflicto.
    r = client.patch(url, headers=headers, json={"name": "SOCIEDAD SPORTIVA DEVOTO"})
    assert r.status_code == 200
    assert r.json()["name"] == "SOCIEDAD SPORTIVA DEVOTO"

    # null en el link lo borra; en un obligatorio, no cambia nada.
    r = client.patch(url, headers=headers, json={"maps_url": None, "city": None})
    assert r.status_code == 200
    assert r.json()["maps_url"] is None
    assert r.json()["city"] == "Devoto"

    r = client.patch(url, headers=headers, json={"city": "  "})
    assert r.status_code == 422


def test_update_to_a_taken_name(
    client: TestClient, org_admin: tuple[str, dict[str, str]]
) -> None:
    slug, headers = org_admin
    create(client, slug, headers)
    other = create(client, slug, headers, name="Club Atlético Alicia")
    r = client.patch(
        f"{API}/orgs/{slug}/venues/{other['id']}",
        headers=headers,
        json={"name": "Sociedad Sportiva Devoto (SSD)"},
    )
    assert r.status_code == 409


def test_delete_venue(
    client: TestClient, org_admin: tuple[str, dict[str, str]]
) -> None:
    slug, headers = org_admin
    body = create(client, slug, headers)
    url = f"{API}/orgs/{slug}/venues/{body['id']}"

    r = client.delete(url, headers=headers)
    assert r.status_code == 200
    assert r.json()["message"] == "Sede borrada"
    assert client.get(url, headers=headers).status_code == 404
    assert client.delete(url, headers=headers).status_code == 404
    # El nombre queda libre.
    create(client, slug, headers)


# --- Permisos y acceso cruzado ---------------------------------------------------------


@pytest.mark.parametrize(
    "role",
    [
        OrgRole.SCOREKEEPER,
        OrgRole.DELEGATE,
        OrgRole.COACH,
        OrgRole.REFEREE,
        OrgRole.PLAYER,
    ],
)
def test_members_read_but_only_the_admin_writes(
    client: TestClient, db: Session, role: OrgRole
) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    member = create_member(db, client, organization, role)
    venue = create(client, organization.slug, admin.headers)
    base = f"{API}/orgs/{organization.slug}/venues"

    r = client.get(base, headers=member.headers)
    assert r.status_code == 200
    assert r.json()["count"] == 1
    r = client.get(f"{base}/{venue['id']}", headers=member.headers)
    assert r.status_code == 200

    for method, path, json in [
        ("post", base, venue_data(name="Otra sede")),
        ("patch", f"{base}/{venue['id']}", {"name": "Otro nombre"}),
        ("delete", f"{base}/{venue['id']}", None),
    ]:
        kwargs: dict[str, Any] = {"headers": member.headers}
        if json is not None:
            kwargs["json"] = json
        r = getattr(client, method)(path, **kwargs)
        assert r.status_code == 403, (method, path)
        assert r.json()["detail"] == "No tenés permisos para esta acción"


def test_platform_admin_manages_any_organization(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    organization = create_organization(db)
    body = create(client, organization.slug, superuser_token_headers)
    r = client.delete(
        f"{API}/orgs/{organization.slug}/venues/{body['id']}",
        headers=superuser_token_headers,
    )
    assert r.status_code == 200


def test_cross_organization_venue_is_not_found(client: TestClient, db: Session) -> None:
    org_a = create_organization(db)
    org_b = create_organization(db)
    admin_a = create_member(db, client, org_a, OrgRole.ORG_ADMIN)
    admin_b = create_member(db, client, org_b, OrgRole.ORG_ADMIN)
    in_b = create(client, org_b.slug, admin_b.headers)
    venue_id = in_b["id"]

    # Con el id de una sede de B, por la ruta de A: no existe.
    for method, json in [
        ("get", None),
        ("patch", {"name": "Robada"}),
        ("delete", None),
    ]:
        kwargs: dict[str, Any] = {"headers": admin_a.headers}
        if json is not None:
            kwargs["json"] = json
        r = getattr(client, method)(
            f"{API}/orgs/{org_a.slug}/venues/{venue_id}", **kwargs
        )
        assert r.status_code == 404, method

    # Por la ruta de B, sin ser miembro: la organización no existe.
    for method, json in [
        ("get", None),
        ("post", venue_data(name="Intrusa")),
    ]:
        kwargs = {"headers": admin_a.headers}
        if json is not None:
            kwargs["json"] = json
        r = getattr(client, method)(f"{API}/orgs/{org_b.slug}/venues", **kwargs)
        assert r.status_code == 404, method
    r = client.patch(
        f"{API}/orgs/{org_b.slug}/venues/{venue_id}",
        headers=admin_a.headers,
        json={"name": "Robada"},
    )
    assert r.status_code == 404

    # A no ve nada de B, y la sede de B sigue intacta.
    r = client.get(f"{API}/orgs/{org_a.slug}/venues", headers=admin_a.headers)
    assert r.json() == {"data": [], "count": 0}
    r = client.get(
        f"{API}/orgs/{org_b.slug}/venues/{venue_id}", headers=admin_b.headers
    )
    assert r.status_code == 200
    assert r.json()["name"] == in_b["name"]
