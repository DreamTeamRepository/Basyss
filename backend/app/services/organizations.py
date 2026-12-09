"""Organizaciones, membresías e invitaciones (ADR 0003)."""

import hashlib
import secrets
import uuid
from datetime import timedelta

from sqlmodel import Session, col, func, or_, select

from app import crud
from app.core.config import settings
from app.errors import ConflictError, DomainError, ForbiddenError, NotFoundError
from app.models import (
    Invitation,
    InvitationAccept,
    InvitationCreated,
    InvitationPreview,
    InvitationPublic,
    InvitationStatus,
    MemberPublic,
    Membership,
    MyOrganization,
    Organization,
    OrganizationCreate,
    OrganizationPlatformUpdate,
    OrganizationPublic,
    OrganizationUpdate,
    OrgRole,
    Person,
    Plan,
    PlanPublic,
    Team,
    TeamDelegateInvited,
    User,
    UserCreate,
    get_datetime_utc,
)
from app.services import geo, people, schedule, teams
from app.services.teams import remove_delegate_from_all_teams
from app.utils import generate_invitation_email, invitation_link, send_email

# --- Organizaciones ---------------------------------------------------------------


def _get_plan_by_code(session: Session, code: str) -> Plan:
    plan = session.exec(select(Plan).where(Plan.code == code)).first()
    if not plan:
        raise NotFoundError("Ese plan no existe")
    return plan


def to_public(session: Session, organization: Organization) -> OrganizationPublic:
    plan = session.get(Plan, organization.plan_id)
    assert plan
    return OrganizationPublic(
        id=organization.id,
        name=organization.name,
        slug=organization.slug,
        is_active=organization.is_active,
        is_demo=organization.is_demo,
        city_code=organization.city_code,
        city_name=organization.city_name,
        province_code=organization.province_code,
        province_name=organization.province_name,
        created_at=organization.created_at,
        plan=PlanPublic.model_validate(plan, from_attributes=True),
    )


def _set_city(
    organization: Organization, province_code: str | None, city_code: str | None
) -> None:
    """La ciudad y la provincia, validadas contra Georef: los nombres salen de la
    copia, no de lo que manda el navegador (ADR 0014)."""
    city = geo.resolve_city(province_code, city_code)
    organization.city_code = city.city_code if city else None
    organization.city_name = city.city_name if city else None
    organization.province_code = city.province_code if city else None
    organization.province_name = city.province_name if city else None


def create_organization(
    session: Session, data: OrganizationCreate, created_by: User
) -> Organization:
    if session.exec(select(Organization).where(Organization.slug == data.slug)).first():
        raise ConflictError("Ya hay una organización con ese identificador")
    plan = _get_plan_by_code(session, data.plan_code)
    organization = Organization(
        name=data.name, slug=data.slug, plan_id=plan.id, is_demo=data.is_demo
    )
    _set_city(organization, data.province_code, data.city_code)
    session.add(organization)
    session.commit()
    session.refresh(organization)
    if data.admin_email:
        invite(
            session,
            organization=organization,
            email=str(data.admin_email),
            role=OrgRole.ORG_ADMIN,
            invited_by=created_by,
        )
    return organization


def update_organization(
    session: Session,
    organization: Organization,
    data: OrganizationUpdate | OrganizationPlatformUpdate,
) -> Organization:
    if data.name is not None:
        organization.name = data.name
    if {"province_code", "city_code"} & data.model_fields_set:
        _set_city(organization, data.province_code, data.city_code)
    if isinstance(data, OrganizationPlatformUpdate):
        if data.plan_code is not None:
            organization.plan_id = _get_plan_by_code(session, data.plan_code).id
        if data.is_active is not None:
            organization.is_active = data.is_active
        if data.is_demo is not None:
            organization.is_demo = data.is_demo
    session.add(organization)
    if isinstance(data, OrganizationPlatformUpdate) and (
        data.plan_code is not None
        or data.is_active is not None
        or data.is_demo is not None
    ):
        # Cambia qué cuenta para la carrera: los links propios de sus jugadores
        # (E13.2) se ponen al día (una demo que pasa a real deja el `-demo`).
        from app.services import profile_links

        session.flush()
        profile_links.refresh_organization(session, organization.id)
    session.commit()
    session.refresh(organization)
    return organization


def list_organizations(
    session: Session, skip: int = 0, limit: int = 100, q: str | None = None
) -> tuple[list[Organization], int]:
    """Las organizaciones por nombre; con `q`, las que lo tienen en el nombre o en el
    identificador."""
    query = select(Organization)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.where(
            or_(
                col(Organization.name).ilike(pattern),
                col(Organization.slug).ilike(pattern),
            )
        )
    count = session.exec(select(func.count()).select_from(query.subquery())).one()
    organizations = session.exec(
        query.order_by(col(Organization.name)).offset(skip).limit(limit)
    ).all()
    return list(organizations), count


