"""Reconstruye desde cero las proyecciones de cada torneo: la tabla de posiciones de sus
cuadros (E4.3), las estadísticas acumuladas de los jugadores (E6.3) y los premios (MVP
del partido, MVP y equipo ideal de la fecha, partido más parejo y si terminó; #262,
ADR 0013), con `app/services/projections.py`.

Uso: `uv run python -m app.rebuild_standings` (desde backend/). Da lo mismo que lo
guardado; sirve si algo no cierra, si cambió cómo se calcula (`STANDINGS_VERSION`) o
para llenar los premios la primera vez (la migración crea sus tablas vacías: hasta
correrlo, los logros se muestran sin premios).

Al final asigna los links propios que falten (E13.2, como `app.assign_profile_links`).

Los demás logros (E12.1: récord, hito, racha, doble-doble y triple-doble) no tienen
tabla: se calculan al leer desde las planillas y los premios guardados
(`app/services/achievements.py`).
"""

import logging

from sqlmodel import Session

from app.core.db import engine
from app.services import projections

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main() -> None:
    with Session(engine) as session:
        tournaments = projections.rebuild_all(session)
    logger.info(
        "Proyecciones reconstruidas (tabla, estadísticas y premios): %d torneos",
        tournaments,
    )


if __name__ == "__main__":
    main()
