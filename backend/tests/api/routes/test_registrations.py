"""Inscripción de equipos en los torneos de una organización."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.errors import NotFoundError
from app.models import Organization, OrgRole
from app.services import registrations as service
from tests.utils.organization import Member, create_member, create_organization

API = settings.API_V1_STR

LIGA_EMPRESARIAL = [
    ("Maxikiosco Tato", "MKT"),
    ("Tiro y Gimnasia", "TyG"),
    ("Río Uruguay Seguros", "RUS"),
    ("Aberturas Martoglio", "AM"),
    ("MSCar", "MSC"),
    ("Balcap", "BAL"),
    ("RN19", "RN19"),
]


@pytest.fixture
def organization(db: Session) -> Organization:
    return create_organization(db)


@pytest.fixture
def admin(client: TestClient, db: Session, organization: Organization) -> Member:
    return create_member(db, client, organization, OrgRole.ORG_ADMIN)


def post(
    client: TestClient, organization: Organization, member: Member, path: str, body: Any
) -> Any:
    r = client.post(
        f"{API}/orgs/{organization.slug}/{path}", headers=member.headers, json=body
    )
    assert r.status_code == 200, r.text
    return r.json()


def tournament(
    client: TestClient,
    organization: Organization,
    admin: Member,
    name: str = "Apertura 2026",
) -> dict[str, Any]:
    suffix = uuid.uuid4().hex[:6]
    season = post(client, organization, admin, "seasons", {"name": f"2026 {suffix}"})
    category = post(
        client,
        organization,
        admin,
        "categories",
        {"name": f"Primera masculino {suffix}", "gender": "male"},
    )
    created: dict[str, Any] = post(
        client,
        organization,
        admin,
        "tournaments",
        {"name": name, "season_id": season["id"], "category_id": category["id"]},
    )
    return created


def teams(
    client: TestClient, organization: Organization, admin: Member
) -> dict[str, dict[str, Any]]:
    """Los 7 equipos de la Liga Empresarial, por sigla."""
    return {
        short_name: post(
            client,
            organization,
            admin,
            "teams",
            {"name": name, "short_name": short_name},
        )
        for name, short_name in LIGA_EMPRESARIAL
    }


def registrations_url(
    organization: Organization, tournament: dict[str, Any], item: str = ""
) -> str:
    path = (
        f"{API}/orgs/{organization.slug}/tournaments/{tournament['id']}/registrations"
    )
    return f"{path}/{item}" if item else path


# --- Inscripción ---------------------------------------------------------------------


def test_register_teams_and_list_them(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    apertura = tournament(client, organization, admin)
    by_short = teams(client, organization, admin)
    url = registrations_url(organization, apertura)

    r = client.get(url, headers=admin.headers)
    assert r.json() == {"data": [], "count": 0}

    # Varios a la vez (un repetido en el pedido cuenta una vez).
    ids = [by_short[s]["id"] for s in ("MKT", "TyG", "RUS", "MKT")]
    r = client.post(url, headers=admin.headers, json={"team_ids": ids})
    assert r.status_code == 200, r.text
    created = r.json()
    assert created["count"] == 3
    assert [reg["team"]["short_name"] for reg in created["data"]] == [
        "MKT",
        "RUS",
        "TyG",
    ]

    # Y otro de a uno.
    r = client.post(
        url, headers=admin.headers, json={"team_ids": [by_short["AM"]["id"]]}
    )
    assert r.status_code == 200
    registration = r.json()["data"][0]
    assert registration["tournament_id"] == apertura["id"]
    assert registration["team"] == {
        "id": by_short["AM"]["id"],
        "name": "Aberturas Martoglio",
        "short_name": "AM",
        # El escudo (E11.2), el mismo que en el equipo.
        "brand": by_short["AM"]["brand"],
    }

    r = client.get(url, headers=admin.headers)
    listed = r.json()
    assert listed["count"] == 4
    # Por nombre del equipo.
    assert [reg["team"]["name"] for reg in listed["data"]] == [
        "Aberturas Martoglio",
        "Maxikiosco Tato",
        "Río Uruguay Seguros",
        "Tiro y Gimnasia",
    ]

    r = client.get(
        registrations_url(organization, apertura, registration["id"]),
        headers=admin.headers,
    )
    assert r.status_code == 200
    assert r.json()["team"]["short_name"] == "AM"


def test_a_team_registers_once_per_tournament(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    apertura = tournament(client, organization, admin)
    clausura = tournament(client, organization, admin, name="Clausura 2026")
    by_short = teams(client, organization, admin)
    url = registrations_url(organization, apertura)
    post_ids = [by_short["MKT"]["id"], by_short["BAL"]["id"]]
    assert (
        client.post(url, headers=admin.headers, json={"team_ids": post_ids}).status_code
        == 200
    )

    r = client.post(
        url, headers=admin.headers, json={"team_ids": [by_short["MKT"]["id"]]}
    )
    assert r.status_code == 409
    assert r.json()["detail"] == "Maxikiosco Tato ya está inscripto en el torneo"

    # Todo o nada: si uno ya estaba, no se inscribe ninguno.
    r = client.post(
        url,
        headers=admin.headers,
        json={"team_ids": [by_short["RN19"]["id"], *post_ids]},
    )
    assert r.status_code == 409
    assert (
        r.json()["detail"]
        == "Balcap y Maxikiosco Tato ya están inscriptos en el torneo"
    )
    assert client.get(url, headers=admin.headers).json()["count"] == 2

    # En otro torneo, el mismo equipo se puede inscribir.
    r = client.post(
        registrations_url(organization, clausura),
        headers=admin.headers,
        json={"team_ids": [by_short["MKT"]["id"]]},
    )
    assert r.status_code == 200


@pytest.mark.parametrize("body", [{}, {"team_ids": []}, {"team_ids": ["no-es-un-id"]}])
def test_registration_validations(
    client: TestClient, organization: Organization, admin: Member, body: dict[str, Any]
) -> None:
    apertura = tournament(client, organization, admin)
    r = client.post(
        registrations_url(organization, apertura), headers=admin.headers, json=body
    )
    assert r.status_code == 422


def test_unknown_team_or_tournament_is_not_found(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    apertura = tournament(client, organization, admin)
    by_short = teams(client, organization, admin)
    url = registrations_url(organization, apertura)

    r = client.post(
        url,
        headers=admin.headers,
        json={"team_ids": [by_short["MKT"]["id"], str(uuid.uuid4())]},
    )
    assert r.status_code == 404
    assert r.json()["detail"] == "Ese equipo no está en la organización"
    assert client.get(url, headers=admin.headers).json()["count"] == 0

    missing = {"id": str(uuid.uuid4())}
    r = client.get(registrations_url(organization, missing), headers=admin.headers)
    assert r.status_code == 404
    r = client.post(
        registrations_url(organization, missing),
        headers=admin.headers,
        json={"team_ids": [by_short["MKT"]["id"]]},
    )
    assert r.status_code == 404


# --- Baja ----------------------------------------------------------------------------


def test_delete_registration(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    apertura = tournament(client, organization, admin)
    clausura = tournament(client, organization, admin, name="Clausura 2026")
    by_short = teams(client, organization, admin)
    ids = [by_short["MSC"]["id"], by_short["BAL"]["id"]]
    created = post(
        client,
        organization,
        admin,
        f"tournaments/{apertura['id']}/registrations",
        {"team_ids": ids},
    )
    msc = next(reg for reg in created["data"] if reg["team"]["short_name"] == "MSC")

    # Por la ruta de otro torneo, la inscripción no existe.
    r = client.delete(
        registrations_url(organization, clausura, msc["id"]), headers=admin.headers
    )
    assert r.status_code == 404

    url = registrations_url(organization, apertura, msc["id"])
    r = client.delete(url, headers=admin.headers)
    assert r.status_code == 200
    assert r.json()["message"] == "MSCar quedó fuera del torneo"
    assert client.delete(url, headers=admin.headers).status_code == 404
    listed = client.get(
        registrations_url(organization, apertura), headers=admin.headers
    ).json()
    assert [reg["team"]["short_name"] for reg in listed["data"]] == ["BAL"]

    # Sin inscripciones, el equipo se puede borrar; y se puede volver a inscribir.
    r = client.delete(
        f"{API}/orgs/{organization.slug}/teams/{by_short['MSC']['id']}",
        headers=admin.headers,
    )
    assert r.status_code == 200
    r = client.post(
        registrations_url(organization, apertura),
        headers=admin.headers,
        json={"team_ids": [by_short["RN19"]["id"]]},
    )
    assert r.status_code == 200


def test_deleting_the_tournament_deletes_its_registrations(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    apertura = tournament(client, organization, admin)
    by_short = teams(client, organization, admin)
    post(
        client,
        organization,
        admin,
        f"tournaments/{apertura['id']}/registrations",
        {"team_ids": [by_short["MKT"]["id"]]},
    )
    r = client.delete(
        f"{API}/orgs/{organization.slug}/tournaments/{apertura['id']}",
        headers=admin.headers,
    )
    assert r.status_code == 200
    # El equipo ya no está inscripto en ningún torneo: se puede borrar.
    r = client.delete(
        f"{API}/orgs/{organization.slug}/teams/{by_short['MKT']['id']}",
        headers=admin.headers,
    )
    assert r.status_code == 200


def test_get_registration_service(
    client: TestClient, db: Session, organization: Organization, admin: Member
) -> None:
    apertura = tournament(client, organization, admin)
    by_short = teams(client, organization, admin)
    created = post(
        client,
        organization,
        admin,
        f"tournaments/{apertura['id']}/registrations",
        {"team_ids": [by_short["TyG"]["id"]]},
    )
    registration_id = uuid.UUID(created["data"][0]["id"])

    registration = service.get_registration(db, organization, registration_id)
    assert str(registration.team_id) == by_short["TyG"]["id"]
    other = create_organization(db)
    with pytest.raises(NotFoundError):
        service.get_registration(db, other, registration_id)
    with pytest.raises(NotFoundError):
        service.get_registration(
            db, organization, registration_id, tournament_id=uuid.uuid4()
        )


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
def test_members_read_but_only_the_admin_registers(
    client: TestClient,
    db: Session,
    organization: Organization,
    admin: Member,
    role: OrgRole,
) -> None:
    member = create_member(db, client, organization, role)
    apertura = tournament(client, organization, admin)
    by_short = teams(client, organization, admin)
    created = post(
        client,
        organization,
        admin,
        f"tournaments/{apertura['id']}/registrations",
        {"team_ids": [by_short["MKT"]["id"]]},
    )
    registration_id = created["data"][0]["id"]
    url = registrations_url(organization, apertura)

    r = client.get(url, headers=member.headers)
    assert r.status_code == 200
    assert r.json()["count"] == 1
    r = client.get(f"{url}/{registration_id}", headers=member.headers)
    assert r.status_code == 200

    r = client.post(
        url, headers=member.headers, json={"team_ids": [by_short["BAL"]["id"]]}
    )
    assert r.status_code == 403
    r = client.delete(f"{url}/{registration_id}", headers=member.headers)
    assert r.status_code == 403
    assert r.json()["detail"] == "No tenés permisos para esta acción"


def test_cross_organization_registrations(client: TestClient, db: Session) -> None:
    org_a = create_organization(db)
    org_b = create_organization(db)
    admin_a = create_member(db, client, org_a, OrgRole.ORG_ADMIN)
    admin_b = create_member(db, client, org_b, OrgRole.ORG_ADMIN)
    tournament_a = tournament(client, org_a, admin_a)
    tournament_b = tournament(client, org_b, admin_b)
    team_a = post(
        client, org_a, admin_a, "teams", {"name": "Balcap", "short_name": "BAL"}
    )
    team_b = post(
        client, org_b, admin_b, "teams", {"name": "RN19", "short_name": "RN19"}
    )
    in_b = post(
        client,
        org_b,
        admin_b,
        f"tournaments/{tournament_b['id']}/registrations",
        {"team_ids": [team_b["id"]]},
    )["data"][0]

    # Un equipo de B no se inscribe en un torneo de A.
    r = client.post(
        registrations_url(org_a, tournament_a),
        headers=admin_a.headers,
        json={"team_ids": [team_b["id"]]},
    )
    assert r.status_code == 404
    assert r.json()["detail"] == "Ese equipo no está en la organización"

    # El torneo de B, por la ruta de A, no existe.
    for method, path, json in [
        ("get", "", None),
        ("post", "", {"team_ids": [team_a["id"]]}),
        ("get", in_b["id"], None),
        ("delete", in_b["id"], None),
    ]:
        kwargs: dict[str, Any] = {"headers": admin_a.headers}
        if json is not None:
            kwargs["json"] = json
        r = getattr(client, method)(
            registrations_url(org_a, tournament_b, path), **kwargs
        )
        assert r.status_code == 404, (method, path)

    # La inscripción de B, por un torneo de A, tampoco.
    r = client.delete(
        registrations_url(org_a, tournament_a, in_b["id"]), headers=admin_a.headers
    )
    assert r.status_code == 404

    # Por la ruta de B, sin ser miembro: la organización no existe.
    r = client.get(registrations_url(org_b, tournament_b), headers=admin_a.headers)
    assert r.status_code == 404

    # La inscripción de B sigue intacta.
    r = client.get(registrations_url(org_b, tournament_b), headers=admin_b.headers)
    assert r.json()["count"] == 1