def my_organizations(session: Session, user: User) -> list[MyOrganization]:
    """Las organizaciones del usuario con sus roles. El administrador de la plataforma
    ve todas las activas."""
    rows = session.exec(
        select(Membership.organization_id, Membership.role).where(
            Membership.user_id == user.id
        )
    ).all()
    roles: dict[uuid.UUID, list[OrgRole]] = {}
    for organization_id, role in rows:
        roles.setdefault(organization_id, []).append(OrgRole(role))

    query = select(Organization).where(col(Organization.is_active))
    if not user.is_superuser:
        query = query.where(col(Organization.id).in_(roles.keys()))
    organizations = session.exec(query.order_by(col(Organization.name))).all()
    return [
        MyOrganization(
            **to_public(session, organization).model_dump(),
            roles=sorted(roles.get(organization.id, [])),
        )
        for organization in organizations
    ]


# --- Miembros -----------------------------------------------------------------------


def list_members(session: Session, organization: Organization) -> list[MemberPublic]:
    rows = session.exec(
        select(Membership, User)
        .join(User, col(User.id) == col(Membership.user_id))
        .where(Membership.organization_id == organization.id)
        .order_by(col(User.email), col(Membership.role))
    ).all()
    return [
        MemberPublic(
            membership_id=membership.id,
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=membership.role,
            created_at=membership.created_at,
        )
        for membership, user in rows
    ]


def remove_member(
    session: Session, organization: Organization, membership_id: uuid.UUID
) -> None:
    membership = session.get(Membership, membership_id)
    if not membership or membership.organization_id != organization.id:
        raise NotFoundError("Ese miembro no existe")
    if membership.role == OrgRole.ORG_ADMIN:
        admins = session.exec(
            select(func.count())
            .select_from(Membership)
            .where(
                Membership.organization_id == organization.id,
                Membership.role == OrgRole.ORG_ADMIN,
            )
        ).one()
        if admins <= 1:
            raise ConflictError(
                "La organización tiene que tener al menos un administrador"
            )
    if membership.role == OrgRole.SCOREKEEPER:
        # Sus partidos sin terminar se reasignan antes (409): así ninguno queda sin
        # planillero sin que el administrador lo vea.
        user = session.get(User, membership.user_id)
        assert user  # Clave obligatoria.
        schedule.ensure_not_scorekeeping(session, organization, user)
    if membership.role == OrgRole.DELEGATE:
        # Sin la membresía de delegado, deja de ser delegado de sus equipos.
        remove_delegate_from_all_teams(session, organization, membership.user_id)
    session.delete(membership)
    session.commit()


def _has_role(
    session: Session, organization: Organization, user: User, role: OrgRole
) -> Membership | None:
    return session.exec(
        select(Membership).where(
            Membership.organization_id == organization.id,
            Membership.user_id == user.id,
            Membership.role == role,
        )
    ).first()


def _ensure_membership(
    session: Session, organization: Organization, user: User, role: OrgRole
) -> Membership:
    """La membresía del usuario en ese rol, creándola si no la tiene. Sin commit."""
    existing = _has_role(session, organization, user, role)
    if existing:
        return existing
    membership = Membership(organization_id=organization.id, user_id=user.id, role=role)
    session.add(membership)
    return membership


def add_membership(
    session: Session, *, organization: Organization, user: User, role: OrgRole
) -> Membership:
    membership = _ensure_membership(session, organization, user, role)
    session.commit()
    session.refresh(membership)
    return membership


# --- Invitaciones -----------------------------------------------------------------


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def invitation_public(
    invitation: Invitation, team: Team | None = None
) -> InvitationPublic:
    """Con `team`, el equipo de una invitación a delegado (el de `invitation.team_id`)."""
    return InvitationPublic(
        id=invitation.id,
        email=invitation.email,
        role=invitation.role,
        status=invitation.status(get_datetime_utc()),
        created_at=invitation.created_at,
        expires_at=invitation.expires_at,
        team_id=invitation.team_id,
        team_name=team.name if team else None,
    )


def invitation_created(
    invitation: Invitation, token: str, team: Team | None = None
) -> InvitationCreated:
    """Con el email apagado, el administrador recibe el link para compartirlo él."""
    return InvitationCreated(
        **invitation_public(invitation, team).model_dump(),
        link=None if settings.emails_enabled else invitation_link(token),
    )


