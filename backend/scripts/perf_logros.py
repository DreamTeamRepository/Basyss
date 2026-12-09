"""Mide las páginas de logros (#262): cuántas consultas y cuánto tarda cada pedido.

Arma la demo con varias temporadas (`app.seed_demo --temporadas`): el Maxi y el Verano
suman las temporadas anteriores con los mismos jugadores, y una parte de ellos juega
también en la Liga Empresarial, así la persona elegida tiene logros en varios torneos.
Después mide, en el proceso (sin servidor, con `TestClient`):

- `GET /public/orgs/{slug}/tournaments/{t}/games/{g}/achievements` (logros del partido),
- `GET /public/people/{id}/achievements` (logros de la persona),
- `GET /public/orgs/{slug}/tournaments/{t}/players/{id}/season-summary` (resumen),
- `GET /public/orgs/{slug}/tournaments/{t}/round-awards` (premios de las fechas),

y escribe una tabla en Markdown (p50 y p95 en milisegundos, y las consultas de cada
pedido) en `--salida`, en `$GITHUB_STEP_SUMMARY` si existe y un JSON en `--json`.

Uso (desde `backend/`, con una base de desarrollo que se puede borrar):

    uv run python scripts/perf_logros.py --temporadas 4
    uv run python scripts/perf_logros.py --sin-semilla   # mide sobre lo que hay

Borra y vuelve a crear las organizaciones de demo. Solo corre con
`FASTAPI_ENV=development`. No es una prueba: no corta nada (el tope de consultas lo
cuida `tests/api/routes/test_achievements_queries.py`).
"""

import argparse
import json
import logging
import os
import statistics
import sys
import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import event, func
from sqlmodel import Session, col, select

from app import seed_demo
from app.core.config import settings
from app.core.db import engine
from app.domain.scheduling import local_day
from app.main import app
from app.models import (
    BoxScoreLine,
    Game,
    GameStatus,
    Group,
    Organization,
    OrgPerson,
    RosterEntry,
    Stage,
    get_datetime_utc,
)

logger = logging.getLogger(__name__)

COUNTED = (GameStatus.FINAL, GameStatus.CLOSED)


class QueryCounter:
    """Cuenta las consultas que llegan a la base."""

    def __init__(self) -> None:
        self.count = 0
        event.listen(engine, "before_cursor_execute", self._count)

    def _count(self, *_: Any) -> None:
        self.count += 1


def _person_with_most_tournaments(session: Session) -> tuple[Any, int]:
    """La persona con planilla en más torneos (y cuántos)."""
    row = session.exec(
        select(
            OrgPerson.person_id,
            func.count(func.distinct(Stage.tournament_id)).label("tournaments"),
        )
        .select_from(BoxScoreLine)
        .join(RosterEntry, col(RosterEntry.id) == col(BoxScoreLine.roster_entry_id))
        .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
        .join(Game, col(Game.id) == col(BoxScoreLine.game_id))
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .where(col(Game.status).in_(COUNTED))
        .group_by(col(OrgPerson.person_id))
        .order_by(
            func.count(func.distinct(Stage.tournament_id)).desc(),
            col(OrgPerson.person_id),
        )
    ).first()
    if row is None:
        raise SystemExit("No hay partidos con planilla: corré la semilla")
    return row[0], row[1]


def _games_of(session: Session, person_id: Any) -> list[tuple[Game, Any, str]]:
    """Los partidos con planilla de la persona: (partido, torneo, organización), del
    más nuevo al más viejo."""
    rows = session.exec(
        select(Game, Stage.tournament_id, Organization.slug)
        .select_from(BoxScoreLine)
        .join(RosterEntry, col(RosterEntry.id) == col(BoxScoreLine.roster_entry_id))
        .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
        .join(Game, col(Game.id) == col(BoxScoreLine.game_id))
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .join(Organization, col(Organization.id) == col(Game.organization_id))
        .where(OrgPerson.person_id == person_id, col(Game.status).in_(COUNTED))
        .order_by(col(Game.scheduled_at).desc().nulls_last())
    ).all()
    return [(game, tournament_id, slug) for game, tournament_id, slug in rows]


