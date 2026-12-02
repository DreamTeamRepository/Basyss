"""Reconstruye desde cero la tabla de posiciones de todos los cuadros (E4.3).

Uso: `uv run python -m app.rebuild_standings` (desde backend/). Da lo mismo que la tabla
guardada; sirve si algo no cierra o si cambió cómo se calcula (`STANDINGS_VERSION`).
"""

import logging

from sqlmodel import Session

from app.core.db import engine
from app.services.standings import rebuild_all

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main() -> None:
    with Session(engine) as session:
        count = rebuild_all(session)
    logger.info("Tablas reconstruidas: %d cuadros", count)


if __name__ == "__main__":
    main()
