"""Invitar y asignar al delegado desde el equipo (E3.13)."""

import uuid
from collections.abc import Generator
from typing import Any
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.models import Invitation, Organization, OrgRole, TeamDelegate
from app.services import organizations as org_service
from tests.utils.organization import (
    Member,
    create_member,
    create_organization,
    platform_admin,
)
from tests.utils.utils import random_email

API = settings.API_V1_STR
PASSWORD = "una-clave-larga"


@pytest.fixture(autouse=True)
def sent_emails() -> Generator[MagicMock]:
    with patch("app.services.organizations.send_email") as mocked:
        yield mocked


@pytest.fixture
def emails_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "SMTP_HOST", None)


@pytest.fixture
def organization(db: Session) -> Organization:
    return create_organization(db)


@pytest.fixture
def admin(client: TestClient, db: Session, organization: Organization) -> Member:
    return create_member(db, client, organization, OrgRole.ORG_ADMIN)


@pytest.fixture
def team(client: TestClient, organization: Organization, admin: Member) -> Any:
    return create_team(client, organization, admin)


def create_team(
    client: TestClient,
    organization: Organization,
    admin: Member,
    name: str = "Maxikiosco Tato",
    short_name: str = "MKT",
) -> Any:
    r = client.post(
        f"{API}/orgs/{organization.slug}/teams",
        headers=admin.headers,
        json={"name": name, "short_name": short_name},
    )
    assert r.status_code == 200, r.text
    return r.json()


def invite(
    client: TestClient,
    organization: Organization,
    member: Member,
    team_id: str,
    email: str,
) -> Any:
    return client.post(
        f"{API}/orgs/{organization.slug}/teams/{team_id}/delegate-invitations",
        headers=member.headers,
        json={"email": email},
    )


def token_from_email(sent_emails: MagicMock) -> str:
    """El token en claro no se guarda: sale del link del último email."""
    html = sent_emails.call_args.kwargs["html_content"]
    start = html.index("invitacion?token=") + len("invitacion?token=")
    return str(html[start : html.index('"', start)])


def team_delegates(
    client: TestClient, organization: Organization, admin: Member, team_id: str
) -> list[str]:
    r = client.get(
        f"{API}/orgs/{organization.slug}/teams/{team_id}", headers=admin.headers
    )
    return [d["email"] for d in r.json()["delegates"]]


# --- Invitar y aceptar --------------------------------------------------------------


def test_new_account_accepts_and_delegates_the_team(
    client: TestClient,
    organization: Organization,
    admin: Member,
    team: Any,
    sent_emails: MagicMock,
) -> None:
    email = random_email()
    r = invite(client, organization, admin, team["id"], email.upper())
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["team"]["delegates"] == []
    invitation = body["invitation"]
    assert invitation["email"] == email
    assert invitation["role"] == "delegate"
    assert invitation["status"] == "pending"
    assert invitation["team_id"] == team["id"]
    assert invitation["team_name"] == "Maxikiosco Tato"
    assert invitation["link"] is None  # con email, el link solo viaja por email

    # El email dice de qué equipo.
    sent_emails.assert_called_once()
    assert (
        "delegado del equipo Maxikiosco Tato"
        in (sent_emails.call_args.kwargs["html_content"])
    )

    # La lista de invitaciones de la organización la muestra con su equipo.
    r = client.get(f"{API}/orgs/{organization.slug}/invitations", headers=admin.headers)
    [listed] = r.json()["data"]
    assert (listed["team_id"], listed["team_name"]) == (team["id"], "Maxikiosco Tato")

    token = token_from_email(sent_emails)
    preview = client.get(f"{API}/invitations/{token}").json()
    assert preview["role"] == "delegate"
    assert preview["team_name"] == "Maxikiosco Tato"

    r = client.post(
        f"{API}/invitations/{token}/accept",
        json={"full_name": "Lucía Delegada", "password": PASSWORD},
    )
    assert r.status_code == 200, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    # Queda con la membresía de delegado y como delegada del equipo.
    r = client.get(f"{API}/orgs/{organization.slug}", headers=headers)
    assert r.json()["roles"] == ["delegate"]
    assert team_delegates(client, organization, admin, team["id"]) == [email]
    r = client.get(
        f"{API}/orgs/{organization.slug}/teams",
        headers=headers,
        params={"mine": True},
    )
    assert [t["id"] for t in r.json()["data"]] == [team["id"]]


