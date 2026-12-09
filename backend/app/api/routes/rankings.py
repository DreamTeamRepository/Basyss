"""Ranking de jugadores (E13.3): público, sin iniciar sesión. Cruza organizaciones, así
que no va bajo `/public/orgs/{org_slug}`; solo suma organizaciones reales que publican
(`app/services/rankings.py`)."""

import uuid
from typing import Any

from fastapi import APIRouter

from app.api.deps import SessionDep
from app.models import (
    PersonRankingPublic,
    RankingOptionsPublic,
    RankingPublic,
    RankingZone,
)
from app.services import rankings as service

router = APIRouter(prefix="/public/rankings", tags=["ranking"])


@router.get("", response_model=RankingPublic)
def read_public_ranking(
    session: SessionDep,
    ranking_category_id: uuid.UUID,
    zone: RankingZone,
    code: str,
) -> Any:
    """El ranking de una categoría de ranking en una ciudad (`zone=city`, `code` el de
    la localidad de Georef) o una provincia (`zone=province`, `code` el de la
    provincia): los jugadores mayores por valoración promedio de los últimos 12 meses,
    entre los que llegan al mínimo de partidos."""
    return service.ranking(session, ranking_category_id, zone, code)


@router.get("/options", response_model=RankingOptionsPublic)
def read_public_ranking_options(session: SessionDep) -> Any:
    """Las categorías de ranking con partidos que cuentan y sus ciudades y provincias."""
    return service.options(session)


@router.get("/people/{person_id}", response_model=PersonRankingPublic)
def read_public_person_ranking(session: SessionDep, person_id: uuid.UUID) -> Any:
    """Los lugares de una persona en los rankings de su ciudad y su provincia."""
    return service.person_places(session, person_id)
