"""Llave de un cuadro de eliminación (E3.8): la arma el administrador.

La lectura y el borrado son los del fixture de cualquier cuadro (`fixtures.py`).
"""

import uuid
from typing import Any

from fastapi import APIRouter

from app.api.deps import OrgAdminDep, SessionDep
from app.models import FixturePublic, Tournament
from app.services import knockout_fixture as service
from app.services import schedule
from app.services import stages as stages_service

router = APIRouter(
    prefix="/orgs/{org_slug}/tournaments/{tournament_id}/groups/{group_id}/fixture",
    tags=["fixtures"],
)


@router.post("/knockout", response_model=FixturePublic)
def generate_knockout_fixture(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
    regenerate: bool = False,
    discard_assignments: bool = False,
    draw: bool = False,
) -> Any:
    """Arma la llave del cuadro de eliminación con sus cupos en orden de siembra: una
    ronda por cada una de la llave, sus cruces y los partidos de cada serie.

    Si ya tiene fixture, hace falta `regenerate=true`; y si algún partido ya tiene fecha,
    sede, árbitros o planillero, además `discard_assignments=true` (se pierden).

    Con `draw=true`, antes sortea el orden de los cupos (al azar, independiente del
    anterior) y lo guarda. Solo si todos los cupos son equipos: con posiciones de otro
    cuadro, los cruces los define la tabla (409).
    """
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
