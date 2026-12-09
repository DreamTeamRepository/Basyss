"""Provincias y localidades de Georef (ADR 0014): públicas y sin organización, para el
selector de ciudad."""

from typing import Annotated, Any

from fastapi import APIRouter, Query, Response

from app.models import LocalitiesPublic, ProvincesPublic
from app.services import geo as service

router = APIRouter(prefix="/geo", tags=["geo"])

# Cambia solo cuando se actualiza la copia (con un deploy): el navegador la guarda un día.
CACHE_CONTROL = "public, max-age=86400"


@router.get("/provinces", response_model=ProvincesPublic)
def read_provinces(response: Response) -> Any:
    """Las provincias de Argentina, por nombre."""
    response.headers["Cache-Control"] = CACHE_CONTROL
    return ProvincesPublic(data=service.list_provinces())


@router.get("/localities", response_model=LocalitiesPublic)
def read_localities(
    response: Response,
    province: Annotated[
        str, Query(max_length=10, description="Código de la provincia")
    ],
) -> Any:
    """Todas las localidades de una provincia, por nombre, con su departamento."""
    response.headers["Cache-Control"] = CACHE_CONTROL
    return LocalitiesPublic(data=service.list_localities(province))
