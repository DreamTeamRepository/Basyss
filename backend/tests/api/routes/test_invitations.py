"""Invitaciones: crear, reenviar, anular y aceptar."""

from collections.abc import Generator
from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.models import Invitation, OrgRole, get_datetime_utc
from app.services import organizations as service
from tests.utils.organization import create_member, create_organization, platform_admin
from tests.utils.utils import random_email

API = settings.API_V1_STR


@pytest.fixture(autouse=True)
def no_emails() -> Generator[MagicMock]:
    with patch("app.services.organizations.send_email") as mocked:
        yield mocked


def _invite(db: Session, email: str, role: OrgRole = OrgRole.SCOREKEEPER) -> tuple:
    organization = create_organization(db)
    invitation, token = service.invite(
        db,
        organization=organization,
        email=email,
        role=role,
        invited_by=platform_admin(db),
    )
    return organization, invitation, token


def test_org_admin_invites(
    client: TestClient, db: Session, no_emails: MagicMock
) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    email = random_email()
    r = client.post(
        f"{API}/orgs/{organization.slug}/invitations",
        headers=admin.headers,
        json={"email": email, "role": OrgRole.SCOREKEEPER},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "pending"
    assert "token" not in r.json()
    no_emails.assert_called_once()
    assert "planillero" in no_emails.call_args.kwargs["html_content"]

    r = client.get(f"{API}/orgs/{organization.slug}/invitations", headers=admin.headers)
    assert [i["email"] for i in r.json()["data"]] == [email]


def test_token_is_stored_hashed(db: Session) -> None:
    _, invitation, token = _invite(db, random_email())
    assert invitation.token_hash != token
    assert len(invitation.token_hash) == 64


def test_resend_revokes_previous(client: TestClient, db: Session) -> None:
    email = random_email()
    organization, first, first_token = _invite(db, email)
    second, _ = service.invite(
        db,
        organization=organization,
        email=email,
        role=OrgRole.SCOREKEEPER,
        invited_by=platform_admin(db),
    )
    db.refresh(first)
    assert first.revoked_at is not None
    r = client.get(f"{API}/invitations/{first_token}")
    assert r.json()["status"] == "revoked"


def test_cannot_invite_existing_role(client: TestClient, db: Session) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    r = client.post(
        f"{API}/orgs/{organization.slug}/invitations",
        headers=admin.headers,
        json={"email": admin.user.email, "role": OrgRole.ORG_ADMIN},
    )
    assert r.status_code == 409


def test_preview(client: TestClient, db: Session) -> None:
    email = random_email()
    organization, _, token = _invite(db, email)
    r = client.get(f"{API}/invitations/{token}")
    assert r.status_code == 200
    body = r.json()
    assert body["organization_slug"] == organization.slug
    assert body["email"] == email
    assert body["status"] == "pending"
    assert body["user_exists"] is False

    r = client.get(f"{API}/invitations/token-que-no-existe")
    assert r.status_code == 404


def test_new_user_accepts_and_gets_access(client: TestClient, db: Session) -> None:
    email = random_email()
    organization, _, token = _invite(db, email, OrgRole.SCOREKEEPER)

    r = client.post(f"{API}/invitations/{token}/accept", json={})
    assert r.status_code == 400  # faltan nombre y contraseña

    r = client.post(
        f"{API}/invitations/{token}/accept",
        json={"full_name": "Planillera Nueva", "password": "una-clave-larga"},
    )
    assert r.status_code == 200, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    r = client.get(f"{API}/orgs/{organization.slug}", headers=headers)
    assert r.status_code == 200
    assert r.json()["roles"] == ["scorekeeper"]

    # El link no sirve dos veces.
    r = client.post(
        f"{API}/invitations/{token}/accept",
        json={"full_name": "Otra", "password": "otra-clave-larga"},
    )
    assert r.status_code == 400


def test_existing_user_must_be_logged_in_as_that_email(
    client: TestClient, db: Session
) -> None:
    other_org = create_organization(db)
    existing = create_member(db, client, other_org, OrgRole.PLAYER)
    intruder = create_member(db, client, other_org, OrgRole.PLAYER)
    organization, _, token = _invite(db, existing.user.email, OrgRole.DELEGATE)

    r = client.get(f"{API}/invitations/{token}")
    assert r.json()["user_exists"] is True

    r = client.post(f"{API}/invitations/{token}/accept", json={})
    assert r.status_code == 403
    r = client.post(
        f"{API}/invitations/{token}/accept", json={}, headers=intruder.headers
    )
    assert r.status_code == 403

    r = client.post(
        f"{API}/invitations/{token}/accept", json={}, headers=existing.headers
    )
    assert r.status_code == 200
    r = client.get(f"{API}/orgs/{organization.slug}", headers=existing.headers)
    assert r.json()["roles"] == ["delegate"]


def test_expired_invitation(client: TestClient, db: Session) -> None:
    _, invitation, token = _invite(db, random_email())
    invitation.expires_at = get_datetime_utc() - timedelta(minutes=1)
    db.add(invitation)
    db.commit()
    assert client.get(f"{API}/invitations/{token}").json()["status"] == "expired"
    r = client.post(
        f"{API}/invitations/{token}/accept",
        json={"full_name": "Tarde", "password": "una-clave-larga"},
    )
    assert r.status_code == 400


def test_revoke(client: TestClient, db: Session) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    invitation, token = service.invite(
        db,
        organization=organization,
        email=random_email(),
        role=OrgRole.COACH,
        invited_by=admin.user,
    )
    url = f"{API}/orgs/{organization.slug}/invitations/{invitation.id}"
    assert client.delete(url, headers=admin.headers).status_code == 200
    assert client.delete(url, headers=admin.headers).status_code == 409
    r = client.post(
        f"{API}/invitations/{token}/accept",
        json={"full_name": "Nadie", "password": "una-clave-larga"},
    )
    assert r.status_code == 400

    other = create_organization(db)
    other_admin = create_member(db, client, other, OrgRole.ORG_ADMIN)
    r = client.delete(
        f"{API}/orgs/{other.slug}/invitations/{invitation.id}",
        headers=other_admin.headers,
    )
    assert r.status_code == 404


def test_emails_are_case_insensitive(db: Session) -> None:
    _, invitation, _ = _invite(db, "Persona@Ejemplo.COM")
    assert invitation.email == "persona@ejemplo.com"
    found = db.exec(
        select(Invitation).where(Invitation.email == "persona@ejemplo.com")
    ).first()
    assert found is not None
