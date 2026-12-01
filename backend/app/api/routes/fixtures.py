"""Fixture de un cuadro: lo generado (fechas o rondas, cruces y partidos).

Lo lee cualquier miembro de la organización; lo gestiona su administrador. El armado lo
suman E3.7 (todos contra todos) y E3.8 (eliminación).
"""

import uuid
from typing import Any

from fastapi import APIRouter

from app.api.deps import OrgAdminDep, OrgContextDep, SessionDep
from app.models import FixturePublic, GroupFormat, Message, Tournament
from app.services import fixtures as service
from app.services import knockout_fixture
from app.services import stages as stages_service

router = APIRouter(
    prefix="/orgs/{org_slug}/tournaments/{tournament_id}/groups/{group_id}/fixture",
    tags=["fixtures"],
)


@router.get("", response_model=FixturePublic)
def read_fixture(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
) -> Any:
    """Las rondas del cuadro con sus cruces y partidos, y la etiqueta de cada lado.
    Vacío si todavía no se generó."""
    group = stages_service.get_group(session, ctx.organization, tournament_id, group_id)
    tournament = session.get(Tournament, tournament_id)
    assert tournament  # get_group ya lo buscó en la organización.
    labels = stages_service.load_format(session, tournament).slot_labels(group)
    if group.format == GroupFormat.KNOCKOUT:
        return knockout_fixture.fixture_public(session, group, labels)
    return service.fixture_public(session, group, labels)


@router.delete("", response_model=Message)
def delete_fixture(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
) -> Any:
    """Borra todo lo generado del cuadro, para poder cambiar su estructura o regenerarlo."""
    group = stages_service.get_group(session, ctx.organization, tournament_id, group_id)
    service.delete_fixture(session, group)
    return Message(message=f"Borraste el fixture de {group.name}")
