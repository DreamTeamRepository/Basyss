"""Personas únicas en la plataforma (ADR 0006)."""

from collections.abc import Generator
from datetime import date
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.models import OrgRole, Person, PersonMerge
from app.services import organizations as org_service
from tests.utils.organization import create_member, create_organization
from tests.utils.utils import random_email

API = settings.API_V1_STR
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
_dni_counter = iter(range(30_000_000, 40_000_000))


@pytest.fixture(autouse=True)
def no_emails() -> Generator[MagicMock]:
    with patch("app.services.organizations.send_email") as mocked:
        yield mocked


def new_dni() -> str:
    return str(next(_dni_counter))


def player_data(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "first_name": "Nicolás",
        "last_name": "Gerbaudo",
        "birth_date": "1990-05-04",
        "document_type": "dni",
        "document_number": new_dni(),
        "roles": ["player"],
        "contact_phone": "3534 123456",
    }
    data.update(overrides)
    return data


@pytest.fixture
def org_admin(client: TestClient, db: Session) -> tuple[str, dict[str, str]]:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    return organization.slug, admin.headers


def create(client: TestClient, slug: str, headers: dict[str, str], **kw: Any) -> Any:
    r = client.post(
        f"{API}/orgs/{slug}/people", headers=headers, json=player_data(**kw)
    )
    assert r.status_code == 200, r.text
    return r.json()


# --- Alta y validaciones ---------------------------------------------------------------


def test_create_player(
    client: TestClient, org_admin: tuple[str, dict[str, str]]
) -> None:
    slug, headers = org_admin
    body = create(client, slug, headers, document_number="30.123.457")
    assert body["document_number"] == "30123457"
    assert body["roles"] == ["player"]
    assert body["is_minor"] is False
    assert body["needs_consent"] is False
    assert body["can_edit_identity"] is True
    assert body["claimed"] is False


@pytest.mark.parametrize(
    "overrides",
    [
        {"document_type": None, "document_number": None},
        {"document_number": None},
        {"birth_date": None},
        {"document_number": "12"},
        {"document_type": "passport", "document_number": "AB-?"},
        {"roles": []},
        # Documento y nacimiento son obligatorios para cualquier rol.
        {"roles": ["coach"], "document_type": None, "document_number": None},
        {"roles": ["referee"], "birth_date": None},
    ],
)
def test_identity_validations(
    client: TestClient, org_admin: tuple[str, dict[str, str]], overrides: dict[str, Any]
) -> None:
    slug, headers = org_admin
    r = client.post(
        f"{API}/orgs/{slug}/people", headers=headers, json=player_data(**overrides)
    )
    assert r.status_code == 422


def test_same_person_with_several_roles(
    client: TestClient, org_admin: tuple[str, dict[str, str]]
) -> None:
    slug, headers = org_admin
    body = create(client, slug, headers, roles=["coach"])
    r = client.patch(
        f"{API}/orgs/{slug}/people/{body['person_id']}",
        headers=headers,
        json={"roles": ["coach", "player"]},
    )
    assert r.status_code == 200
    assert r.json()["roles"] == ["coach", "player"]


def test_same_document_twice_in_same_org(
    client: TestClient, org_admin: tuple[str, dict[str, str]]
) -> None:
    slug, headers = org_admin
    dni = new_dni()
    create(client, slug, headers, document_number=dni)
    r = client.post(
        f"{API}/orgs/{slug}/people",
        headers=headers,
        json=player_data(document_number=dni),
    )
    assert r.status_code == 409


# --- Persona única entre organizaciones -------------------------------------------------


def test_same_document_in_two_orgs_is_one_person(
    client: TestClient, db: Session
) -> None:
    org_a = create_organization(db)
    org_b = create_organization(db)
    admin_a = create_member(db, client, org_a, OrgRole.ORG_ADMIN)
    admin_b = create_member(db, client, org_b, OrgRole.ORG_ADMIN)
    dni = new_dni()

    in_a = create(
        client, org_a.slug, admin_a.headers, document_number=dni, contact_phone="111"
    )
    in_b = create(
        client,
        org_b.slug,
        admin_b.headers,
        document_number=dni,
        first_name="Nico",
        contact_phone="222",
    )
    assert in_b["person_id"] == in_a["person_id"]
    # Se conserva la identidad existente; los datos privados son de cada organización.
    assert in_b["first_name"] == "Nicolás"
    assert in_b["contact_phone"] == "222"
    r = client.get(
        f"{API}/orgs/{org_a.slug}/people/{in_a['person_id']}", headers=admin_a.headers
    )
    assert r.json()["contact_phone"] == "111"
    # Ahora ninguna de las dos puede editar la identidad: hay que pedir una corrección.
    assert in_b["can_edit_identity"] is False
    r = client.patch(
        f"{API}/orgs/{org_a.slug}/people/{in_a['person_id']}",
        headers=admin_a.headers,
        json={"first_name": "Nico"},
    )
    assert r.status_code == 403
    # Lo privado sí se puede editar.
    r = client.patch(
        f"{API}/orgs/{org_a.slug}/people/{in_a['person_id']}",
        headers=admin_a.headers,
        json={"contact_phone": "333", "contact_email": "nico@ejemplo.com"},
    )
    assert r.status_code == 200
    assert r.json()["contact_email"] == "nico@ejemplo.com"


