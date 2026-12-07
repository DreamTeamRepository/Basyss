"""Reconstruye desde cero las proyecciones: la tabla de posiciones de todos los cuadros
(E4.3) y las estadísticas acumuladas de los jugadores (E6.3).

Uso: `uv run python -m app.rebuild_standings` (desde backend/). Da lo mismo que la tabla
guardada; sirve si algo no cierra o si cambió cómo se calcula (`STANDINGS_VERSION`).

Los logros (E12.1) no tienen tabla: se calculan desde las planillas al leer
(`app/services/achievements.py`), así que no hay nada de ellos que reconstruir acá.
"""

import logging

from sqlmodel import Session

from app.core.db import engine
from app.services import player_stats
from app.services.standings import rebuild_all

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main() -> None:
    with Session(engine) as session:
        count = rebuild_all(session)
        tournaments = player_stats.rebuild_all(session)
    logger.info("Tablas reconstruidas: %d cuadros", count)
    logger.info("Estadísticas reconstruidas: %d torneos", tournaments)


if __name__ == "__main__":
    main()
