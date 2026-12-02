"""Armado del fixture de un cuadro todos contra todos (lo gestiona el administrador).

La lectura y el borrado del fixture están en `fixtures.py`.
"""

import uuid
from typing import Any

from fastapi import APIRouter

from app.api.deps import OrgAdminDep, SessionDep
from app.models import FixturePublic, Tournament
from app.services import round_robin_fixture as service
from app.services import schedule
from app.services import stages as stages_service

router = APIRouter(
    prefix="/orgs/{org_slug}/tournaments/{tournament_id}/groups/{group_id}/fixture",
    tags=["fixtures"],
)


@router.post("/round-robin", response_model=FixturePublic)
def generate_round_robin_fixture(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
    regenerate: bool = False,
    discard_assignments: bool = False,
    draw: bool = False,
) -> Any:
    """Arma las fechas y los partidos de un cuadro todos contra todos, con sus cupos en
    orden. Si ya tiene fixture, hace falta `regenerate=true`, y si algún partido ya tiene
    fecha, sede, árbitros o planillero, además `discard_assignments=true`.

    Con `draw=true`, antes sortea el orden de los cupos (al azar, independiente del
    anterior), lo guarda y arma el fixture con ese orden."""
    group = stages_service.get_group(session, ctx.organization, tournament_id, group_id)
    service.generate(
        session,
        ctx.organization,
        group,
        regenerate=regenerate,
        discard_assignments=discard_assignments,
        draw=draw,
    )
    tournament = session.get(Tournament, tournament_id)
    assert tournament  # get_group ya lo buscó en la organización.
    return schedule.group_fixture(session, ctx.organization, tournament, group)