def test_cross_organization_person_is_not_found(
    client: TestClient, db: Session
) -> None:
    org_a = create_organization(db)
    org_b = create_organization(db)
    admin_a = create_member(db, client, org_a, OrgRole.ORG_ADMIN)
    admin_b = create_member(db, client, org_b, OrgRole.ORG_ADMIN)
    in_b = create(client, org_b.slug, admin_b.headers)
    person_id = in_b["person_id"]

    for method, path in [
        ("get", f"/orgs/{org_a.slug}/people/{person_id}"),
        ("patch", f"/orgs/{org_a.slug}/people/{person_id}"),
        ("delete", f"/orgs/{org_a.slug}/people/{person_id}"),
        ("post", f"/orgs/{org_a.slug}/people/{person_id}/consent"),
    ]:
        kwargs: dict[str, Any] = {"headers": admin_a.headers}
        if method in ("patch", "post"):
            kwargs["json"] = {"guardian_name": "X", "contact_phone": "1"}
        r = getattr(client, method)(f"{API}{path}", **kwargs)
        assert r.status_code == 404, (method, path)
    r = client.get(f"{API}/orgs/{org_b.slug}/people", headers=admin_a.headers)
    assert r.status_code == 404


def test_roles_and_private_data(client: TestClient, db: Session) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    scorekeeper = create_member(db, client, organization, OrgRole.SCOREKEEPER)
    player = create_member(db, client, organization, OrgRole.PLAYER)
    created = create(client, organization.slug, admin.headers)

    r = client.get(
        f"{API}/orgs/{organization.slug}/people", headers=scorekeeper.headers
    )
    assert r.status_code == 200
    seen = r.json()["data"][0]
    assert seen["document_number"] is None
    assert seen["contact_phone"] is None
    r = client.post(
        f"{API}/orgs/{organization.slug}/people",
        headers=scorekeeper.headers,
        json=player_data(),
    )
    assert r.status_code == 403
    r = client.get(f"{API}/orgs/{organization.slug}/people", headers=player.headers)
    assert r.status_code == 403
    assert created["document_number"] is not None


def test_list_filters(
    client: TestClient, org_admin: tuple[str, dict[str, str]]
) -> None:
    slug, headers = org_admin
    create(client, slug, headers, last_name="Martoglio")
    create(
        client,
        slug,
        headers,
        last_name="Romero",
        roles=["referee"],
    )
    r = client.get(f"{API}/orgs/{slug}/people?role=referee", headers=headers)
    assert [p["last_name"] for p in r.json()["data"]] == ["Romero"]
    r = client.get(f"{API}/orgs/{slug}/people?q=marto", headers=headers)
    assert [p["last_name"] for p in r.json()["data"]] == ["Martoglio"]


def test_remove_from_organization(
    client: TestClient, org_admin: tuple[str, dict[str, str]], db: Session
) -> None:
    slug, headers = org_admin
    created = create(client, slug, headers)
    r = client.delete(
        f"{API}/orgs/{slug}/people/{created['person_id']}", headers=headers
    )
    assert r.status_code == 200
    r = client.get(f"{API}/orgs/{slug}/people/{created['person_id']}", headers=headers)
    assert r.status_code == 404
    # La persona sigue existiendo en la plataforma.
    assert db.get(Person, created["person_id"]) is not None


def test_update_identity_while_owned(
    client: TestClient, org_admin: tuple[str, dict[str, str]]
) -> None:
    slug, headers = org_admin
    first = create(client, slug, headers)
    second = create(client, slug, headers)
    url = f"{API}/orgs/{slug}/people/{first['person_id']}"
    r = client.patch(
        url, headers=headers, json={"first_name": "Nico", "roles": ["player", "coach"]}
    )
    assert r.status_code == 200
    assert r.json()["first_name"] == "Nico"
    assert r.json()["roles"] == ["coach", "player"]
    r = client.patch(
        url,
        headers=headers,
        json={"document_type": "dni", "document_number": second["document_number"]},
    )
    assert r.status_code == 409


