"""Asigna los links propios del perfil de carrera (E13.2) a todas las personas que les
corresponde: mayores con un partido que cuenta en una organización de su carrera. Las
que ya tienen el suyo lo conservan; las de demo que pasaron a tener partidos reales
reciben el link normal (el de demo redirige).

Uso: `uv run python -m app.assign_profile_links` (desde backend/). Es idempotente: se
puede correr cuantas veces haga falta. Después del deploy de E13.2 hay que correrlo una
vez (la migración agrega la columna vacía); `app.rebuild_standings` también lo hace.
"""

import logging

from sqlmodel import Session

from app.core.db import engine
from app.services import profile_links

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main() -> None:
    with Session(engine) as session:
        count = profile_links.assign_all(session)
    logger.info("Links propios asignados: %d personas con link", count)


if __name__ == "__main__":
    main()
