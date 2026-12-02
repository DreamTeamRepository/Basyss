"""Reenviar una invitación (E3.15): de miembro, de delegado de un equipo y de reclamo."""

import uuid
from collections.abc import Generator
from datetime import timedelta
from typing import Any
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import Invitation, Organization, OrgRole, get_datetime_utc
from app.services import organizations as service
from tests.utils.organization import Member, create_member, create_organization
from tests.utils.utils import random_email

API = settings.API_V1_STR
PASSWORD = "una-clave-larga"


@pytest.fixture(autouse=True)
def sent_emails() -> Generator[MagicMock]:
    with patch("app.services.organizations.send_email") as mocked:
        yield mocked


@pytest.fixture
def organization(db: Session) -> Organization:
    return create_organization(db)


@pytest.fixture
def admin(client: TestClient, db: Session, organization: Organization) -> Member:
    return create_member(db, client, organization, OrgRole.ORG_ADMIN)


def token_from_email(sent_emails: MagicMock) -> str:
    """El token en claro no se guarda: sale del link del último email."""
    html = sent_emails.call_args.kwargs["html_content"]
    start = html.index("invitacion?token=") + len("invitacion?token=")
    return str(html[start : html.index('"', start)])


def resend(
    client: TestClient, organization: Organization, member: Member, invitation_id: Any
) -> Any:
    return client.post(
        f"{API}/orgs/{organization.slug}/invitations/{invitation_id}/resend",
        headers=member.headers,
    )


