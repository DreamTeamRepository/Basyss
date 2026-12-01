"""Temporadas y categorías de una organización (ADR 0008).

Las lee cualquier miembro de la organización; las gestiona su administrador.
"""

import uuid
from typing import Any

from fastapi import APIRouter

from app.api.deps import OrgAdminDep, OrgContextDep, SessionDep
from app.models import (
    CategoriesPublic,
    CategoryCreate,
    CategoryPublic,
    CategoryUpdate,
    Message,
    SeasonCreate,
    SeasonPublic,
    SeasonsPublic,
    SeasonUpdate,
)
from app.services import competition as service

# --- Temporadas ------------------------------------------------------------------------

seasons_router = APIRouter(prefix="/orgs/{org_slug}/seasons", tags=["seasons"])


@seasons_router.get("", response_model=SeasonsPublic)
def read_seasons(session: SessionDep, ctx: OrgContextDep) -> Any:
    seasons = service.list_seasons(session, ctx.organization)
    return SeasonsPublic(
        data=[SeasonPublic.model_validate(s) for s in seasons], count=len(seasons)
    )


@seasons_router.post("", response_model=SeasonPublic)
def create_season(session: SessionDep, ctx: OrgAdminDep, data: SeasonCreate) -> Any:
    return service.create_season(session, ctx.organization, data)


@seasons_router.get("/{season_id}", response_model=SeasonPublic)
def read_season(session: SessionDep, ctx: OrgContextDep, season_id: uuid.UUID) -> Any:
    return service.get_season(session, ctx.organization, season_id)


@seasons_router.patch("/{season_id}", response_model=SeasonPublic)
def update_season(
    session: SessionDep, ctx: OrgAdminDep, season_id: uuid.UUID, data: SeasonUpdate
) -> Any:
    return service.update_season(session, ctx.organization, season_id, data)


@seasons_router.delete("/{season_id}", response_model=Message)
def delete_season(session: SessionDep, ctx: OrgAdminDep, season_id: uuid.UUID) -> Any:
    service.delete_season(session, ctx.organization, season_id)
    return Message(message="Temporada borrada")


# --- Categorías ------------------------------------------------------------------------

categories_router = APIRouter(prefix="/orgs/{org_slug}/categories", tags=["categories"])


@categories_router.get("", response_model=CategoriesPublic)
def read_categories(session: SessionDep, ctx: OrgContextDep) -> Any:
    categories = service.list_categories(session, ctx.organization)
    return CategoriesPublic(
        data=[CategoryPublic.model_validate(c) for c in categories],
        count=len(categories),
    )


@categories_router.post("", response_model=CategoryPublic)
def create_category(session: SessionDep, ctx: OrgAdminDep, data: CategoryCreate) -> Any:
    return service.create_category(session, ctx.organization, data)


@categories_router.get("/{category_id}", response_model=CategoryPublic)
def read_category(
    session: SessionDep, ctx: OrgContextDep, category_id: uuid.UUID
) -> Any:
    return service.get_category(session, ctx.organization, category_id)


@categories_router.patch("/{category_id}", response_model=CategoryPublic)
def update_category(
    session: SessionDep,
    ctx: OrgAdminDep,
    category_id: uuid.UUID,
    data: CategoryUpdate,
) -> Any:
    return service.update_category(session, ctx.organization, category_id, data)


@categories_router.delete("/{category_id}", response_model=Message)
def delete_category(
    session: SessionDep, ctx: OrgAdminDep, category_id: uuid.UUID
) -> Any:
    service.delete_category(session, ctx.organization, category_id)
    return Message(message="Categoría borrada")
