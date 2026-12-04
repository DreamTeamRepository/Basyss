"""El Inicio de la organización y la búsqueda (Ctrl K). Los ven todos los miembros; lo
que falta hacer es del administrador, y las personas, de quien las puede consultar."""

from typing import Annotated, Any

from fastapi import APIRouter, Query

from app.api.deps import OrgContextDep, SessionDep
from app.models import OrgHome, OrgRole, OrgSearch, get_datetime_utc
from app.services import home as service
from app.services import search as search_service

router = APIRouter(prefix="/orgs/{org_slug}", tags=["home"])

# Los mismos que pueden consultar personas (`people.ReaderDep`).
PEOPLE_READERS = (
    OrgRole.ORG_ADMIN,
    OrgRole.DELEGATE,
    OrgRole.SCOREKEEPER,
    OrgRole.COACH,
    OrgRole.REFEREE,
)


@router.get("/home", response_model=OrgHome)
def read_home(session: SessionDep, ctx: OrgContextDep) -> Any:
    """Partidos en vivo, los de los próximos días, los últimos resultados y el avance
    de los torneos; para el administrador, además, lo que falta hacer y los pasos para
    poner en marcha la organización."""
    return service.org_home(
        session,
        ctx.organization,
        is_admin=ctx.has_role(OrgRole.ORG_ADMIN),
        now=get_datetime_utc(),
    )


@router.get("/search", response_model=OrgSearch)
def search(
    session: SessionDep,
    ctx: OrgContextDep,
    q: Annotated[str, Query(min_length=2, max_length=100)],
) -> Any:
    """Torneos, equipos (con sus inscripciones), personas y sedes que contienen `q`."""
    return search_service.search(
        session, ctx.organization, q, people=ctx.has_role(*PEOPLE_READERS)
    )
