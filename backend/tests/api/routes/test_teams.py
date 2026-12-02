"""Equipos de una organización y sus delegados."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.models import Membership, Organization, OrgRole, Team
from app.services import teams as service
from tests.utils.organization import Member, create_member, create_organization

API = settings.API_V1_STR


@pytest.fixture
def organization(db: Session) -> Organization:
    return create_organization(db)


@pytest.fixture
def admin(client: TestClient, db: Session, organization: Organization) -> Member:
    return create_member(db, client, organization, OrgRole.ORG_ADMIN)


def teams_url(organization: Organization, *parts: str) -> str:
    return "/".join([f"{API}/orgs/{organization.slug}/teams", *parts])


def create(
    client: TestClient,
    organization: Organization,
    member: Member,
    name: str = "Maxikiosco Tato",
    short_name: str = "MKT",
) -> dict[str, Any]:
    r = client.post(
        teams_url(organization),
        headers=member.headers,
        json={"name": name, "short_name": short_name},
    )
    assert r.status_code == 200, r.text
    created: dict[str, Any] = r.json()
    return created


def add_delegate(
    client: TestClient,
    organization: Organization,
    admin: Member,
    team: dict[str, Any],
    user_id: uuid.UUID | str,
) -> Any:
    return client.post(
        teams_url(organization, team["id"], "delegates"),
        headers=admin.headers,
        json={"user_id": str(user_id)},
    )


def register(
    client: TestClient, organization: Organization, admin: Member, team_id: str
) -> None:
    """Inscribe el equipo en un torneo nuevo."""
    headers = admin.headers
    base = f"{API}/orgs/{organization.slug}"
    suffix = uuid.uuid4().hex[:6]
    season = client.post(
        f"{base}/seasons", headers=headers, json={"name": f"2026 {suffix}"}
    ).json()
    category = client.post(
        f"{base}/categories",
        headers=headers,
        json={"name": f"Primera {suffix}", "gender": "male"},
    ).json()
    tournament = client.post(
        f"{base}/tournaments",
        headers=headers,
        json={
            "name": "Apertura 2026",
            "season_id": season["id"],
            "category_id": category["id"],
        },
    ).json()
    r = client.post(
        f"{base}/tournaments/{tournament['id']}/registrations",
        headers=headers,
        json={"team_ids": [team_id]},
    )
    assert r.status_code == 200, r.text


# --- Alta, lectura y validaciones ------------------------------------------------------


def test_create_and_list_teams(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    body = create(
        client, organization, admin, name="  Tiro y   Gimnasia ", short_name=" TyG "
    )
    assert body["name"] == "Tiro y Gimnasia"
    assert body["short_name"] == "TyG"
    assert body["delegates"] == []
    create(client, organization, admin, name="Aberturas Martoglio", short_name="AM")
    create(client, organization, admin, name="RN19", short_name="RN19")

    r = client.get(teams_url(organization), headers=admin.headers)
    assert r.status_code == 200
    listed = r.json()
    assert listed["count"] == 3
    # Ordenados por nombre.
    assert [team["name"] for team in listed["data"]] == [
        "Aberturas Martoglio",
        "RN19",
        "Tiro y Gimnasia",
    ]

    r = client.get(teams_url(organization, body["id"]), headers=admin.headers)
    assert r.status_code == 200
    assert r.json()["short_name"] == "TyG"


@pytest.mark.parametrize(
    "body",
    [
        {"name": "", "short_name": "MKT"},
        {"name": "   ", "short_name": "MKT"},
        {"name": None, "short_name": "MKT"},
        {"name": "x" * 101, "short_name": "MKT"},
        {"name": "Maxikiosco Tato"},
        {"name": "Maxikiosco Tato", "short_name": ""},
        {"name": "Maxikiosco Tato", "short_name": "   "},
        {"name": "Maxikiosco Tato", "short_name": "MAXIKIO"},
    ],
)
def test_team_validations(
    client: TestClient, organization: Organization, admin: Member, body: dict[str, Any]
) -> None:
    r = client.post(teams_url(organization), headers=admin.headers, json=body)
    assert r.status_code == 422


def test_short_name_up_to_six(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    body = create(client, organization, admin, short_name="  MAXIKI  ")
    assert body["short_name"] == "MAXIKI"


def test_name_and_short_name_are_unique_in_the_organization(
    client: TestClient, db: Session, organization: Organization, admin: Member
) -> None:
    create(client, organization, admin)

    # El mismo nombre, con otras mayúsculas, choca.
    r = client.post(
        teams_url(organization),
        headers=admin.headers,
        json={"name": "maxikiosco tato", "short_name": "MXT"},
    )
    assert r.status_code == 409
    assert r.json()["detail"] == "Ya hay un equipo con ese nombre en la organización"

    # La misma sigla, con otras mayúsculas, también.
    r = client.post(
        teams_url(organization),
        headers=admin.headers,
        json={"name": "Otro equipo", "short_name": "mkt"},
    )
    assert r.status_code == 409
    assert r.json()["detail"] == "Ya hay un equipo con esa sigla en la organización"

    # Otra organización puede tener un equipo con el mismo nombre y sigla.
    other = create_organization(db)
    other_admin = create_member(db, client, other, OrgRole.ORG_ADMIN)
    create(client, other, other_admin)


# --- Edición y borrado -----------------------------------------------------------------


def test_update_team(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    body = create(client, organization, admin)
    url = teams_url(organization, body["id"])

    r = client.patch(url, headers=admin.headers, json={"short_name": "TATO"})
    assert r.status_code == 200
    assert r.json()["short_name"] == "TATO"
    assert r.json()["name"] == "Maxikiosco Tato"

    # Cambiar solo las mayúsculas de lo propio no es un conflicto.
    r = client.patch(
        url,
        headers=admin.headers,
        json={"name": "MAXIKIOSCO TATO", "short_name": "tato"},
    )
    assert r.status_code == 200
    assert r.json()["name"] == "MAXIKIOSCO TATO"
    assert r.json()["short_name"] == "tato"

    # Un null no cambia nada; un texto en blanco no vale.
    r = client.patch(
        url, headers=admin.headers, json={"name": None, "short_name": None}
    )
    assert r.status_code == 200
    assert r.json()["name"] == "MAXIKIOSCO TATO"
    r = client.patch(url, headers=admin.headers, json={"short_name": "  "})
    assert r.status_code == 422


def test_update_to_a_taken_name_or_short_name(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    create(client, organization, admin)
    other = create(client, organization, admin, name="Balcap", short_name="BAL")
    url = teams_url(organization, other["id"])

    r = client.patch(url, headers=admin.headers, json={"name": "Maxikiosco Tato"})
    assert r.status_code == 409
    r = client.patch(url, headers=admin.headers, json={"short_name": "MKT"})
    assert r.status_code == 409


def test_delete_team(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    body = create(client, organization, admin)
    url = teams_url(organization, body["id"])

    r = client.delete(url, headers=admin.headers)
    assert r.status_code == 200
    assert r.json()["message"] == "Equipo borrado"
    assert client.get(url, headers=admin.headers).status_code == 404
    assert client.delete(url, headers=admin.headers).status_code == 404
    # El nombre y la sigla quedan libres.
    create(client, organization, admin)


def test_registered_team_is_not_deleted(
    client: TestClient, db: Session, organization: Organization, admin: Member
) -> None:
    body = create(client, organization, admin)
    url = teams_url(organization, body["id"])

    register(client, organization, admin, body["id"])
    r = client.delete(url, headers=admin.headers)
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "No se puede borrar Maxikiosco Tato: está inscripto en 1 torneo. "
        "Dalo de baja de los torneos primero."
    )

    register(client, organization, admin, body["id"])
    r = client.delete(url, headers=admin.headers)
    assert r.status_code == 409
    assert "está inscripto en 2 torneos" in r.json()["detail"]
    assert db.get(Team, uuid.UUID(body["id"])) is not None


# --- Delegados -------------------------------------------------------------------------


def test_assign_and_remove_delegates(
    client: TestClient, db: Session, organization: Organization, admin: Member
) -> None:
    team = create(client, organization, admin)
    delegate = create_member(db, client, organization, OrgRole.DELEGATE)
    delegate.user.full_name = "Lucía Tato"
    db.add(delegate.user)
    db.commit()

    r = add_delegate(client, organization, admin, team, delegate.user.id)
    assert r.status_code == 200, r.text
    assert r.json()["delegates"] == [
        {
            "user_id": str(delegate.user.id),
            "full_name": "Lucía Tato",
            "email": delegate.user.email,
        }
    ]
    # Asignarlo otra vez no cambia nada.
    r = add_delegate(client, organization, admin, team, delegate.user.id)
    assert r.status_code == 200
    assert len(r.json()["delegates"]) == 1

    # El detalle y la lista muestran los delegados.
    r = client.get(teams_url(organization, team["id"]), headers=admin.headers)
    assert [d["email"] for d in r.json()["delegates"]] == [delegate.user.email]
    r = client.get(teams_url(organization), headers=admin.headers)
    assert [d["email"] for d in r.json()["data"][0]["delegates"]] == [
        delegate.user.email
    ]

    url = teams_url(organization, team["id"], "delegates", str(delegate.user.id))
    r = client.delete(url, headers=admin.headers)
    assert r.status_code == 200
    assert r.json()["delegates"] == []
    r = client.delete(url, headers=admin.headers)
    assert r.status_code == 404
    assert r.json()["detail"] == "Esa persona no es delegada de este equipo"


@pytest.mark.parametrize("role", [OrgRole.ORG_ADMIN, OrgRole.COACH, OrgRole.PLAYER])
def test_delegate_needs_the_delegate_membership(
    client: TestClient,
    db: Session,
    organization: Organization,
    admin: Member,
    role: OrgRole,
) -> None:
    team = create(client, organization, admin)
    member = create_member(db, client, organization, role)
    r = add_delegate(client, organization, admin, team, member.user.id)
    assert r.status_code == 422
    assert r.json()["detail"] == service.NOT_A_DELEGATE


def test_delegate_of_another_organization_is_rejected(
    client: TestClient, db: Session, organization: Organization, admin: Member
) -> None:
    team = create(client, organization, admin)
    other = create_organization(db)
    outsider = create_member(db, client, other, OrgRole.DELEGATE)

    r = add_delegate(client, organization, admin, team, outsider.user.id)
    assert r.status_code == 422
    r = add_delegate(client, organization, admin, team, uuid.uuid4())
    assert r.status_code == 422


def test_mine_lists_the_teams_the_user_delegates(
    client: TestClient, db: Session, organization: Organization, admin: Member
) -> None:
    tato = create(client, organization, admin)
    balcap = create(client, organization, admin, name="Balcap", short_name="BAL")
    create(client, organization, admin, name="MSCar", short_name="MSC")
    delegate = create_member(db, client, organization, OrgRole.DELEGATE)
    add_delegate(client, organization, admin, tato, delegate.user.id)
    add_delegate(client, organization, admin, balcap, delegate.user.id)

    r = client.get(
        teams_url(organization), headers=delegate.headers, params={"mine": True}
    )
    assert r.status_code == 200
    assert [team["short_name"] for team in r.json()["data"]] == ["BAL", "MKT"]
    # Sin el filtro, ve todos.
    r = client.get(teams_url(organization), headers=delegate.headers)
    assert r.json()["count"] == 3
    # El administrador no delega ninguno.
    r = client.get(
        teams_url(organization), headers=admin.headers, params={"mine": True}
    )
    assert r.json() == {"data": [], "count": 0}

    team = db.get(Team, uuid.UUID(tato["id"]))
    other = db.get(
        Team, uuid.UUID(create(client, organization, admin, "RN19", "RN19")["id"])
    )
    assert team and other
    assert service.is_team_delegate(db, team, delegate.user)
    assert not service.is_team_delegate(db, other, delegate.user)
    assert not service.is_team_delegate(db, team, admin.user)


def test_losing_the_delegate_membership_removes_the_teams(
    client: TestClient, db: Session, organization: Organization, admin: Member
) -> None:
    team = create(client, organization, admin)
    delegate = create_member(db, client, organization, OrgRole.DELEGATE, OrgRole.COACH)
    add_delegate(client, organization, admin, team, delegate.user.id)
    membership = db.exec(
        select(Membership).where(
            Membership.organization_id == organization.id,
            Membership.user_id == delegate.user.id,
            Membership.role == OrgRole.DELEGATE,
        )
    ).one()

    r = client.delete(
        f"{API}/orgs/{organization.slug}/members/{membership.id}",
        headers=admin.headers,
    )
    assert r.status_code == 200, r.text
    r = client.get(teams_url(organization, team["id"]), headers=admin.headers)
    assert r.json()["delegates"] == []
    r = client.get(
        teams_url(organization), headers=delegate.headers, params={"mine": True}
    )
    assert r.json()["count"] == 0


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
    client: TestClient,
    db: Session,
    organization: Organization,
    admin: Member,
    role: OrgRole,
) -> None:
    member = create_member(db, client, organization, role)
    team = create(client, organization, admin)
    base = teams_url(organization)

    r = client.get(base, headers=member.headers)
    assert r.status_code == 200
    assert r.json()["count"] == 1
    r = client.get(f"{base}/{team['id']}", headers=member.headers)
    assert r.status_code == 200

    delegate_url = f"{base}/{team['id']}/delegates"
    for method, path, json in [
        ("post", base, {"name": "Otro", "short_name": "OTR"}),
        ("patch", f"{base}/{team['id']}", {"name": "Otro nombre"}),
        ("delete", f"{base}/{team['id']}", None),
        ("post", delegate_url, {"user_id": str(member.user.id)}),
        ("delete", f"{delegate_url}/{member.user.id}", None),
    ]:
        kwargs: dict[str, Any] = {"headers": member.headers}
        if json is not None:
            kwargs["json"] = json
        r = getattr(client, method)(path, **kwargs)
        assert r.status_code == 403, (method, path)
        assert r.json()["detail"] == "No tenés permisos para esta acción"


def test_platform_admin_manages_any_organization(
    client: TestClient,
    organization: Organization,
    superuser_token_headers: dict[str, str],
) -> None:
    r = client.post(
        teams_url(organization),
        headers=superuser_token_headers,
        json={"name": "Río Uruguay Seguros", "short_name": "RUS"},
    )
    assert r.status_code == 200
    r = client.delete(
        teams_url(organization, r.json()["id"]), headers=superuser_token_headers
    )
    assert r.status_code == 200


def test_cross_organization_team_is_not_found(client: TestClient, db: Session) -> None:
    org_a = create_organization(db)
    org_b = create_organization(db)
    admin_a = create_member(db, client, org_a, OrgRole.ORG_ADMIN)
    admin_b = create_member(db, client, org_b, OrgRole.ORG_ADMIN)
    delegate_a = create_member(db, client, org_a, OrgRole.DELEGATE)
    in_b = create(client, org_b, admin_b)
    team_id = in_b["id"]

    # Con el id de un equipo de B, por la ruta de A: no existe.
    for method, path, json in [
        ("get", team_id, None),
        ("patch", team_id, {"name": "Robado"}),
        ("delete", team_id, None),
        ("post", f"{team_id}/delegates", {"user_id": str(delegate_a.user.id)}),
        ("delete", f"{team_id}/delegates/{delegate_a.user.id}", None),
    ]:
        kwargs: dict[str, Any] = {"headers": admin_a.headers}
        if json is not None:
            kwargs["json"] = json
        r = getattr(client, method)(teams_url(org_a, path), **kwargs)
        assert r.status_code == 404, (method, path)

    # Por la ruta de B, sin ser miembro: la organización no existe.
    for method, json in [
        ("get", None),
        ("post", {"name": "Intruso", "short_name": "INT"}),
    ]:
        kwargs = {"headers": admin_a.headers}
        if json is not None:
            kwargs["json"] = json
        r = getattr(client, method)(teams_url(org_b), **kwargs)
        assert r.status_code == 404, method

    # A no ve nada de B, y el equipo de B sigue intacto y sin delegados.
    r = client.get(teams_url(org_a), headers=admin_a.headers)
    assert r.json() == {"data": [], "count": 0}
    r = client.get(teams_url(org_b, team_id), headers=admin_b.headers)
    assert r.status_code == 200
    assert r.json()["name"] == in_b["name"]
    assert r.json()["delegates"] == []
