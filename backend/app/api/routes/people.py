"""Personas (ADR 0006): en cada organización, en la plataforma y la propia."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, UploadFile

from app.api.deps import (
    CurrentUser,
    OrgContext,
    SessionDep,
    get_current_active_superuser,
    require_org_roles,
)
from app.core.storage import MAX_IMAGE_BYTES, Storage, get_storage
from app.errors import ConflictError, NotFoundError
from app.models import (
    ClaimInvitationCreate,
    ConsentCreate,
    CorrectionCreate,
    CorrectionDetail,
    CorrectionPublic,
    CorrectionResolve,
    CorrectionsPublic,
    IdentityUpdate,
    InvitationCreated,
    Message,
    OrgPeoplePublic,
    OrgPerson,
    OrgPersonCreate,
    OrgPersonPublic,
    OrgPersonUpdate,
    OrgRole,
    PeoplePublic,
    Person,
    PersonMergeCreate,
    PersonPublic,
    PersonRole,
    ProfileVisibilityUpdate,
)
from app.services import organizations as org_service
from app.services import people as service

StorageDep = Annotated[Storage, Depends(get_storage)]

# Quién gestiona personas y quién las puede consultar dentro de una organización.
ManagerDep = Annotated[
    OrgContext, Depends(require_org_roles(OrgRole.ORG_ADMIN, OrgRole.DELEGATE))
]
ReaderDep = Annotated[
    OrgContext,
    Depends(
        require_org_roles(
            OrgRole.ORG_ADMIN,
            OrgRole.DELEGATE,
            OrgRole.SCOREKEEPER,
            OrgRole.COACH,
            OrgRole.REFEREE,
        )
    ),
]


def _view(
    session: SessionDep,
    ctx: OrgContext,
    storage: Storage,
    row: tuple[OrgPerson, Person],
) -> OrgPersonPublic:
    org_person, person = row
    return service.org_person_view(
        session,
        org_person,
        person,
        storage,
        show_private=ctx.has_role(OrgRole.ORG_ADMIN, OrgRole.DELEGATE),
    )


# --- Organización -----------------------------------------------------------------

org_router = APIRouter(prefix="/orgs/{org_slug}/people", tags=["people"])


@org_router.get("", response_model=OrgPeoplePublic)
def read_people(
    session: SessionDep,
    ctx: ReaderDep,
    storage: StorageDep,
    role: PersonRole | None = None,
    q: str | None = None,
) -> Any:
    rows = service.list_org_people(session, ctx.organization, role=role, q=q)
    return OrgPeoplePublic(
        data=[_view(session, ctx, storage, row) for row in rows], count=len(rows)
    )


@org_router.post("", response_model=OrgPersonPublic)
def create_person(
    session: SessionDep, ctx: ManagerDep, storage: StorageDep, data: OrgPersonCreate
) -> Any:
    """Carga una persona. Si su documento ya existe en la plataforma, se vincula a esa
    persona y se conserva su identidad."""
    row = service.create_org_person(session, ctx.organization, data)
    return _view(session, ctx, storage, row)


@org_router.get("/{person_id}", response_model=OrgPersonPublic)
def read_person(
    session: SessionDep, ctx: ReaderDep, storage: StorageDep, person_id: uuid.UUID
) -> Any:
    row = service.get_org_person(session, ctx.organization, person_id)
    return _view(session, ctx, storage, row)


@org_router.patch("/{person_id}", response_model=OrgPersonPublic)
def update_person(
    session: SessionDep,
    ctx: ManagerDep,
    storage: StorageDep,
    person_id: uuid.UUID,
    data: OrgPersonUpdate,
) -> Any:
    row = service.update_org_person(session, ctx.organization, person_id, data)
    return _view(session, ctx, storage, row)


@org_router.delete("/{person_id}", response_model=Message)
def delete_person(session: SessionDep, ctx: ManagerDep, person_id: uuid.UUID) -> Any:
    service.remove_from_organization(session, ctx.organization, person_id)
    return Message(message="La persona ya no está en la organización")


@org_router.post("/{person_id}/consent", response_model=OrgPersonPublic)
def create_consent(
    session: SessionDep,
    ctx: ManagerDep,
    storage: StorageDep,
    person_id: uuid.UUID,
    data: ConsentCreate,
) -> Any:
    """Registra el consentimiento del padre, la madre o el tutor de un menor."""
    row = service.set_consent(session, ctx.organization, person_id, data.guardian_name)
    return _view(session, ctx, storage, row)


@org_router.delete("/{person_id}/consent", response_model=OrgPersonPublic)
def delete_consent(
    session: SessionDep, ctx: ManagerDep, storage: StorageDep, person_id: uuid.UUID
) -> Any:
    row = service.remove_consent(session, ctx.organization, person_id)
    return _view(session, ctx, storage, row)


@org_router.put("/{person_id}/photo", response_model=OrgPersonPublic)
def upload_photo(
    session: SessionDep,
    ctx: ManagerDep,
    storage: StorageDep,
    person_id: uuid.UUID,
    file: UploadFile,
) -> Any:
    data = file.file.read(MAX_IMAGE_BYTES + 1)
    row = service.set_photo(session, ctx.organization, person_id, data, storage)
    return _view(session, ctx, storage, row)


@org_router.delete("/{person_id}/photo", response_model=OrgPersonPublic)
def delete_photo(
    session: SessionDep, ctx: ManagerDep, storage: StorageDep, person_id: uuid.UUID
) -> Any:
    row = service.remove_photo(session, ctx.organization, person_id, storage)
    return _view(session, ctx, storage, row)


@org_router.post("/{person_id}/corrections", response_model=CorrectionPublic)
def create_correction(
    session: SessionDep, ctx: ManagerDep, person_id: uuid.UUID, data: CorrectionCreate
) -> Any:
    """Pide corregir datos de identidad que la organización ya no puede editar."""
    return service.request_correction(
        session, ctx.organization, person_id, data, requested_by=ctx.user
    )


@org_router.post("/{person_id}/claim-invitation", response_model=InvitationCreated)
def create_claim_invitation(
    session: SessionDep,
    ctx: Annotated[OrgContext, Depends(require_org_roles(OrgRole.ORG_ADMIN))],
    person_id: uuid.UUID,
    data: ClaimInvitationCreate,
) -> Any:
    """Invita a alguien a reclamar esta persona como su perfil."""
    org_person, person = service.get_org_person(session, ctx.organization, person_id)
    if person.user_id:
        raise ConflictError("Esa persona ya fue reclamada")
    invitation, token = org_service.invite(
        session,
        organization=ctx.organization,
        email=str(data.email),
        role=service.claim_role(session, org_person),
        invited_by=ctx.user,
        person_id=person.id,
    )
    return org_service.invitation_created(invitation, token)


# --- Plataforma ---------------------------------------------------------------------

platform_router = APIRouter(
    prefix="/platform",
    tags=["platform"],
    dependencies=[Depends(get_current_active_superuser)],
)


@platform_router.get("/people", response_model=PeoplePublic)
def search_people(
    session: SessionDep,
    storage: StorageDep,
    q: str | None = None,
    skip: int = 0,
    limit: int = 100,
) -> Any:
    people, count = service.search_people(session, q, skip, limit)
    return PeoplePublic(
        data=[service.person_public(session, p, storage) for p in people], count=count
    )


@platform_router.patch("/people/{person_id}", response_model=PersonPublic)
def update_identity(
    session: SessionDep, storage: StorageDep, person_id: uuid.UUID, data: IdentityUpdate
) -> Any:
    person = service.update_identity(session, person_id, data)
    return service.person_public(session, person, storage)


@platform_router.post("/people/merge", response_model=PersonPublic)
def merge_people(
    session: SessionDep,
    storage: StorageDep,
    current_user: CurrentUser,
    data: PersonMergeCreate,
) -> Any:
    """Fusiona dos personas que son el mismo ser humano. Queda la de destino."""
    person = service.merge_people(
        session, data.source_person_id, data.target_person_id, merged_by=current_user
    )
    return service.person_public(session, person, storage)


@platform_router.get("/corrections", response_model=CorrectionsPublic)
def read_corrections(
    session: SessionDep, storage: StorageDep, pending_only: bool = True
) -> Any:
    corrections = service.list_corrections(session, pending_only)
    return CorrectionsPublic(
        data=[service.correction_detail(session, c, storage) for c in corrections],
        count=len(corrections),
    )


@platform_router.post(
    "/corrections/{correction_id}/resolve", response_model=CorrectionDetail
)
def resolve_correction(
    session: SessionDep,
    storage: StorageDep,
    correction_id: uuid.UUID,
    data: CorrectionResolve,
) -> Any:
    correction = service.resolve_correction(session, correction_id, data.approved)
    return service.correction_detail(session, correction, storage)


# --- La propia persona ---------------------------------------------------------------

me_router = APIRouter(prefix="/users/me", tags=["users"])


@me_router.get("/person", response_model=PersonPublic)
def read_my_person(
    session: SessionDep, storage: StorageDep, current_user: CurrentUser
) -> Any:
    person = service.my_person(session, current_user)
    if not person:
        raise NotFoundError("Tu cuenta no está vinculada a ninguna persona")
    return service.person_public(session, person, storage)


@me_router.patch("/person", response_model=PersonPublic)
def update_my_person(
    session: SessionDep,
    storage: StorageDep,
    current_user: CurrentUser,
    data: IdentityUpdate,
) -> Any:
    person = service.update_my_identity(session, current_user, data)
    return service.person_public(session, person, storage)


@me_router.put("/person/profile-visibility", response_model=PersonPublic)
def update_my_profile_visibility(
    session: SessionDep,
    storage: StorageDep,
    current_user: CurrentUser,
    data: ProfileVisibilityUpdate,
) -> Any:
    """Oculta (`hidden: true`) o vuelve a mostrar el perfil de carrera de la persona
    que reclamó la cuenta (E13.4): su link propio, su ranking, su página en cada torneo,
    sus logros y sus placas individuales. Sus planillas siguen siendo del torneo."""
    person = service.set_my_profile_hidden(session, current_user, data.hidden)
    return service.person_public(session, person, storage)