# --- Menores ---------------------------------------------------------------------------


def test_minor_needs_consent(
    client: TestClient, org_admin: tuple[str, dict[str, str]]
) -> None:
    slug, headers = org_admin
    birth = date.today().replace(year=date.today().year - 14)
    minor = create(client, slug, headers, birth_date=birth.isoformat())
    assert minor["is_minor"] is True
    assert minor["needs_consent"] is True

    url = f"{API}/orgs/{slug}/people/{minor['person_id']}/consent"
    r = client.post(url, headers=headers, json={"guardian_name": "Laura Gerbaudo"})
    assert r.status_code == 200
    assert r.json()["needs_consent"] is False
    assert r.json()["guardian_name"] == "Laura Gerbaudo"
    assert r.json()["guardian_consent_at"] is not None

    r = client.delete(url, headers=headers)
    assert r.json()["needs_consent"] is True


# --- Foto ------------------------------------------------------------------------------


def test_photo(client: TestClient, org_admin: tuple[str, dict[str, str]]) -> None:
    slug, headers = org_admin
    created = create(client, slug, headers)
    url = f"{API}/orgs/{slug}/people/{created['person_id']}/photo"

    r = client.put(url, headers=headers, files={"file": ("foto.png", PNG, "image/png")})
    assert r.status_code == 200, r.text
    photo_url = r.json()["photo_url"]
    assert photo_url.startswith("/media/people/") and photo_url.endswith(".png")
    assert client.get(photo_url).content == PNG

    # Otra foto reemplaza a la anterior.
    r = client.put(url, headers=headers, files={"file": ("f.png", PNG, "image/png")})
    assert r.json()["photo_url"] != photo_url
    assert client.get(photo_url).status_code == 404

    r = client.put(
        url, headers=headers, files={"file": ("x.png", b"no es imagen", "image/png")}
    )
    assert r.status_code == 400
    big = PNG + b"\x00" * (5 * 1024 * 1024)
    r = client.put(url, headers=headers, files={"file": ("big.png", big, "image/png")})
    assert r.status_code == 400

    r = client.delete(url, headers=headers)
    assert r.json()["photo_url"] is None


def test_photo_locked_when_shared(client: TestClient, db: Session) -> None:
    org_a = create_organization(db)
    org_b = create_organization(db)
    admin_a = create_member(db, client, org_a, OrgRole.ORG_ADMIN)
    admin_b = create_member(db, client, org_b, OrgRole.ORG_ADMIN)
    dni = new_dni()
    created = create(client, org_a.slug, admin_a.headers, document_number=dni)
    create(client, org_b.slug, admin_b.headers, document_number=dni)
    url = f"{API}/orgs/{org_a.slug}/people/{created['person_id']}/photo"
    r = client.put(
        url, headers=admin_a.headers, files={"file": ("f.png", PNG, "image/png")}
    )
    assert r.status_code == 403
    assert client.delete(url, headers=admin_a.headers).status_code == 403


# --- Correcciones -----------------------------------------------------------------------


