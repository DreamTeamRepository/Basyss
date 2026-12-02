"""La liga piloto en producción (E5.7): el Clausura 2026 Masters de la Liga Empresarial,
con lo real y nada inventado.

Carga, con los mismos endpoints que la pantalla (en el proceso, sin servidor), la
organización, su sede, los 7 equipos, la fase regular con los cruces y días reales, los
resultados de las fechas 1 a 6 y la fase final (Copa de Oro y Copa de Plata). No carga
usuarios, planteles, árbitros ni planillas: los planteles los cargan los delegados, y
los administradores de la liga entran con su invitación.

Uso (en el servidor, dentro del contenedor del backend):

    python -m app.seed_pilot

Si la organización ya existe, no hace nada.
"""

import logging

from sqlmodel import Session, select

from app.core.db import engine
from app.domain.scheduling import local_day
from app.models import Organization
from app.models.common import get_datetime_utc
from app.seed_demo import seed

SLUG = "liga-empresarial"
NAME = "Liga Empresarial"
TOURNAMENT = "Clausura 2026 Masters"

logger = logging.getLogger(__name__)


def main() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    with Session(engine) as session:
        if session.exec(select(Organization).where(Organization.slug == SLUG)).first():
            logger.info("Ya existe %s (/%s): no hago nada", NAME, SLUG)
            return
        with TestClient(app) as client:
            seed(
                session,
                client,
                local_day(get_datetime_utc()),
                demo=False,
                slug=SLUG,
                name=NAME,
                tournament_name=TOURNAMENT,
            )
    logger.info("Listo: %s en /%s, con el torneo %s", NAME, SLUG, TOURNAMENT)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
