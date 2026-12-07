"""Organizaciones: gestión de la plataforma (/organizations) y de cada organización
(/orgs/{org_slug}). Todo lo de /orgs pasa por get_org_context (ADR 0003)."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import (
    CurrentUser,
    OrgAdminDep,
    OrgContextDep,
    SessionDep,
    get_current_active_superuser,
)
from app.errors import NotFoundError
from app.models import (
    InvitationCreate,
    InvitationCreated,
    InvitationsPublic,
    MembersPublic,
    Message,
    MyOrganization,
    Organization,
    OrganizationCreate,
    OrganizationPlatformUpdate,
    OrganizationPublic,
    OrganizationsPublic,
    OrganizationUpdate,
    PlanCreate,
    PlanPublic,
    PlansPublic,
    PlanUpdate,
)
from app.services import organizations as service
from app.services import plans

platform_router = APIRouter(
    prefix="/organizations",
    tags=["organizations"],
    dependencies=[Depends(get_current_active_superuser)],
)


@platform_router.get("/", response_model=OrganizationsPublic)
def read_organizations(
    session: SessionDep, skip: int = 0, limit: int = 100, q: str | None = None
) -> Any:
    """Todas las organizaciones (administrador de la plataforma); con `q`, las que lo
    tienen en el nombre o en el identificador."""
    organizations, count = service.list_organizations(session, skip, limit, q)
    return OrganizationsPublic(
        data=[service.to_public(session, o) for o in organizations], count=count
    )


@platform_router.post("/", response_model=OrganizationPublic)
def create_organization(
    session: SessionDep, current_user: CurrentUser, data: OrganizationCreate
) -> Any:
    """Crea una organización y, si se indica, invita a su primer administrador."""
    organization = service.create_organization(session, data, created_by=current_user)
    return service.to_public(session, organization)


@platform_router.patch("/{organization_id}", response_model=OrganizationPublic)
def update_organization_platform(
    session: SessionDep, organization_id: uuid.UUID, data: OrganizationPlatformUpdate
) -> Any:
    """Cambia nombre, plan, estado o la marca de demo de una organización (administrador
    de la plataforma)."""
    organization = session.get(Organization, organization_id)
    if not organization:
        raise NotFoundError("Organización no encontrada")
    organization = service.update_organization(session, organization, data)
    return service.to_public(session, organization)


plans_router = APIRouter(
    prefix="/plans",
    tags=["plans"],
    dependencies=[Depends(get_current_active_superuser)],
)


@plans_router.get("/", response_model=PlansPublic)
def read_plans(session: SessionDep) -> Any:
    """Los planes y sus funciones (administrador de la plataforma)."""
    return PlansPublic(data=[plans.to_public(p) for p in plans.list_plans(session)])


@plans_router.post("/", response_model=PlanPublic)
def create_plan(session: SessionDep, data: PlanCreate) -> Any:
    return plans.to_public(plans.create_plan(session, data))


@plans_router.patch("/{code}", response_model=PlanPublic)
def update_plan(session: SessionDep, code: str, data: PlanUpdate) -> Any:
    """Cambia el nombre o las funciones de un plan: vale para todas sus organizaciones."""
    plan = plans.get_plan(session, code)
    return plans.to_public(plans.update_plan(session, plan, data))


me_router = APIRouter(prefix="/users/me", tags=["users"])


@me_router.get("/organizations", response_model=list[MyOrganization])
def read_my_organizations(session: SessionDep, current_user: CurrentUser) -> Any:
    """Las organizaciones del usuario actual, con sus roles."""
    return service.my_organizations(session, current_user)


org_router = APIRouter(prefix="/orgs/{org_slug}", tags=["orgs"])


@org_router.get("", response_model=MyOrganization)
def read_organization(session: SessionDep, ctx: OrgContextDep) -> Any:
    """La organización, con los roles del usuario actual en ella."""
    return MyOrganization(
        **service.to_public(session, ctx.organization).model_dump(),
        roles=sorted(ctx.roles),
    )


@org_router.patch("", response_model=OrganizationPublic)
def update_organization(
    session: SessionDep, ctx: OrgAdminDep, data: OrganizationUpdate
) -> Any:
    organization = service.update_organization(session, ctx.organization, data)
    return service.to_public(session, organization)


@org_router.get("/members", response_model=MembersPublic)
def read_members(session: SessionDep, ctx: OrgAdminDep) -> Any:
    members = service.list_members(session, ctx.organization)
    return MembersPublic(data=members, count=len(members))


@org_router.delete("/members/{membership_id}", response_model=Message)
def delete_member(
    session: SessionDep, ctx: OrgAdminDep, membership_id: uuid.UUID
) -> Any:
    service.remove_member(session, ctx.organization, membership_id)
    return Message(message="Miembro quitado")


@org_router.get("/invitations", response_model=InvitationsPublic)
def read_invitations(session: SessionDep, ctx: OrgAdminDep) -> Any:
    invitations = service.list_invitations(session, ctx.organization)
    return InvitationsPublic(
        data=invitations,
        count=len(invitations),
    )


@org_router.post("/invitations", response_model=InvitationCreated)
def create_invitation(
    session: SessionDep, ctx: OrgAdminDep, data: InvitationCreate
) -> Any:
    invitation, token = service.invite(
        session,
        organization=ctx.organization,
        email=str(data.email),
        role=data.role,
        invited_by=ctx.user,
    )
    return service.invitation_created(invitation, token)


@org_router.post(
    "/invitations/{invitation_id}/resend", response_model=InvitationCreated
)
def resend_invitation(
    session: SessionDep, ctx: OrgAdminDep, invitation_id: uuid.UUID
) -> Any:
    """Vuelve a mandar una invitación pendiente o vencida: renueva el vencimiento y el
    link (el anterior deja de servir). Sin email, trae el link nuevo para copiarlo."""
    return service.resend_invitation(session, ctx.organization, invitation_id)


@org_router.delete("/invitations/{invitation_id}", response_model=Message)
def delete_invitation(
    session: SessionDep, ctx: OrgAdminDep, invitation_id: uuid.UUID
) -> Any:
    service.revoke_invitation(session, ctx.organization, invitation_id)
    return Message(message="Invitación anulada")