def invite(
    session: Session,
    *,
    organization: Organization,
    email: str,
    role: OrgRole,
    invited_by: User,
    person_id: uuid.UUID | None = None,
    team: Team | None = None,
) -> tuple[Invitation, str]:
    """Crea la invitación y manda el email. Devuelve la invitación y el token en claro,
    que solo viaja en el link del email. Con person_id, es una invitación a reclamar esa
    persona (ADR 0006). Con team (y el rol de delegado), al aceptarla queda además como
    delegado de ese equipo (ver `invite_team_delegate`)."""
    email = email.lower()
    user = crud.get_user_by_email(session=session, email=email)
    if user and person_id is None and _has_role(session, organization, user, role):
        raise ConflictError("Esa persona ya tiene ese rol en la organización")

    now = get_datetime_utc()
    # Reenviar reemplaza a la invitación pendiente anterior del mismo email y rol (y
    # equipo: invitar a la misma persona como delegada de dos equipos deja las dos).
    team_id = team.id if team else None
    for previous in session.exec(
        select(Invitation).where(
            Invitation.organization_id == organization.id,
            Invitation.email == email,
            Invitation.role == role,
            col(Invitation.team_id).is_(None)
            if team_id is None
            else col(Invitation.team_id) == team_id,
            col(Invitation.accepted_at).is_(None),
            col(Invitation.revoked_at).is_(None),
        )
    ).all():
        previous.revoked_at = now
        session.add(previous)

    token = secrets.token_urlsafe(32)
    invitation = Invitation(
        organization_id=organization.id,
        email=email,
        role=role,
        token_hash=_hash_token(token),
        invited_by_id=invited_by.id,
        person_id=person_id,
        team_id=team_id,
        expires_at=now + timedelta(days=settings.INVITATION_EXPIRE_DAYS),
    )
    session.add(invitation)
    session.commit()
    session.refresh(invitation)
    _send_invitation_email(organization, invitation, token, team)
    return invitation, token


def _send_invitation_email(
    organization: Organization,
    invitation: Invitation,
    token: str,
    team: Team | None = None,
) -> None:
    """El email con el link, al invitar y al reenviar. Sin email configurado no manda
    nada: el administrador recibe el link en la respuesta (`invitation_created`)."""
    if not settings.emails_enabled:
        return
    email_data = generate_invitation_email(
        email_to=invitation.email,
        organization_name=organization.name,
        role=invitation.role,
        token=token,
        team_name=team.name if team else None,
    )
    send_email(
        email_to=invitation.email,
        subject=email_data.subject,
        html_content=email_data.html_content,
    )


def list_invitations(
    session: Session, organization: Organization
) -> list[InvitationPublic]:
    """Las más nuevas primero, con el equipo de las invitaciones a delegado."""
    rows = session.exec(
        select(Invitation, Team)
        .outerjoin(Team, col(Team.id) == col(Invitation.team_id))
        .where(Invitation.organization_id == organization.id)
        .order_by(col(Invitation.created_at).desc())
    ).all()
    return [invitation_public(invitation, team) for invitation, team in rows]


def invite_team_delegate(
    session: Session,
    organization: Organization,
    team_id: uuid.UUID,
    email: str,
    invited_by: User,
) -> TeamDelegateInvited:
    """El atajo para sumar al delegado de un equipo desde el equipo.

    - Si el email ya es de un delegado de la organización, queda asignado al equipo sin
      invitación (ya aceptó ser delegado).
    - Si no (no tiene cuenta, no es miembro o es miembro con otro rol), se lo invita con
      el rol de delegado y la invitación recuerda el equipo: al aceptarla suma la
      membresía de delegado y queda asignado. Igual que con cualquier invitación, a quien
      ya tiene cuenta no se le agrega un rol sin que lo acepte.
    """
    team = teams.get_team(session, organization, team_id)
    user = crud.get_user_by_email(session=session, email=email.lower())
    if user and _has_role(session, organization, user, OrgRole.DELEGATE):
        teams.add_delegate(session, organization, team.id, user.id)
        return TeamDelegateInvited(team=teams.team_public(session, team))

    invitation, token = invite(
        session,
        organization=organization,
        email=email,
        role=OrgRole.DELEGATE,
        invited_by=invited_by,
        team=team,
    )
    return TeamDelegateInvited(
        team=teams.team_public(session, team),
        invitation=invitation_created(invitation, token, team),
    )


def _get_org_invitation(
    session: Session, organization: Organization, invitation_id: uuid.UUID
) -> Invitation:
    invitation = session.get(Invitation, invitation_id)
    if not invitation or invitation.organization_id != organization.id:
        raise NotFoundError("Esa invitación no existe")
    return invitation