def test_correction_flow(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    org_a = create_organization(db)
    org_b = create_organization(db)
    admin_a = create_member(db, client, org_a, OrgRole.ORG_ADMIN)
    admin_b = create_member(db, client, org_b, OrgRole.ORG_ADMIN)
    dni = new_dni()
    created = create(client, org_a.slug, admin_a.headers, document_number=dni)
    create(client, org_b.slug, admin_b.headers, document_number=dni)
    person_id = created["person_id"]

    url = f"{API}/orgs/{org_b.slug}/people/{person_id}/corrections"
    assert (
        client.post(url, headers=admin_b.headers, json={"changes": {}}).status_code
        == 422
    )
    r = client.post(
        url,
        headers=admin_b.headers,
        json={"changes": {"birth_date": "1991-05-04"}, "note": "Está mal el año"},
    )
    assert r.status_code == 200
    correction_id = r.json()["id"]

    r = client.get(f"{API}/platform/corrections", headers=superuser_token_headers)
    listed = next(c for c in r.json()["data"] if c["id"] == correction_id)
    assert listed["person"]["id"] == person_id
    assert listed["person"]["birth_date"] == "1990-05-04"
    assert listed["organization_name"] == org_b.name
    r = client.get(f"{API}/platform/corrections", headers=admin_b.headers)
    assert r.status_code == 403

    resolve = f"{API}/platform/corrections/{correction_id}/resolve"
    r = client.post(resolve, headers=superuser_token_headers, json={"approved": True})
    assert r.status_code == 200 and r.json()["approved"] is True
    r = client.post(resolve, headers=superuser_token_headers, json={"approved": True})
    assert r.status_code == 409
    r = client.get(
        f"{API}/orgs/{org_a.slug}/people/{person_id}", headers=admin_a.headers
    )
    assert r.json()["birth_date"] == "1991-05-04"

    r = client.post(
        url, headers=admin_b.headers, json={"changes": {"first_name": "Otro"}}
    )
    rejected = r.json()["id"]
    r = client.post(
        f"{API}/platform/corrections/{rejected}/resolve",
        headers=superuser_token_headers,
        json={"approved": False},
    )
    assert r.json()["approved"] is False
    r = client.get(
        f"{API}/orgs/{org_a.slug}/people/{person_id}", headers=admin_a.headers
    )
    assert r.json()["first_name"] == "Nicolás"
    r = client.get(
        f"{API}/platform/corrections?pending_only=false",
        headers=superuser_token_headers,
    )
    assert {correction_id, rejected} <= {c["id"] for c in r.json()["data"]}
    r = client.post(
        f"{API}/platform/corrections/00000000-0000-0000-0000-000000000000/resolve",
        headers=superuser_token_headers,
        json={"approved": True},
    )
    assert r.status_code == 404


# --- Plataforma: búsqueda, edición y fusión -------------------------------------------------


def test_platform_search_and_update(
    client: TestClient,
    org_admin: tuple[str, dict[str, str]],
    superuser_token_headers: dict[str, str],
    normal_user_token_headers: dict[str, str],
) -> None:
    slug, headers = org_admin
    created = create(client, slug, headers, last_name="Barbarini")
    r = client.get(f"{API}/platform/people?q=barbar", headers=superuser_token_headers)
    found = [p for p in r.json()["data"] if p["id"] == created["person_id"]]
    assert found and found[0]["organization_count"] == 1
    r = client.get(f"{API}/platform/people", headers=normal_user_token_headers)
    assert r.status_code == 403

    r = client.patch(
        f"{API}/platform/people/{created['person_id']}",
        headers=superuser_token_headers,
        json={"last_name": "Barbarini Paz"},
    )
    assert r.status_code == 200 and r.json()["last_name"] == "Barbarini Paz"
    r = client.patch(
        f"{API}/platform/people/00000000-0000-0000-0000-000000000000",
        headers=superuser_token_headers,
        json={"last_name": "X"},
    )
    assert r.status_code == 404


def test_merge(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    """Dos personas cargadas con documentos distintos por error son la misma."""
    org_a = create_organization(db)
    org_b = create_organization(db)
    admin_a = create_member(db, client, org_a, OrgRole.ORG_ADMIN)
    admin_b = create_member(db, client, org_b, OrgRole.ORG_ADMIN)
    target = create(client, org_a.slug, admin_a.headers, roles=["player"])
    source_in_a = create(
        client,
        org_a.slug,
        admin_a.headers,
        roles=["coach"],
        contact_phone=None,
        contact_email="coach@ejemplo.com",
    )
    source_id = source_in_a["person_id"]
    db_source = db.get(Person, source_id)
    assert db_source
    source_document = db_source.document_number
    create(
        client,
        org_b.slug,
        admin_b.headers,
        document_type=db_source.document_type,
        document_number=db_source.document_number,
    )

    r = client.post(
        f"{API}/platform/people/merge",
        headers=superuser_token_headers,
        json={"source_person_id": source_id, "target_person_id": source_id},
    )
    assert r.status_code == 422
    r = client.post(
        f"{API}/platform/people/merge",
        headers=superuser_token_headers,
        json={"source_person_id": source_id, "target_person_id": target["person_id"]},
    )
    assert r.status_code == 200, r.text
    assert r.json()["organization_count"] == 2

    db.expire_all()
    assert db.get(Person, source_id) is None
    log = db.exec(
        select(PersonMerge).where(PersonMerge.source_person_id == source_id)
    ).one()
    assert log.source_snapshot["document_number"] == source_document

    r = client.get(
        f"{API}/orgs/{org_a.slug}/people/{target['person_id']}", headers=admin_a.headers
    )
    assert r.json()["roles"] == ["coach", "player"]
    assert r.json()["contact_email"] == "coach@ejemplo.com"
    r = client.get(
        f"{API}/orgs/{org_b.slug}/people/{target['person_id']}", headers=admin_b.headers
    )
    assert r.status_code == 200

    r = client.post(
        f"{API}/platform/people/merge",
        headers=superuser_token_headers,
        json={
            "source_person_id": "00000000-0000-0000-0000-000000000000",
            "target_person_id": target["person_id"],
        },
    )
    assert r.status_code == 404


# --- Reclamo --------------------------------------------------------------------------------


def test_claim_person(client: TestClient, db: Session, no_emails: MagicMock) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    created = create(client, organization.slug, admin.headers)
    person_id = created["person_id"]
    email = random_email()

    r = client.post(
        f"{API}/orgs/{organization.slug}/people/{person_id}/claim-invitation",
        headers=admin.headers,
        json={"email": email},
    )
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "player"
    invitation_id = r.json()["id"]

    # El token viaja solo en el email: lo tomamos del mock.
    html = no_emails.call_args.kwargs["html_content"]
    token = html.split("/invitacion?token=")[1].split('"')[0]
    r = client.post(
        f"{API}/invitations/{token}/accept",
        json={"full_name": "Nicolás Gerbaudo", "password": "una-clave-larga"},
    )
    assert r.status_code == 200, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    r = client.get(f"{API}/users/me/person", headers=headers)
    assert r.status_code == 200 and r.json()["id"] == person_id and r.json()["claimed"]
    r = client.patch(
        f"{API}/users/me/person", headers=headers, json={"first_name": "Nico"}
    )
    assert r.json()["first_name"] == "Nico"
    r = client.patch(
        f"{API}/users/me/person",
        headers=headers,
        json={"document_type": "dni", "document_number": new_dni()},
    )
    assert r.status_code == 403

    # Ya reclamada: la organización no edita su identidad ni puede volver a invitar.
    r = client.get(
        f"{API}/orgs/{organization.slug}/people/{person_id}", headers=admin.headers
    )
    assert r.json()["claimed"] is True and r.json()["can_edit_identity"] is False
    r = client.post(
        f"{API}/orgs/{organization.slug}/people/{person_id}/claim-invitation",
        headers=admin.headers,
        json={"email": random_email()},
    )
    assert r.status_code == 409
    assert invitation_id


def test_claim_conflicts(client: TestClient, db: Session) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    first = create(client, organization.slug, admin.headers)
    second = create(client, organization.slug, admin.headers)
    member = create_member(db, client, organization, OrgRole.PLAYER)

    _, token_first = org_service.invite(
        db,
        organization=db.get(type(organization), organization.id) or organization,
        email=member.user.email,
        role=OrgRole.PLAYER,
        invited_by=admin.user,
        person_id=first["person_id"],
    )
    r = client.post(
        f"{API}/invitations/{token_first}/accept", json={}, headers=member.headers
    )
    assert r.status_code == 200, r.text

    # La misma cuenta no puede reclamar otra persona.
    _, token_second = org_service.invite(
        db,
        organization=organization,
        email=member.user.email,
        role=OrgRole.PLAYER,
        invited_by=admin.user,
        person_id=second["person_id"],
    )
    r = client.post(
        f"{API}/invitations/{token_second}/accept", json={}, headers=member.headers
    )
    assert r.status_code == 409

    # Una persona ya reclamada no la reclama una cuenta nueva.
    _, token_third = org_service.invite(
        db,
        organization=organization,
        email=random_email(),
        role=OrgRole.PLAYER,
        invited_by=admin.user,
        person_id=first["person_id"],
    )
    r = client.post(
        f"{API}/invitations/{token_third}/accept",
        json={"full_name": "Impostor", "password": "una-clave-larga"},
    )
    assert r.status_code == 409

    r = client.get(f"{API}/users/me/person", headers=admin.headers)
    assert r.status_code == 404
    r = client.patch(
        f"{API}/users/me/person", headers=admin.headers, json={"first_name": "X"}
    )
    assert r.status_code == 404


def test_merge_conflict_when_both_claimed(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    one = create(client, organization.slug, admin.headers)
    two = create(client, organization.slug, admin.headers)
    for created in (one, two):
        member = create_member(db, client, organization, OrgRole.PLAYER)
        person = db.get(Person, created["person_id"])
        assert person
        person.user_id = member.user.id
        db.add(person)
    db.commit()
    r = client.post(
        f"{API}/platform/people/merge",
        headers=superuser_token_headers,
        json={
            "source_person_id": one["person_id"],
            "target_person_id": two["person_id"],
        },
    )
    assert r.status_code == 409