def test_member_with_another_role_gets_an_invitation(
    client: TestClient,
    db: Session,
    organization: Organization,
    admin: Member,
    team: Any,
    sent_emails: MagicMock,
) -> None:
    """Como con cualquier invitación: a quien ya es miembro con otro rol no se le suma
    el de delegado sin que lo acepte, con su cuenta."""
    player = create_member(db, client, organization, OrgRole.PLAYER)
    r = invite(client, organization, admin, team["id"], player.user.email)
    assert r.status_code == 200, r.text
    assert r.json()["invitation"]["status"] == "pending"
    assert team_delegates(client, organization, admin, team["id"]) == []

    token = token_from_email(sent_emails)
    assert client.get(f"{API}/invitations/{token}").json()["user_exists"] is True
    # Sin sesión, o con otra cuenta, no se acepta.
    r = client.post(f"{API}/invitations/{token}/accept", json={})
    assert r.status_code == 403
    r = client.post(f"{API}/invitations/{token}/accept", json={}, headers=admin.headers)
    assert r.status_code == 403
    assert team_delegates(client, organization, admin, team["id"]) == []

    r = client.post(
        f"{API}/invitations/{token}/accept", json={}, headers=player.headers
    )
    assert r.status_code == 200, r.text
    r = client.get(f"{API}/orgs/{organization.slug}", headers=player.headers)
    assert r.json()["roles"] == ["delegate", "player"]
    assert team_delegates(client, organization, admin, team["id"]) == [
        player.user.email
    ]


def test_user_of_another_organization_accepts(
    client: TestClient,
    db: Session,
    organization: Organization,
    admin: Member,
    team: Any,
    sent_emails: MagicMock,
) -> None:
    outsider = create_member(db, client, create_organization(db), OrgRole.DELEGATE)
    r = invite(client, organization, admin, team["id"], outsider.user.email)
    assert r.json()["invitation"] is not None

    r = client.post(
        f"{API}/invitations/{token_from_email(sent_emails)}/accept",
        json={},
        headers=outsider.headers,
    )
    assert r.status_code == 200, r.text
    assert team_delegates(client, organization, admin, team["id"]) == [
        outsider.user.email
    ]


def test_existing_delegate_is_assigned_without_invitation(
    client: TestClient,
    db: Session,
    organization: Organization,
    admin: Member,
    team: Any,
    sent_emails: MagicMock,
) -> None:
    delegate = create_member(db, client, organization, OrgRole.DELEGATE)
    r = invite(client, organization, admin, team["id"], delegate.user.email.upper())
    assert r.status_code == 200, r.text
    assert r.json()["invitation"] is None
    assert [d["email"] for d in r.json()["team"]["delegates"]] == [delegate.user.email]
    sent_emails.assert_not_called()

    # Otra vez: no cambia nada.
    r = invite(client, organization, admin, team["id"], delegate.user.email)
    assert r.status_code == 200
    assert len(r.json()["team"]["delegates"]) == 1
    r = client.get(f"{API}/orgs/{organization.slug}/invitations", headers=admin.headers)
    assert r.json()["count"] == 0


def test_resend_replaces_only_the_invitation_of_that_team(
    client: TestClient,
    organization: Organization,
    admin: Member,
    team: Any,
) -> None:
    other = create_team(client, organization, admin, "Balcap", "BAL")
    email = random_email()
    first = invite(client, organization, admin, team["id"], email).json()
    second = invite(client, organization, admin, other["id"], email).json()
    again = invite(client, organization, admin, team["id"], email).json()
    # Una invitación común de delegado, sin equipo, convive con las de los equipos.
    plain = client.post(
        f"{API}/orgs/{organization.slug}/invitations",
        headers=admin.headers,
        json={"email": email, "role": "delegate"},
    ).json()

    r = client.get(f"{API}/orgs/{organization.slug}/invitations", headers=admin.headers)
    status = {i["id"]: i["status"] for i in r.json()["data"]}
    assert status == {
        first["invitation"]["id"]: "revoked",
        second["invitation"]["id"]: "pending",
        again["invitation"]["id"]: "pending",
        plain["id"]: "pending",
    }


def test_accepting_two_team_invitations(
    client: TestClient,
    organization: Organization,
    admin: Member,
    team: Any,
    sent_emails: MagicMock,
) -> None:
    """Invitada como delegada de dos equipos: acepta una con cuenta nueva y la otra ya
    logueada, y queda en los dos."""
    other = create_team(client, organization, admin, "Balcap", "BAL")
    email = random_email()
    invite(client, organization, admin, team["id"], email)
    first_token = token_from_email(sent_emails)
    invite(client, organization, admin, other["id"], email)
    second_token = token_from_email(sent_emails)

    r = client.post(
        f"{API}/invitations/{first_token}/accept",
        json={"full_name": "Doble", "password": PASSWORD},
    )
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    r = client.post(
        f"{API}/invitations/{second_token}/accept", json={}, headers=headers
    )
    assert r.status_code == 200, r.text
    r = client.get(
        f"{API}/orgs/{organization.slug}/teams", headers=headers, params={"mine": True}
    )
    assert {t["short_name"] for t in r.json()["data"]} == {"MKT", "BAL"}


def test_accept_saves_membership_and_team_together(
    client: TestClient,
    db: Session,
    organization: Organization,
    admin: Member,
    team: Any,
    sent_emails: MagicMock,
) -> None:
    """Si algo falla al aceptar, no queda la membresía sin el equipo."""
    player = create_member(db, client, organization, OrgRole.PLAYER)
    invite(client, organization, admin, team["id"], player.user.email)
    token = token_from_email(sent_emails)

    with (
        patch(
            "app.services.organizations.teams.assign_delegate",
            side_effect=RuntimeError("falla al asignar"),
        ),
        pytest.raises(RuntimeError),
    ):
        client.post(
            f"{API}/invitations/{token}/accept", json={}, headers=player.headers
        )
    db.rollback()

    r = client.get(f"{API}/orgs/{organization.slug}", headers=player.headers)
    assert r.json()["roles"] == ["player"]
    assert client.get(f"{API}/invitations/{token}").json()["status"] == "pending"


