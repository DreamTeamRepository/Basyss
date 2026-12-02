"""El prototipo sin email (#100): las invitaciones devuelven el link y no hay recuperación de
contraseña por email."""

from collections.abc import Generator
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import OrgRole
from tests.utils.organization import create_member, create_organization
from tests.utils.utils import random_email

API = settings.API_V1_STR


@pytest.fixture
def emails_off(monkeypatch: pytest.MonkeyPatch) -> Generator[MagicMock]:
    monkeypatch.setattr(settings, "SMTP_HOST", None)
    with patch("app.services.organizations.send_email") as mocked:
        yield mocked


@pytest.fixture
def emails_on() -> Generator[MagicMock]:
    assert settings.emails_enabled  # el .env de los tests configura Mailpit
    with patch("app.services.organizations.send_email") as mocked:
        yield mocked


def _token(link: str) -> str:
    assert link.startswith(f"{settings.FRONTEND_HOST}/invitacion?token=")
    return parse_qs(urlparse(link).query)["token"][0]


@pytest.mark.usefixtures("emails_off")
def test_settings_say_if_emails_are_on(client: TestClient) -> None:
    r = client.get(f"{API}/utils/settings/")
    assert r.status_code == 200
    assert r.json() == {"emails_enabled": False}


@pytest.mark.usefixtures("emails_on")
def test_settings_with_emails(client: TestClient) -> None:
    assert client.get(f"{API}/utils/settings/").json() == {"emails_enabled": True}


def test_invitation_returns_link_without_email(
    client: TestClient, db: Session, emails_off: MagicMock
) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    r = client.post(
        f"{API}/orgs/{organization.slug}/invitations",
        headers=admin.headers,
        json={"email": random_email(), "role": OrgRole.SCOREKEEPER},
    )
    assert r.status_code == 200, r.text
    emails_off.assert_not_called()

    # El link sirve: es el de la invitación, pendiente
    token = _token(r.json()["link"])
    preview = client.get(f"{API}/invitations/{token}")
    assert preview.status_code == 200
    assert preview.json()["status"] == "pending"
    assert preview.json()["organization_name"] == organization.name


def test_invitation_has_no_link_with_email(
    client: TestClient, db: Session, emails_on: MagicMock
) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    r = client.post(
        f"{API}/orgs/{organization.slug}/invitations",
        headers=admin.headers,
        json={"email": random_email(), "role": OrgRole.SCOREKEEPER},
    )
    assert r.status_code == 200
    assert r.json()["link"] is None
    emails_on.assert_called_once()


@pytest.mark.usefixtures("emails_off")
def test_link_only_for_admins_of_that_organization(
    client: TestClient, db: Session
) -> None:
    org_a = create_organization(db)
    org_b = create_organization(db)
    admin_b = create_member(db, client, org_b, OrgRole.ORG_ADMIN)
    delegate_a = create_member(db, client, org_a, OrgRole.DELEGATE)
    body = {"email": random_email(), "role": OrgRole.SCOREKEEPER}

    r = client.post(
        f"{API}/orgs/{org_a.slug}/invitations", headers=admin_b.headers, json=body
    )
    assert r.status_code == 404
    r = client.post(
        f"{API}/orgs/{org_a.slug}/invitations", headers=delegate_a.headers, json=body
    )
    assert r.status_code == 403
    assert "link" not in r.json()


def test_claim_invitation_returns_link_without_email(
    client: TestClient, db: Session, emails_off: MagicMock
) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    r = client.post(
        f"{API}/orgs/{organization.slug}/people",
        headers=admin.headers,
        json={
            "first_name": "Lucía",
            "last_name": "Sin Email",
            "birth_date": "1992-07-10",
            "document_type": "dni",
            "document_number": "42345678",
            "roles": ["player"],
        },
    )
    assert r.status_code == 200, r.text
    person_id = r.json()["person_id"]

    r = client.post(
        f"{API}/orgs/{organization.slug}/people/{person_id}/claim-invitation",
        headers=admin.headers,
        json={"email": random_email()},
    )
    assert r.status_code == 200, r.text
    assert (
        client.get(f"{API}/invitations/{_token(r.json()['link'])}").status_code == 200
    )
    emails_off.assert_not_called()


@pytest.mark.usefixtures("emails_off")
def test_password_recovery_unavailable_without_email(client: TestClient) -> None:
    r = client.post(f"{API}/password-recovery/{settings.FIRST_SUPERUSER}")
    assert r.status_code == 503
    assert "administrador de la plataforma" in r.json()["detail"]


@pytest.mark.usefixtures("emails_off")
def test_test_email_unavailable_without_email(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    r = client.post(
        f"{API}/utils/test-email/",
        headers=superuser_token_headers,
        params={"email_to": random_email()},
    )
    assert r.status_code == 503