def resend_invitation(
    session: Session, organization: Organization, invitation_id: uuid.UUID
) -> InvitationCreated:
    """Vuelve a mandar una invitación pendiente o vencida (E3.15), sea de miembro, de
    delegado de un equipo o de reclamo de una persona, con el mismo email.

    Renueva el vencimiento y cambia el token: el link anterior deja de servir, así un
    link viejo que quedó dando vueltas no se puede usar. Es la misma invitación (mismo id
    y fecha de envío original), no una nueva. Sin email configurado, la respuesta trae el
    link nuevo para copiarlo, como al invitar.
    """
    invitation = _get_org_invitation(session, organization, invitation_id)
    status = invitation.status(get_datetime_utc())
    if status == InvitationStatus.ACCEPTED:
        raise ConflictError("La invitación ya fue aceptada")
    if status == InvitationStatus.REVOKED:
        raise ConflictError("La invitación fue anulada: invitá de nuevo")
    if invitation.person_id:
        person = session.get(Person, invitation.person_id)
        if person and person.user_id:
            raise ConflictError("Esa persona ya fue reclamada")
    elif invitation.team_id is None:
        # Como al invitar: si ya tiene el rol, no hay nada que aceptar. (A delegado de un
        # equipo sí: al aceptar queda asignado aunque ya fuera delegado.)
        user = crud.get_user_by_email(session=session, email=invitation.email)
        if user and _has_role(session, organization, user, invitation.role):
            raise ConflictError("Esa persona ya tiene ese rol en la organización")

    token = secrets.token_urlsafe(32)
    invitation.token_hash = _hash_token(token)
    invitation.expires_at = get_datetime_utc() + timedelta(
        days=settings.INVITATION_EXPIRE_DAYS
    )
    session.add(invitation)
    session.commit()
    session.refresh(invitation)
    team = session.get(Team, invitation.team_id) if invitation.team_id else None
    _send_invitation_email(organization, invitation, token, team)
    return invitation_created(invitation, token, team)


def revoke_invitation(
    session: Session, organization: Organization, invitation_id: uuid.UUID
) -> None:
    invitation = _get_org_invitation(session, organization, invitation_id)
    if invitation.status(get_datetime_utc()) != InvitationStatus.PENDING:
        raise ConflictError("La invitación ya no está pendiente")
    invitation.revoked_at = get_datetime_utc()
    session.add(invitation)
    session.commit()


def _get_invitation_by_token(session: Session, token: str) -> Invitation:
    invitation = session.exec(
        select(Invitation).where(Invitation.token_hash == _hash_token(token))
    ).first()
    if not invitation:
        raise NotFoundError("La invitación no existe")
    return invitation


def preview_invitation(session: Session, token: str) -> InvitationPreview:
    invitation = _get_invitation_by_token(session, token)
    organization = session.get(Organization, invitation.organization_id)
    assert organization
    team = session.get(Team, invitation.team_id) if invitation.team_id else None
    return InvitationPreview(
        organization_name=organization.name,
        organization_slug=organization.slug,
        email=invitation.email,
        role=invitation.role,
        status=invitation.status(get_datetime_utc()),
        user_exists=crud.get_user_by_email(session=session, email=invitation.email)
        is not None,
        team_name=team.name if team else None,
    )


def accept_invitation(
    session: Session, token: str, data: InvitationAccept, current_user: User | None
) -> User:
    """Acepta la invitación y devuelve el usuario que queda como miembro.

    - Si el email ya tiene cuenta, hay que estar logueado con esa cuenta.
    - Si no, se crea la cuenta con el nombre y la contraseña que se mandan.
    - La membresía, el reclamo de la persona y el equipo que delega (si la invitación lo
      trae) se guardan juntos, en una sola transacción.
    """
    invitation = _get_invitation_by_token(session, token)
    if invitation.status(get_datetime_utc()) != InvitationStatus.PENDING:
        raise DomainError("La invitación ya no es válida")
    organization = session.get(Organization, invitation.organization_id)
    assert organization

    user = crud.get_user_by_email(session=session, email=invitation.email)
    if user:
        if not current_user or current_user.id != user.id:
            raise ForbiddenError(
                f"Ingresá con {invitation.email} para aceptar la invitación"
            )
        if invitation.person_id:
            people.check_claimable(session, invitation.person_id, user)
    else:
        if not data.full_name or not data.password:
            raise DomainError(
                "Completá tu nombre y una contraseña para crear la cuenta"
            )
        if invitation.person_id:
            person = session.get(Person, invitation.person_id)
            if person and person.user_id:
                raise ConflictError("Esa persona ya fue reclamada por otra cuenta")
        user = crud.create_user(
            session=session,
            user_create=UserCreate(
                email=invitation.email,
                full_name=data.full_name,
                password=data.password,
            ),
        )

    _ensure_membership(session, organization, user, invitation.role)
    if invitation.team_id:
        # Borrar el equipo borra la invitación (en cascada): si está, el equipo existe.
        team = session.get(Team, invitation.team_id)
        assert team
        teams.assign_delegate(session, team, user.id)
    if invitation.person_id:
        person = session.get(Person, invitation.person_id)
        if person:
            people.link_user(session, person, user)
    invitation.accepted_at = get_datetime_utc()
    session.add(invitation)
    session.commit()
    return user
