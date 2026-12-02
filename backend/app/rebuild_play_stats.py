"""Rehace las proyecciones de todos los partidos cargados jugada a jugada (E7.4).

Uso (desde `backend/`): `uv run python -m app.rebuild_play_stats`
"""

import logging

from sqlmodel import Session

from app.core.db import engine
from app.services.plays import rebuild_all

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main() -> None:
    with Session(engine) as session:
        count = rebuild_all(session)
    logger.info("Proyecciones rehechas: %s partidos", count)


if __name__ == "__main__":
    main()
