"""El catálogo de categorías de ranking (ADR 0014): lo lee cualquiera (para los
selectores) y solo lo gestiona el administrador de la plataforma."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import SessionDep, get_current_active_superuser
from app.models import (
    RankingCategoriesPublic,
    RankingCategoryCreate,
    RankingCategoryPublic,
    RankingCategoryUpdate,
)
from app.services import ranking_categories as service

router = APIRouter(prefix="/ranking-categories", tags=["ranking-categories"])


@router.get("", response_model=RankingCategoriesPublic)
def read_ranking_categories(session: SessionDep) -> Any:
    """El catálogo, por rama y edad mínima."""
    return RankingCategoriesPublic(
        data=[
            RankingCategoryPublic.model_validate(item)
            for item in service.list_ranking_categories(session)
        ]
    )


@router.post(
    "",
    response_model=RankingCategoryPublic,
    dependencies=[Depends(get_current_active_superuser)],
)
def create_ranking_category(session: SessionDep, data: RankingCategoryCreate) -> Any:
    """Suma una categoría al catálogo (administrador de la plataforma)."""
    return service.create_ranking_category(session, data)


@router.patch(
    "/{ranking_category_id}",
    response_model=RankingCategoryPublic,
    dependencies=[Depends(get_current_active_superuser)],
)
def update_ranking_category(
    session: SessionDep, ranking_category_id: uuid.UUID, data: RankingCategoryUpdate
) -> Any:
    """Cambia una categoría del catálogo (administrador de la plataforma)."""
    return service.update_ranking_category(session, ranking_category_id, data)
