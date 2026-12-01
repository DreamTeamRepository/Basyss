"""Temporadas y categorías de una organización (ADR 0008)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import Organization, OrgRole
from tests.utils.organization import Member, create_member, create_organization

API = settings.API_V1_STR

SEASONS = "seasons"
CATEGORIES = "categories"
RESOURCES = [SEASONS, CATEGORIES]

# Un alta válida de cada recurso.
VALID: dict[str, dict[str, Any]] = {
    SEASONS: {"name": "2027", "starts_on": "2027-03-01", "ends_on": "2027-11-30"},
    CATEGORIES: {"name": "U13 femenino", "gender": "female", "max_age": 13},
}
# Lo que se puede cambiar de cada uno.
CHANGE: dict[str, dict[str, Any]] = {
    SEASONS: {"name": "2028"},
    CATEGORIES: {"name": "U15 femenino", "max_age": 15},
}


@pytest.fixture
def organization(db: Session) -> Organization:
    return create_organization(db)


@pytest.fixture
def admin(client: TestClient, db: Session, organization: Organization) -> Member:
    return create_member(db, client, organization, OrgRole.ORG_ADMIN)


def url(organization: Organization, resource: str, item_id: str = "") -> str:
    path = f"{API}/orgs/{organization.slug}/{resource}"
    return f"{path}/{item_id}" if item_id else path


def create(
    client: TestClient,
    organization: Organization,
    member: Member,
    resource: str,
    **overrides: Any,
) -> dict[str, Any]:
    r = client.post(
        url(organization, resource),
        headers=member.headers,
        json={**VALID[resource], **overrides},
    )
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


# --- Alta, lectura, edición y borrado --------------------------------------------------


@pytest.mark.parametrize("resource", RESOURCES)
def test_crud(
    client: TestClient, organization: Organization, admin: Member, resource: str
) -> None:
    created = create(client, organization, admin, resource)
    for key, value in VALID[resource].items():
        assert created[key] == value

    r = client.get(url(organization, resource), headers=admin.headers)
    assert r.status_code == 200
    assert r.json()["count"] == 1
    assert r.json()["data"][0]["id"] == created["id"]

    r = client.get(url(organization, resource, created["id"]), headers=admin.headers)
    assert r.status_code == 200
    assert r.json() == created

    r = client.patch(
        url(organization, resource, created["id"]),
        headers=admin.headers,
        json=CHANGE[resource],
    )
    assert r.status_code == 200, r.text
    assert r.json() == {**created, **CHANGE[resource]}

    r = client.delete(url(organization, resource, created["id"]), headers=admin.headers)
    assert r.status_code == 200
    r = client.get(url(organization, resource, created["id"]), headers=admin.headers)
    assert r.status_code == 404
    r = client.get(url(organization, resource), headers=admin.headers)
    assert r.json()["count"] == 0


def test_season_without_dates_and_clearing_them(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    season = create(client, organization, admin, SEASONS, starts_on=None, ends_on=None)
    assert season["starts_on"] is None
    assert season["ends_on"] is None

    season = create(client, organization, admin, SEASONS, name="2026")
    r = client.patch(
        url(organization, SEASONS, season["id"]),
        headers=admin.headers,
        json={"starts_on": None, "name": None},
    )
    assert r.status_code == 200
    # Un null en el nombre no lo borra; en una fecha, sí.
    assert r.json()["name"] == "2026"
    assert r.json()["starts_on"] is None
    assert r.json()["ends_on"] == "2027-11-30"


def test_seasons_newest_first(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    create(client, organization, admin, SEASONS, name="2026", starts_on="2026-03-01")
    create(client, organization, admin, SEASONS, name="2027", starts_on="2027-03-01")
    create(
        client,
        organization,
        admin,
        SEASONS,
        name="Histórica",
        starts_on=None,
        ends_on=None,
    )
    r = client.get(url(organization, SEASONS), headers=admin.headers)
    assert [s["name"] for s in r.json()["data"]] == ["2027", "2026", "Histórica"]


def test_categories_by_name(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    create(client, organization, admin, CATEGORIES, name="U17 masculino")
    create(client, organization, admin, CATEGORIES, name="primera mixto")
    create(
        client,
        organization,
        admin,
        CATEGORIES,
        name="Maxi +35",
        min_age=35,
        max_age=None,
    )
    r = client.get(url(organization, CATEGORIES), headers=admin.headers)
    assert [c["name"] for c in r.json()["data"]] == [
        "Maxi +35",
        "primera mixto",
        "U17 masculino",
    ]


def test_category_ages_are_optional(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    category = create(
        client,
        organization,
        admin,
        CATEGORIES,
        name="Primera masculino",
        gender="male",
        max_age=None,
    )
    assert category["min_age"] is None
    assert category["max_age"] is None
    assert category["gender"] == "male"


# --- Validaciones -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("resource", "overrides"),
    [
        (SEASONS, {"name": ""}),
        (SEASONS, {"name": "   "}),
        (SEASONS, {"name": "x" * 101}),
        (SEASONS, {"starts_on": "2027-12-01", "ends_on": "2027-03-01"}),
        (CATEGORIES, {"name": ""}),
        (CATEGORIES, {"gender": None}),
        (CATEGORIES, {"gender": "otro"}),
        (CATEGORIES, {"max_age": 0}),
        (CATEGORIES, {"max_age": 100}),
        (CATEGORIES, {"min_age": 15, "max_age": 13}),
    ],
)
def test_validations(
    client: TestClient,
    organization: Organization,
    admin: Member,
    resource: str,
    overrides: dict[str, Any],
) -> None:
    r = client.post(
        url(organization, resource),
        headers=admin.headers,
        json={**VALID[resource], **overrides},
    )
    assert r.status_code == 422


def test_name_is_trimmed(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    season = create(client, organization, admin, SEASONS, name="  Temporada   2027 ")
    assert season["name"] == "Temporada 2027"


@pytest.mark.parametrize(
    ("resource", "current", "change", "message"),
    [
        (
            SEASONS,
            {"starts_on": "2027-03-01", "ends_on": None},
            {"ends_on": "2027-01-01"},
            "La fecha de fin no puede ser anterior a la de inicio",
        ),
        (
            CATEGORIES,
            {"min_age": 35, "max_age": None},
            {"max_age": 20},
            "La edad máxima no puede ser menor que la mínima",
        ),
    ],
)
def test_update_checks_the_resulting_values(
    client: TestClient,
    organization: Organization,
    admin: Member,
    resource: str,
    current: dict[str, Any],
    change: dict[str, Any],
    message: str,
) -> None:
    """Se valida lo que queda después del cambio, no solo lo que se manda."""
    item = create(client, organization, admin, resource, **current)
    r = client.patch(
        url(organization, resource, item["id"]), headers=admin.headers, json=change
    )
    assert r.status_code == 400
    assert r.json()["detail"] == message


# --- Nombres repetidos ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("resource", "message"),
    [
        (SEASONS, "Ya hay una temporada 2027 en la organización"),
        (CATEGORIES, "Ya hay una categoría U13 FEMENINO en la organización"),
    ],
)
def test_repeated_name_is_a_conflict(
    client: TestClient,
    organization: Organization,
    admin: Member,
    resource: str,
    message: str,
) -> None:
    create(client, organization, admin, resource)
    # Sin distinguir mayúsculas ni espacios de más.
    name = f" {VALID[resource]['name'].upper()} "
    r = client.post(
        url(organization, resource),
        headers=admin.headers,
        json={**VALID[resource], "name": name},
    )
    assert r.status_code == 409
    assert r.json()["detail"] == message


@pytest.mark.parametrize("resource", RESOURCES)
def test_rename_to_an_existing_name_is_a_conflict(
    client: TestClient, organization: Organization, admin: Member, resource: str
) -> None:
    first = create(client, organization, admin, resource)
    second = create(client, organization, admin, resource, **CHANGE[resource])
    r = client.patch(
        url(organization, resource, second["id"]),
        headers=admin.headers,
        json={"name": first["name"]},
    )
    assert r.status_code == 409
    # Guardar el propio nombre (con otras mayúsculas) no choca consigo mismo.
    r = client.patch(
        url(organization, resource, first["id"]),
        headers=admin.headers,
        json={"name": first["name"].lower()},
    )
    assert r.status_code == 200


@pytest.mark.parametrize("resource", RESOURCES)
def test_same_name_in_two_organizations(
    client: TestClient, db: Session, resource: str
) -> None:
    org_a = create_organization(db)
    org_b = create_organization(db)
    admin_a = create_member(db, client, org_a, OrgRole.ORG_ADMIN)
    admin_b = create_member(db, client, org_b, OrgRole.ORG_ADMIN)
    create(client, org_a, admin_a, resource)
    create(client, org_b, admin_b, resource)


# --- Permisos ---------------------------------------------------------------------------


@pytest.mark.parametrize("resource", RESOURCES)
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
    client: TestClient,
    db: Session,
    organization: Organization,
    admin: Member,
    resource: str,
    role: OrgRole,
) -> None:
    item = create(client, organization, admin, resource)
    member = create_member(db, client, organization, role)

    r = client.get(url(organization, resource), headers=member.headers)
    assert r.status_code == 200
    assert r.json()["count"] == 1
    r = client.get(url(organization, resource, item["id"]), headers=member.headers)
    assert r.status_code == 200

    for method, path, body in [
        ("POST", url(organization, resource), CHANGE[resource]),
        ("PATCH", url(organization, resource, item["id"]), CHANGE[resource]),
        ("DELETE", url(organization, resource, item["id"]), None),
    ]:
        r = client.request(method, path, headers=member.headers, json=body)
        assert r.status_code == 403, (method, path)
        assert r.json()["detail"] == "No tenés permisos para esta acción"


@pytest.mark.parametrize("resource", RESOURCES)
def test_platform_admin_manages_any_organization(
    client: TestClient,
    organization: Organization,
    superuser_token_headers: dict[str, str],
    resource: str,
) -> None:
    r = client.post(
        url(organization, resource),
        headers=superuser_token_headers,
        json=VALID[resource],
    )
    assert r.status_code == 200


@pytest.mark.parametrize("resource", RESOURCES)
def test_anonymous_cannot_read(
    client: TestClient, organization: Organization, resource: str
) -> None:
    assert client.get(url(organization, resource)).status_code == 401


# --- Acceso cruzado entre organizaciones -----------------------------------------------


@pytest.mark.parametrize("resource", RESOURCES)
def test_cross_organization_is_not_found(
    client: TestClient, db: Session, resource: str
) -> None:
    """Un administrador de A no ve ni toca lo de B, ni con la ruta de B ni con la suya."""
    org_a = create_organization(db)
    org_b = create_organization(db)
    admin_a = create_member(db, client, org_a, OrgRole.ORG_ADMIN)
    admin_b = create_member(db, client, org_b, OrgRole.ORG_ADMIN)
    item_b = create(client, org_b, admin_b, resource)

    # Con la ruta de B: la organización "no existe" para A.
    for method, path, body in [
        ("GET", url(org_b, resource), None),
        ("POST", url(org_b, resource), VALID[resource]),
        ("GET", url(org_b, resource, item_b["id"]), None),
        ("PATCH", url(org_b, resource, item_b["id"]), CHANGE[resource]),
        ("DELETE", url(org_b, resource, item_b["id"]), None),
    ]:
        r = client.request(method, path, headers=admin_a.headers, json=body)
        assert r.status_code == 404, (method, path)
        assert r.json()["detail"] == "Organización no encontrada"

    # Con la ruta de A y un id de B: el recurso no existe en A.
    for method, body in [
        ("GET", None),
        ("PATCH", CHANGE[resource]),
        ("DELETE", None),
    ]:
        r = client.request(
            method,
            url(org_a, resource, item_b["id"]),
            headers=admin_a.headers,
            json=body,
        )
        assert r.status_code == 404, method
        assert "no existe en la organización" in r.json()["detail"]
    r = client.get(url(org_a, resource), headers=admin_a.headers)
    assert r.json()["count"] == 0

    # Lo de B sigue intacto.
    r = client.get(url(org_b, resource, item_b["id"]), headers=admin_b.headers)
    assert r.status_code == 200
    assert r.json() == item_b
