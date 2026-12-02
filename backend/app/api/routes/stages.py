"""Fases de un torneo, sus cuadros y los cupos de cada cuadro (ADR 0008).

Los lee cualquier miembro de la organización; los gestiona su administrador.
"""

import uuid
from typing import Any

from fastapi import APIRouter

from app.api.deps import OrgAdminDep, OrgContextDep, SessionDep
from app.models import (
    GroupCreate,
    GroupOrder,
    GroupPublic,
    GroupUpdate,
    Message,
    SlotOrder,
    SlotsCreate,
    StageCreate,
    StageOrder,
    StagePublic,
    StagesPublic,
    StageUpdate,
)
from app.services import stages as service

router = APIRouter(
    prefix="/orgs/{org_slug}/tournaments/{tournament_id}/stages", tags=["stages"]
)


@router.get("", response_model=StagesPublic)
def read_stages(
    session: SessionDep, ctx: OrgContextDep, tournament_id: uuid.UUID
) -> Any:
    """Las fases del torneo en orden, con sus cuadros y los cupos de cada uno."""
    stages = service.list_stages(session, ctx.organization, tournament_id)
    return StagesPublic(data=stages, count=len(stages))


@router.post("", response_model=StagePublic)
def create_stage(
    session: SessionDep, ctx: OrgAdminDep, tournament_id: uuid.UUID, data: StageCreate
) -> Any:
    """Suma una fase al final del torneo."""
    stage = service.create_stage(session, ctx.organization, tournament_id, data.name)
    return service.stage_public(session, stage)


@router.put("/order", response_model=StagesPublic)
def reorder_stages(
    session: SessionDep, ctx: OrgAdminDep, tournament_id: uuid.UUID, data: StageOrder
) -> Any:
    """Reordena las fases: hay que mandarlas todas, en el orden nuevo."""
    stages = service.reorder_stages(
        session, ctx.organization, tournament_id, data.stage_ids
    )
    return StagesPublic(data=stages, count=len(stages))


@router.get("/{stage_id}", response_model=StagePublic)
def read_stage(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    stage_id: uuid.UUID,
) -> Any:
    stage = service.get_stage(session, ctx.organization, tournament_id, stage_id)
    return service.stage_public(session, stage)


@router.patch("/{stage_id}", response_model=StagePublic)
def update_stage(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    stage_id: uuid.UUID,
    data: StageUpdate,
) -> Any:
    stage = service.update_stage(
        session, ctx.organization, tournament_id, stage_id, data.name
    )
    return service.stage_public(session, stage)


@router.delete("/{stage_id}", response_model=Message)
def delete_stage(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    stage_id: uuid.UUID,
) -> Any:
    """Borra la fase con sus cuadros, sus cupos y lo generado de cada cuadro."""
    stage = service.delete_stage(session, ctx.organization, tournament_id, stage_id)
    return Message(message=f"Borraste la fase {stage.name}")


@router.post("/{stage_id}/groups", response_model=GroupPublic)
def create_group(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    stage_id: uuid.UUID,
    data: GroupCreate,
) -> Any:
    """Crea un cuadro en la fase. Con `slots`, nace con esos cupos: por ejemplo, todos
    los inscriptos (en el orden en que se mandan) o las posiciones 1 a 4 de otro cuadro."""
    group = service.create_group(
        session, ctx.organization, tournament_id, stage_id, data
    )
    return service.group_public(session, group)


@router.put("/{stage_id}/groups/order", response_model=StagePublic)
def reorder_groups(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    stage_id: uuid.UUID,
    data: GroupOrder,
) -> Any:
    """Reordena los cuadros de la fase: hay que mandarlos todos, en el orden nuevo. Es
    solo cómo se muestran (se juegan en paralelo): no cambia cupos ni fixture."""
    stage = service.reorder_groups(
        session, ctx.organization, tournament_id, stage_id, data.group_ids
    )
    return service.stage_public(session, stage)


groups_router = APIRouter(
    prefix="/orgs/{org_slug}/tournaments/{tournament_id}/groups", tags=["groups"]
)


@groups_router.get("/{group_id}", response_model=GroupPublic)
def read_group(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
) -> Any:
    group = service.get_group(session, ctx.organization, tournament_id, group_id)
    return service.group_public(session, group)


@groups_router.patch("/{group_id}", response_model=GroupPublic)
def update_group(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
    data: GroupUpdate,
) -> Any:
    """El nombre se cambia siempre; el formato y sus opciones, solo sin fixture."""
    group = service.update_group(
        session, ctx.organization, tournament_id, group_id, data
    )
    return service.group_public(session, group)


@groups_router.delete("/{group_id}", response_model=Message)
def delete_group(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
) -> Any:
    """Borra el cuadro con sus cupos, sus rondas, sus cruces y sus partidos."""
    group = service.delete_group(session, ctx.organization, tournament_id, group_id)
    return Message(message=f"Borraste el cuadro {group.name}")


@groups_router.post("/{group_id}/slots", response_model=GroupPublic)
def add_slots(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
    data: SlotsCreate,
) -> Any:
    """Suma cupos al final del cuadro: equipos inscriptos o un rango de posiciones de un
    cuadro de una fase anterior."""
    group = service.add_slots(session, ctx.organization, tournament_id, group_id, data)
    return service.group_public(session, group)


@groups_router.put("/{group_id}/slots/order", response_model=GroupPublic)
def reorder_slots(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
    data: SlotOrder,
) -> Any:
    """Reordena los cupos: hay que mandarlos todos; el primero pasa a ser el cupo 1."""
    group = service.reorder_slots(
        session, ctx.organization, tournament_id, group_id, data.slot_ids
    )
    return service.group_public(session, group)


@groups_router.delete("/{group_id}/slots/{slot_id}", response_model=GroupPublic)
def delete_slot(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
    slot_id: uuid.UUID,
) -> Any:
    """Saca el cupo del cuadro; los que siguen suben un lugar."""
    group = service.delete_slot(
        session, ctx.organization, tournament_id, group_id, slot_id
    )
    return service.group_public(session, group)