# --- Sin email ----------------------------------------------------------------------


@pytest.mark.usefixtures("emails_off")
def test_without_email_returns_the_link(
    client: TestClient,
    organization: Organization,
    admin: Member,
    team: Any,
    sent_emails: MagicMock,
) -> None:
    r = invite(client, organization, admin, team["id"], random_email())
    assert r.status_code == 200, r.text
    sent_emails.assert_not_called()
    link = r.json()["invitation"]["link"]
    assert link.startswith(f"{settings.FRONTEND_HOST}/invitacion?token=")
    token = parse_qs(urlparse(link).query)["token"][0]

    r = client.post(
        f"{API}/invitations/{token}/accept",
        json={"full_name": "Sin Email", "password": PASSWORD},
    )
    assert r.status_code == 200, r.text
    assert len(team_delegates(client, organization, admin, team["id"])) == 1


# --- Borrar el equipo y anular --------------------------------------------------------


def test_deleting_the_team_deletes_its_pending_invitations(
    client: TestClient,
    db: Session,
    organization: Organization,
    admin: Member,
    team: Any,
    sent_emails: MagicMock,
) -> None:
    invite(client, organization, admin, team["id"], random_email())
    token = token_from_email(sent_emails)

    r = client.delete(
        f"{API}/orgs/{organization.slug}/teams/{team['id']}", headers=admin.headers
    )
    assert r.status_code == 200, r.text
    assert not db.exec(
        select(Invitation).where(Invitation.team_id == uuid.UUID(team["id"]))
    ).all()
    r = client.get(f"{API}/invitations/{token}")
    assert r.status_code == 404
    r = client.post(
        f"{API}/invitations/{token}/accept",
        json={"full_name": "Tarde", "password": PASSWORD},
    )
    assert r.status_code == 404


def test_revoked_team_invitation_cannot_be_accepted(
    client: TestClient,
    db: Session,
    organization: Organization,
    admin: Member,
    team: Any,
    sent_emails: MagicMock,
) -> None:
    created = invite(client, organization, admin, team["id"], random_email()).json()
    token = token_from_email(sent_emails)
    r = client.delete(
        f"{API}/orgs/{organization.slug}/invitations/{created['invitation']['id']}",
        headers=admin.headers,
    )
    assert r.status_code == 200
    r = client.post(
        f"{API}/invitations/{token}/accept",
        json={"full_name": "Nadie", "password": PASSWORD},
    )
    assert r.status_code == 400
    assert not db.exec(
        select(TeamDelegate).where(TeamDelegate.team_id == uuid.UUID(team["id"]))
    ).all()


# --- Permisos y acceso cruzado ----------------------------------------------------------


def test_team_of_another_organization_is_not_found(
    client: TestClient,
    db: Session,
    organization: Organization,
    admin: Member,
    sent_emails: MagicMock,
) -> None:
    other = create_organization(db)
    other_admin = create_member(db, client, other, OrgRole.ORG_ADMIN)
    other_team = create_team(client, other, other_admin)

    r = invite(client, organization, admin, other_team["id"], random_email())
    assert r.status_code == 404
    r = invite(client, organization, admin, str(uuid.uuid4()), random_email())
    assert r.status_code == 404
    # Con el administrador de la otra organización por la ruta de esta, tampoco.
    r = invite(client, other, admin, other_team["id"], random_email())
    assert r.status_code == 404
    sent_emails.assert_not_called()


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
def test_only_the_admin_invites(
    client: TestClient,
    db: Session,
    organization: Organization,
    team: Any,
    role: OrgRole,
    sent_emails: MagicMock,
) -> None:
    member = create_member(db, client, organization, role)
    r = invite(client, organization, member, team["id"], random_email())
    assert r.status_code == 403
    sent_emails.assert_not_called()


def test_platform_admin_invites(
    client: TestClient,
    db: Session,
    organization: Organization,
    team: Any,
    superuser_token_headers: dict[str, str],
) -> None:
    superuser = Member(
        user=platform_admin(db), password="", headers=superuser_token_headers
    )
    r = invite(client, organization, superuser, team["id"], random_email())
    assert r.status_code == 200, r.text


def test_invalid_email(
    client: TestClient, organization: Organization, admin: Member, team: Any
) -> None:
    r = invite(client, organization, admin, team["id"], "no-es-un-email")
    assert r.status_code == 422


def test_service_invite_team_delegate_creates_the_invitation(
    db: Session, organization: Organization, team: Any
) -> None:
    result = org_service.invite_team_delegate(
        db, organization, uuid.UUID(team["id"]), random_email(), platform_admin(db)
    )
    assert result.invitation is not None
    invitation = db.get(Invitation, result.invitation.id)
    assert invitation and invitation.team_id == uuid.UUID(team["id"])