def _finished(session: Session, tournament_id: Any) -> bool:
    pending = session.exec(
        select(func.count())
        .select_from(Game)
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .where(Stage.tournament_id == tournament_id, col(Game.status).not_in(COUNTED))
    ).one()
    return pending == 0


def targets(session: Session) -> tuple[dict[str, str], dict[str, Any]]:
    person_id, tournaments = _person_with_most_tournaments(session)
    games = _games_of(session, person_id)
    game, tournament_id, slug = games[0]
    finished = next(
        ((t_id, org) for _, t_id, org in games if _finished(session, t_id)), None
    )
    api = settings.API_V1_STR
    urls = {
        "Logros del partido": f"{api}/public/orgs/{slug}/tournaments/{tournament_id}"
        f"/games/{game.id}/achievements",
        "Logros de la persona": f"{api}/public/people/{person_id}/achievements",
    }
    if finished:
        urls["Resumen de temporada"] = (
            f"{api}/public/orgs/{finished[1]}/tournaments/{finished[0]}"
            f"/players/{person_id}/season-summary"
        )
        urls["Premios de las fechas del torneo"] = (
            f"{api}/public/orgs/{finished[1]}/tournaments/{finished[0]}/round-awards"
        )
    context = {"person_id": str(person_id), "tournaments": tournaments}
    return urls, context


def measure(
    client: TestClient, counter: QueryCounter, url: str, repetitions: int
) -> dict[str, Any]:
    for _ in range(2):  # Calentar: la primera vez se compilan consultas y se importa.
        client.get(url).raise_for_status()
    times = []
    queries = []
    for _ in range(repetitions):
        counter.count = 0
        start = time.perf_counter()
        response = client.get(url)
        times.append((time.perf_counter() - start) * 1000)
        queries.append(counter.count)
        response.raise_for_status()
    percentiles = statistics.quantiles(times, n=100, method="inclusive")
    return {
        "url": url,
        "queries": max(queries),
        "p50_ms": round(statistics.median(times), 1),
        "p95_ms": round(percentiles[94], 1),
        "repetitions": repetitions,
    }


def table(results: dict[str, dict[str, Any]], context: dict[str, Any]) -> str:
    lines = [
        "## Rendimiento de los logros (#262)",
        "",
        f"Demo con {context['seasons']} temporadas; la persona medida tiene planilla en "
        f"{context['tournaments']} torneos. {context['repetitions']} pedidos por fila, "
        "en el proceso (`TestClient`).",
        "",
        "| Pedido | Consultas | p50 (ms) | p95 (ms) |",
        "| --- | ---: | ---: | ---: |",
    ]
    for name, r in results.items():
        lines.append(f"| {name} | {r['queries']} | {r['p50_ms']} | {r['p95_ms']} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--temporadas", type=int, default=4)
    parser.add_argument("--repeticiones", type=int, default=20)
    parser.add_argument(
        "--sin-semilla", action="store_true", help="Mide sin volver a armar la demo"
    )
    parser.add_argument("--salida", type=Path, default=Path("perf-logros.md"))
    parser.add_argument("--json", type=Path, default=Path("perf-logros.json"))
    args = parser.parse_args(argv)
    seed_demo.check_environment()
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    with Session(engine) as session:
        if not args.sin_semilla:
            seed_demo.remove(session)
            started = time.perf_counter()
            with TestClient(app) as client:
                seed_demo.seed_all(
                    session,
                    client,
                    local_day(get_datetime_utc()),
                    seasons=args.temporadas,
                )
            logger.info("Semilla lista en %.0f s", time.perf_counter() - started)
        urls, context = targets(session)
    context.update(seasons=args.temporadas, repetitions=args.repeticiones)

    counter = QueryCounter()
    with TestClient(app) as client:
        results = {
            name: measure(client, counter, url, args.repeticiones)
            for name, url in urls.items()
        }
    report = table(results, context)
    sys.stdout.write(report)
    args.salida.write_text(report, encoding="utf-8")
    args.json.write_text(
        json.dumps({"context": context, "results": results}, indent=2),
        encoding="utf-8",
    )
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(report)


if __name__ == "__main__":
    main()
