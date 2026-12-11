"""Organizaciones, planes y acceso por organización (ADR 0003)."""

from collections.abc import Generator
from unittest.mock import MagicMock, patch

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.api.deps import OrgContext, require_feature
from app.core.config import settings
from app.models import Feature, OrgRole, Plan
from tests.utils.organization import create_member, create_organization, random_slug

API = settings.API_V1_STR


@pytest.fixture(autouse=True)
def no_emails() -> Generator[MagicMock]:
    with patch("app.services.organizations.send_email") as mocked:
        yield mocked


# --- Plataforma ------------------------------------------------------------------


def test_platform_admin_creates_organization(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    slug = random_slug()
    r = client.post(
        f"{API}/organizations/",
        headers=superuser_token_headers,
        json={"name": "Liga Empresarial de Básquet", "slug": slug},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["slug"] == slug
    assert body["plan"]["code"] == "gratis"
    assert set(body["plan"]["features"]) == set(Feature)


def test_create_organization_invites_first_admin(
    client: TestClient, superuser_token_headers: dict[str, str], no_emails: MagicMock
) -> None:
    r = client.post(
        f"{API}/organizations/",
        headers=superuser_token_headers,
        json={"name": "Liga", "slug": random_slug(), "admin_email": "admin@liga.com"},
    )
    assert r.status_code == 200, r.text
    no_emails.assert_called_once()
    assert no_emails.call_args.kwargs["email_to"] == "admin@liga.com"
    assert "/invitacion?token=" in no_emails.call_args.kwargs["html_content"]


@pytest.mark.parametrize(
    "slug",
    [
        "Liga",
        "liga empresarial",
        "-liga",
        "liga-",
        "a",
        "login",
        "admin",
        "mesa",
        "ranking",
    ],
)
def test_invalid_or_reserved_slug(
    client: TestClient, superuser_token_headers: dict[str, str], slug: str
) -> None:
    r = client.post(
        f"{API}/organizations/",
        headers=superuser_token_headers,
        json={"name": "Liga", "slug": slug},
    )
    assert r.status_code == 422


def test_duplicate_slug(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    organization = create_organization(db)
    r = client.post(
        f"{API}/organizations/",
        headers=superuser_token_headers,
        json={"name": "Otra", "slug": organization.slug},
    )
    assert r.status_code == 409


def test_unknown_plan(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    r = client.post(
        f"{API}/organizations/",
        headers=superuser_token_headers,
        json={"name": "Liga", "slug": random_slug(), "plan_code": "premium"},
    )
    assert r.status_code == 404


def test_only_platform_admin_manages_organizations(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    r = client.get(f"{API}/organizations/", headers=normal_user_token_headers)
    assert r.status_code == 403
    r = client.post(
        f"{API}/organizations/",
        headers=normal_user_token_headers,
        json={"name": "Liga", "slug": random_slug()},
    )
    assert r.status_code == 403


def test_platform_admin_lists_and_deactivates(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    organization = create_organization(db)
    member = create_member(db, client, organization, OrgRole.SCOREKEEPER)

    # Con un límite alto: los tests anteriores ya crearon más de 100 organizaciones.
    r = client.get(
        f"{API}/organizations/", headers=superuser_token_headers, params={"limit": 1000}
    )
    assert r.status_code == 200
    assert organization.slug in {o["slug"] for o in r.json()["data"]}

    r = client.patch(
        f"{API}/organizations/{organization.id}",
        headers=superuser_token_headers,
        json={"is_active": False, "name": "Liga dada de baja"},
    )
    assert r.status_code == 200
    assert r.json()["is_active"] is False

    # Una organización inactiva no existe para sus miembros…
    r = client.get(f"{API}/orgs/{organization.slug}", headers=member.headers)
    assert r.status_code == 404
    # …pero sí para el administrador de la plataforma.
    r = client.get(f"{API}/orgs/{organization.slug}", headers=superuser_token_headers)
    assert r.status_code == 200


def test_platform_update_unknown_organization(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    r = client.patch(
        f"{API}/organizations/00000000-0000-0000-0000-000000000000",
        headers=superuser_token_headers,
        json={"name": "X"},
    )
    assert r.status_code == 404


def test_platform_changes_plan(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    db.add(Plan(code="basico", name="Básico", features=[Feature.PUBLIC_SITE]))
    db.commit()
    organization = create_organization(db)
    r = client.patch(
        f"{API}/organizations/{organization.id}",
        headers=superuser_token_headers,
        json={"plan_code": "basico"},
    )
    assert r.status_code == 200
    assert r.json()["plan"]["features"] == [Feature.PUBLIC_SITE]


def test_platform_admin_marks_demo(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    """Organización de demo (E11.1): el administrador de la plataforma la marca al
    crearla o después, y la desmarca."""
    r = client.post(
        f"{API}/organizations/",
        headers=superuser_token_headers,
        json={"name": "Liga de ejemplo", "slug": random_slug(), "is_demo": True},
    )
    assert r.status_code == 200, r.text
    assert r.json()["is_demo"] is True

    organization = create_organization(db)
    assert organization.is_demo is False
    path = f"{API}/organizations/{organization.id}"
    r = client.patch(path, headers=superuser_token_headers, json={"is_demo": True})
    assert r.status_code == 200
    assert r.json()["is_demo"] is True
    # Cambiar otra cosa no la desmarca.
    r = client.patch(path, headers=superuser_token_headers, json={"name": "Demo"})
    assert r.json()["is_demo"] is True
    r = client.patch(path, headers=superuser_token_headers, json={"is_demo": False})
    assert r.status_code == 200
    assert r.json()["is_demo"] is False


def test_org_admin_cannot_mark_demo(client: TestClient, db: Session) -> None:
    """Solo el administrador de la plataforma: el de la organización no la marca, ni
    la suya ni otra."""
    organization = create_organization(db)
    other = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    for target in (organization, other):
        r = client.patch(
            f"{API}/organizations/{target.id}",
            headers=admin.headers,
            json={"is_demo": True},
        )
        assert r.status_code == 403
    # Desde su organización, la marca no se toca (el campo se ignora).
    r = client.patch(
        f"{API}/orgs/{organization.slug}",
        headers=admin.headers,
        json={"name": "Liga", "is_demo": True},
    )
    assert r.status_code == 200
    assert r.json()["is_demo"] is False
    r = client.get(f"{API}/orgs/{organization.slug}", headers=admin.headers)
    assert r.json()["is_demo"] is False
    db.refresh(organization)
    db.refresh(other)
    assert not organization.is_demo and not other.is_demo


def test_platform_searches_organizations(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    slug = random_slug()
    organization = create_organization(db, slug=slug)
    for q in (slug, slug[-8:].upper()):
        r = client.get(
            f"{API}/organizations/", headers=superuser_token_headers, params={"q": q}
        )
        assert r.status_code == 200
        assert [o["id"] for o in r.json()["data"]] == [str(organization.id)]
        assert r.json()["count"] == 1
    r = client.get(
        f"{API}/organizations/",
        headers=superuser_token_headers,
        params={"q": "no-hay-ninguna-asi"},
    )
    assert r.json() == {"data": [], "count": 0}


# --- Acceso por organización -------------------------------------------------------


def test_member_reads_own_organization(client: TestClient, db: Session) -> None:
    organization = create_organization(db)
    member = create_member(db, client, organization, OrgRole.DELEGATE, OrgRole.COACH)
    r = client.get(f"{API}/orgs/{organization.slug}", headers=member.headers)
    assert r.status_code == 200
    assert sorted(r.json()["roles"]) == sorted([OrgRole.COACH, OrgRole.DELEGATE])


def test_cross_organization_access_is_not_found(
    client: TestClient, db: Session
) -> None:
    """Un administrador de A no ve nada de B: ni siquiera que existe."""
    org_a = create_organization(db)
    org_b = create_organization(db)
    admin_a = create_member(db, client, org_a, OrgRole.ORG_ADMIN)

    for path in ["", "/members", "/invitations"]:
        r = client.get(f"{API}/orgs/{org_b.slug}{path}", headers=admin_a.headers)
        assert r.status_code == 404, path
        assert r.json()["detail"] == "Organización no encontrada"
    r = client.get(f"{API}/orgs/no-existe-esta-liga", headers=admin_a.headers)
    assert r.status_code == 404
    assert r.json()["detail"] == "Organización no encontrada"
    r = client.post(
        f"{API}/orgs/{org_b.slug}/invitations",
        headers=admin_a.headers,
        json={"email": "x@x.com", "role": OrgRole.PLAYER},
    )
    assert r.status_code == 404


def test_cross_organization_ids_are_not_reachable(
    client: TestClient, db: Session
) -> None:
    """Un id de otra organización no sirve aunque se use en la ruta propia."""
    org_a = create_organization(db)
    org_b = create_organization(db)
    admin_a = create_member(db, client, org_a, OrgRole.ORG_ADMIN)
    member_b = create_member(db, client, org_b, OrgRole.PLAYER)
    r = client.get(f"{API}/orgs/{org_b.slug}", headers=member_b.headers)
    assert r.status_code == 200

    from app.services import organizations as service

    membership_b = service.list_members(db, org_b)[0]
    r = client.delete(
        f"{API}/orgs/{org_a.slug}/members/{membership_b.membership_id}",
        headers=admin_a.headers,
    )
    assert r.status_code == 404


def test_anonymous_cannot_access(client: TestClient, db: Session) -> None:
    organization = create_organization(db)
    r = client.get(f"{API}/orgs/{organization.slug}")
    assert r.status_code == 401


def test_non_admin_roles_cannot_manage(client: TestClient, db: Session) -> None:
    organization = create_organization(db)
    scorekeeper = create_member(db, client, organization, OrgRole.SCOREKEEPER)
    for path in ["/members", "/invitations"]:
        r = client.get(
            f"{API}/orgs/{organization.slug}{path}", headers=scorekeeper.headers
        )
        assert r.status_code == 403, path
    r = client.patch(
        f"{API}/orgs/{organization.slug}",
        headers=scorekeeper.headers,
        json={"name": "Otra"},
    )
    assert r.status_code == 403


def test_org_admin_renames_organization(client: TestClient, db: Session) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    r = client.patch(
        f"{API}/orgs/{organization.slug}",
        headers=admin.headers,
        json={"name": "Liga Empresarial de Básquet"},
    )
    assert r.status_code == 200
    assert r.json()["name"] == "Liga Empresarial de Básquet"


def test_my_organizations(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    org_a = create_organization(db)
    org_b = create_organization(db)
    member = create_member(db, client, org_a, OrgRole.PLAYER)

    r = client.get(f"{API}/users/me/organizations", headers=member.headers)
    assert r.status_code == 200
    assert [(o["slug"], o["roles"]) for o in r.json()] == [(org_a.slug, ["player"])]

    r = client.get(f"{API}/users/me/organizations", headers=superuser_token_headers)
    slugs = {o["slug"] for o in r.json()}
    assert {org_a.slug, org_b.slug} <= slugs


# --- Miembros ----------------------------------------------------------------------


def test_list_and_remove_members(client: TestClient, db: Session) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    player = create_member(db, client, organization, OrgRole.PLAYER)

    r = client.get(f"{API}/orgs/{organization.slug}/members", headers=admin.headers)
    assert r.status_code == 200
    members = r.json()["data"]
    assert {m["email"] for m in members} == {admin.user.email, player.user.email}

    player_membership = next(m for m in members if m["email"] == player.user.email)
    r = client.delete(
        f"{API}/orgs/{organization.slug}/members/{player_membership['membership_id']}",
        headers=admin.headers,
    )
    assert r.status_code == 200
    r = client.get(f"{API}/orgs/{organization.slug}", headers=player.headers)
    assert r.status_code == 404


def test_cannot_remove_last_admin(client: TestClient, db: Session) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    r = client.get(f"{API}/orgs/{organization.slug}/members", headers=admin.headers)
    membership_id = r.json()["data"][0]["membership_id"]
    r = client.delete(
        f"{API}/orgs/{organization.slug}/members/{membership_id}",
        headers=admin.headers,
    )
    assert r.status_code == 409

    second = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    r = client.delete(
        f"{API}/orgs/{organization.slug}/members/{membership_id}",
        headers=second.headers,
    )
    assert r.status_code == 200


# --- Plan ----------------------------------------------------------------------------


def test_require_feature(client: TestClient, db: Session) -> None:
    """Las funciones de un plan se controlan con require_feature, no en cada ruta."""
    db.add(Plan(code="solo-sitio", name="Solo sitio", features=[Feature.PUBLIC_SITE]))
    db.commit()
    organization = create_organization(db)
    from app.models import OrganizationPlatformUpdate
    from app.services import organizations as service

    service.update_organization(
        db, organization, OrganizationPlatformUpdate(plan_code="solo-sitio")
    )
    member = create_member(db, client, organization, OrgRole.PLAYER)

    probe = FastAPI()

    @probe.get("/orgs/{org_slug}/sitio")
    def sitio(ctx: OrgContext = Depends(require_feature(Feature.PUBLIC_SITE))) -> str:
        return ctx.organization.slug

    @probe.get("/orgs/{org_slug}/en-vivo")
    def en_vivo(ctx: OrgContext = Depends(require_feature(Feature.LIVE))) -> str:
        return ctx.organization.slug

    with TestClient(probe) as probe_client:
        r = probe_client.get(f"/orgs/{organization.slug}/sitio", headers=member.headers)
        assert r.status_code == 200
        r = probe_client.get(
            f"/orgs/{organization.slug}/en-vivo", headers=member.headers
        )
        assert r.status_code == 403