def invite(
    client: TestClient,
    organization: Organization,
    admin: Member,
    email: str,
    role: OrgRole = OrgRole.SCOREKEEPER,
) -> Any:
    r = client.post(
        f"{API}/orgs/{organization.slug}/invitations",
        headers=admin.headers,
        json={"email": email, "role": role},
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_resend_renews_expiry_and_token(
    client: TestClient,
    db: Session,
    organization: Organization,
    admin: Member,
    sent_emails: MagicMock,
) -> None:
    email = random_email()
    created = invite(client, organization, admin, email)
    first_token = token_from_email(sent_emails)
    first_html = sent_emails.call_args.kwargs["html_content"]
    # Que falte poco para que venza.
    invitation = db.get(Invitation, uuid.UUID(created["id"]))
    assert invitation
    invitation.expires_at = get_datetime_utc() + timedelta(hours=1)
    db.add(invitation)
    db.commit()
    sent_emails.reset_mock()

    r = resend(client, organization, admin, created["id"])
    assert r.status_code == 200, r.text
    body = r.json()
    # Es la misma invitación, pendiente, con el vencimiento renovado.
    assert body["id"] == created["id"]
    assert body["email"] == email
    assert body["status"] == "pending"
    assert body["link"] is None  # con email, el link solo viaja por email
    assert body["created_at"] == created["created_at"]
    db.refresh(invitation)
    remaining = invitation.expires_at - get_datetime_utc()
    assert remaining > timedelta(days=settings.INVITATION_EXPIRE_DAYS - 1)

    # Vuelve a mandar el mismo email, con un link nuevo; el anterior deja de servir.
    sent_emails.assert_called_once()
    assert sent_emails.call_args.kwargs["email_to"] == email
    assert "planillero" in sent_emails.call_args.kwargs["html_content"]
    new_token = token_from_email(sent_emails)
    assert new_token != first_token
    assert sent_emails.call_args.kwargs["html_content"] == first_html.replace(
        first_token, new_token
    )
    assert client.get(f"{API}/invitations/{first_token}").status_code == 404
    preview = client.get(f"{API}/invitations/{new_token}").json()
    assert preview["status"] == "pending"

    # Sigue siendo una sola invitación en la lista.
    r = client.get(f"{API}/orgs/{organization.slug}/invitations", headers=admin.headers)
    assert [i["id"] for i in r.json()["data"]] == [created["id"]]

    r = client.post(
        f"{API}/invitations/{new_token}/accept",
        json={"full_name": "Planillera", "password": PASSWORD},
    )
    assert r.status_code == 200, r.text


def test_resend_an_expired_invitation(
    client: TestClient,
    db: Session,
    organization: Organization,
    admin: Member,
    sent_emails: MagicMock,
) -> None:
    created = invite(client, organization, admin, random_email())
    invitation = db.get(Invitation, uuid.UUID(created["id"]))
    assert invitation
    invitation.expires_at = get_datetime_utc() - timedelta(minutes=1)
    db.add(invitation)
    db.commit()
    r = client.get(f"{API}/orgs/{organization.slug}/invitations", headers=admin.headers)
    assert r.json()["data"][0]["status"] == "expired"

    r = resend(client, organization, admin, created["id"])
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "pending"
    token = token_from_email(sent_emails)
    assert client.get(f"{API}/invitations/{token}").json()["status"] == "pending"


def test_resent_team_delegate_invitation_assigns_the_team(
    client: TestClient,
    organization: Organization,
    admin: Member,
    sent_emails: MagicMock,
) -> None:
    r = client.post(
        f"{API}/orgs/{organization.slug}/teams",
        headers=admin.headers,
        json={"name": "Maxikiosco Tato", "short_name": "MKT"},
    )
    team = r.json()
    email = random_email()
    r = client.post(
        f"{API}/orgs/{organization.slug}/teams/{team['id']}/delegate-invitations",
        headers=admin.headers,
        json={"email": email},
    )
    invitation = r.json()["invitation"]
    first_token = token_from_email(sent_emails)
    sent_emails.reset_mock()

    r = resend(client, organization, admin, invitation["id"])
    assert r.status_code == 200, r.text
    assert (r.json()["team_id"], r.json()["team_name"]) == (
        team["id"],
        "Maxikiosco Tato",
    )
    sent_emails.assert_called_once()
    assert (
        "delegado del equipo Maxikiosco Tato"
        in sent_emails.call_args.kwargs["html_content"]
    )
    token = token_from_email(sent_emails)
    assert token != first_token

    r = client.post(
        f"{API}/invitations/{token}/accept",
        json={"full_name": "Lucía Delegada", "password": PASSWORD},
    )
    assert r.status_code == 200, r.text
    r = client.get(
        f"{API}/orgs/{organization.slug}/teams/{team['id']}", headers=admin.headers
    )
    assert [d["email"] for d in r.json()["delegates"]] == [email]


def test_resend_claim_invitation(
    client: TestClient,
    organization: Organization,
    admin: Member,
    sent_emails: MagicMock,
) -> None:
    r = client.post(
        f"{API}/orgs/{organization.slug}/people",
        headers=admin.headers,
        json={
            "first_name": "Nicolás",
            "last_name": "Gerbaudo",
            "birth_date": "1990-05-01",
            "document_type": "dni",
            "document_number": str(uuid.uuid4().int)[:8],
            "roles": ["player"],
        },
    )
    assert r.status_code == 200, r.text
    person_id = r.json()["person_id"]
    claim_url = f"{API}/orgs/{organization.slug}/people/{person_id}/claim-invitation"
    first = client.post(
        claim_url, headers=admin.headers, json={"email": random_email()}
    ).json()
    # Otra invitación a reclamar la misma persona, con otro email.
    second = client.post(
        claim_url, headers=admin.headers, json={"email": random_email()}
    ).json()
    sent_emails.reset_mock()

    r = resend(client, organization, admin, first["id"])
    assert r.status_code == 200, r.text
    token = token_from_email(sent_emails)
    r = client.post(
        f"{API}/invitations/{token}/accept",
        json={"full_name": "Nicolás Gerbaudo", "password": PASSWORD},
    )
    assert r.status_code == 200, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get(f"{API}/users/me/person", headers=headers).json()["claimed"]

    # La otra ya no tiene sentido: la persona ya fue reclamada.
    r = resend(client, organization, admin, second["id"])
    assert r.status_code == 409
    assert r.json()["detail"] == "Esa persona ya fue reclamada"


def test_only_admin_resends(
    client: TestClient, db: Session, organization: Organization, admin: Member
) -> None:
    created = invite(client, organization, admin, random_email())
    for role in (OrgRole.SCOREKEEPER, OrgRole.DELEGATE):
        member = create_member(db, client, organization, role)
        r = resend(client, organization, member, created["id"])
        assert r.status_code == 403


def test_resend_across_organizations_is_not_found(
    client: TestClient, db: Session, organization: Organization, admin: Member
) -> None:
    created = invite(client, organization, admin, random_email())
    other = create_organization(db)
    other_admin = create_member(db, client, other, OrgRole.ORG_ADMIN)
    r = resend(client, other, other_admin, created["id"])
    assert r.status_code == 404
    r = resend(client, organization, admin, uuid.uuid4())
    assert r.status_code == 404


def test_cannot_resend_accepted_or_revoked(
    client: TestClient,
    organization: Organization,
    admin: Member,
    sent_emails: MagicMock,
) -> None:
    accepted = invite(client, organization, admin, random_email())
    r = client.post(
        f"{API}/invitations/{token_from_email(sent_emails)}/accept",
        json={"full_name": "Ya aceptó", "password": PASSWORD},
    )
    assert r.status_code == 200, r.text
    r = resend(client, organization, admin, accepted["id"])
    assert r.status_code == 409
    assert r.json()["detail"] == "La invitación ya fue aceptada"

    revoked = invite(client, organization, admin, random_email())
    r = client.delete(
        f"{API}/orgs/{organization.slug}/invitations/{revoked['id']}",
        headers=admin.headers,
    )
    assert r.status_code == 200
    sent_emails.reset_mock()
    r = resend(client, organization, admin, revoked["id"])
    assert r.status_code == 409
    sent_emails.assert_not_called()


def test_cannot_resend_when_the_role_is_already_there(
    client: TestClient,
    db: Session,
    organization: Organization,
    admin: Member,
) -> None:
    """Si mientras tanto le dieron el rol por otro lado, no hay nada que aceptar."""
    existing = create_member(db, client, organization)
    created = invite(client, organization, admin, existing.user.email, OrgRole.COACH)
    service.add_membership(
        db, organization=organization, user=existing.user, role=OrgRole.COACH
    )
    r = resend(client, organization, admin, created["id"])
    assert r.status_code == 409


def test_resend_without_email_returns_the_link(
    client: TestClient,
    organization: Organization,
    admin: Member,
    sent_emails: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "SMTP_HOST", None)
    created = invite(client, organization, admin, random_email())
    first_token = parse_qs(urlparse(created["link"]).query)["token"][0]

    r = resend(client, organization, admin, created["id"])
    assert r.status_code == 200, r.text
    link = r.json()["link"]
    assert link.startswith(f"{settings.FRONTEND_HOST}/invitacion?token=")
    token = parse_qs(urlparse(link).query)["token"][0]
    assert token != first_token
    sent_emails.assert_not_called()
    assert client.get(f"{API}/invitations/{first_token}").status_code == 404
    assert client.get(f"{API}/invitations/{token}").json()["status"] == "pending"
