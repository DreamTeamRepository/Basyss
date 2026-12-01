"""Sedes de una organización: las ve cualquier miembro y las gestiona el administrador."""

import uuid
from typing import Any

from fastapi import APIRouter

from app.api.deps import OrgAdminDep, OrgContextDep, SessionDep
from app.models import (
    Message,
    VenueCreate,
    VenuePublic,
    VenuesPublic,
    VenueUpdate,
)
from app.services import venues as service

router = APIRouter(prefix="/orgs/{org_slug}/venues", tags=["venues"])


@router.get("", response_model=VenuesPublic)
def read_venues(session: SessionDep, ctx: OrgContextDep) -> Any:
    venues = service.list_venues(session, ctx.organization)
    return VenuesPublic(
        data=[VenuePublic.model_validate(venue) for venue in venues],
        count=len(venues),
    )


@router.post("", response_model=VenuePublic)
def create_venue(session: SessionDep, ctx: OrgAdminDep, data: VenueCreate) -> Any:
    return service.create_venue(session, ctx.organization, data)


@router.get("/{venue_id}", response_model=VenuePublic)
def read_venue(session: SessionDep, ctx: OrgContextDep, venue_id: uuid.UUID) -> Any:
    return service.get_venue(session, ctx.organization, venue_id)


@router.patch("/{venue_id}", response_model=VenuePublic)
def update_venue(
    session: SessionDep, ctx: OrgAdminDep, venue_id: uuid.UUID, data: VenueUpdate
) -> Any:
    return service.update_venue(session, ctx.organization, venue_id, data)


@router.delete("/{venue_id}", response_model=Message)
def delete_venue(session: SessionDep, ctx: OrgAdminDep, venue_id: uuid.UUID) -> Any:
    service.delete_venue(session, ctx.organization, venue_id)
    return Message(message="Sede borrada")
