"""Tabla de posiciones de un cuadro todos contra todos (E4.3): la ve cualquier miembro y
el administrador la reconstruye desde cero."""

import uuid
from typing import Any

from fastapi import APIRouter

from app.api.deps import OrgAdminDep, OrgContextDep, SessionDep
from app.models import StandingsPublic
from app.services import stages as stages_service
from app.services import standings as service

router = APIRouter(
    prefix="/orgs/{org_slug}/tournaments/{tournament_id}/groups/{group_id}/standings",
    tags=["standings"],
)


@router.get("", response_model=StandingsPublic)
def read_standings(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
) -> Any:
    """La tabla del cuadro, en orden. 409 si el cuadro es de eliminación."""
    group = stages_service.get_group(session, ctx.organization, tournament_id, group_id)
    return service.read_standings(session, group)


@router.post("/rebuild", response_model=StandingsPublic)
def rebuild_standings(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
) -> Any:
    """Reconstruye la tabla desde cero con los partidos terminados."""
    group = stages_service.get_group(session, ctx.organization, tournament_id, group_id)
    service.refresh_group(session, group.id)
    session.commit()
    return service.read_standings(session, group)
