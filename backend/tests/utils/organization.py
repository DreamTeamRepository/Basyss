from dataclasses import dataclass

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app import crud
from app.core.config import settings
from app.models import Organization, OrganizationCreate, OrgRole, User, UserCreate
from app.services import organizations as service
from tests.utils.user import user_authentication_headers
from tests.utils.utils import random_email, random_lower_string


def random_slug() -> str:
    return f"liga-{random_lower_string()[:12]}"


def platform_admin(db: Session) -> User:
    user = db.exec(select(User).where(User.email == settings.FIRST_SUPERUSER)).first()
    assert user
    return user


def create_organization(db: Session, *, slug: str | None = None) -> Organization:
    return service.create_organization(
        db,
        OrganizationCreate(name="Liga de prueba", slug=slug or random_slug()),
        created_by=platform_admin(db),
    )


@dataclass
class Member:
    user: User
    password: str
    headers: dict[str, str]


def create_member(
    db: Session,
    client: TestClient,
    organization: Organization,
    *roles: OrgRole,
) -> Member:
    """Un usuario nuevo con esos roles en la organización, ya logueado."""
    password = random_lower_string()
    user = crud.create_user(
        session=db, user_create=UserCreate(email=random_email(), password=password)
    )
    for role in roles:
        service.add_membership(db, organization=organization, user=user, role=role)
    headers = user_authentication_headers(
        client=client, email=user.email, password=password
    )
    return Member(user=user, password=password, headers=headers)
