"""Tabla de posiciones de los cuadros todos contra todos (E4.3).

Reglas que sostiene este módulo (el cálculo está en `app/domain/standings.py`):
- La tabla guardada (`StandingRow`) se reescribe entera, en la misma transacción, cada
  vez que cambia algo que la afecta: un resultado o un estado (con las demás
  proyecciones del torneo, `projections.refresh_tournament`). `refresh_group` no hace
  commit.
- `rebuild_all` la reconstruye desde cero para todos los cuadros; el comando
  `python -m app.rebuild_standings` rehace todas las proyecciones
  (`projections.rebuild_all`). Da lo mismo que la guardada.
- Solo los cuadros todos contra todos tienen tabla (409 en la API para los demás).
"""

import uuid
from collections import defaultdict

from sqlmodel import Session, col, delete, func, select

from app.domain.results import Outcome, Side, stored_result
from app.domain.ruleset import effective_ruleset
from app.domain.standings import (
    CRITERION_NAMES,
    STANDINGS_VERSION,
    Criterion,
    FinishedGame,
    compute_standings,
)
from app.errors import ConflictError
from app.models import (
    Game,
    GameStatus,
    Group,
    GroupFormat,
    GroupSlot,
    Round,
    Stage,
    StandingRow,
    StandingRowPublic,
    StandingsPublic,
    StandingZonePublic,
    Tournament,
    get_datetime_utc,
)
from app.services.stages import TournamentFormat, load_format

COUNTED = (GameStatus.FINAL, GameStatus.CLOSED)


def _tournament(session: Session, group: Group) -> Tournament:
    stage = session.get(Stage, group.stage_id)
    assert stage
    tournament = session.get(Tournament, stage.tournament_id)
    assert tournament
    return tournament


def finished_games(session: Session, group: Group) -> list[FinishedGame[uuid.UUID]]:
    games = session.exec(
        select(Game)
        .where(
            Game.group_id == group.id,
            col(Game.status).in_(COUNTED),
            col(Game.outcome).is_not(None),
        )
        .order_by(col(Game.created_at), col(Game.id))
    ).all()
    finished: list[FinishedGame[uuid.UUID]] = []
    for game in games:
        assert game.home_score is not None and game.away_score is not None
        assert game.outcome is not None
        assert game.home_slot_id is not None and game.away_slot_id is not None
        result = stored_result(
            game.home_score,
            game.away_score,
            Outcome(game.outcome),
            Side(game.loser_side) if game.loser_side else None,
        )
        finished.append(FinishedGame(game.home_slot_id, game.away_slot_id, result))
    return finished


def compute_rows(session: Session, group: Group) -> list[StandingRow]:
    """La tabla calculada desde cero (sin guardar)."""
    slots = session.exec(
        select(GroupSlot.id)
        .where(GroupSlot.group_id == group.id)
        .order_by(col(GroupSlot.seed))
    ).all()
    ruleset = effective_ruleset(_tournament(session, group).ruleset)
    return [
        StandingRow(
            group_id=group.id,
            slot_id=row.slot,
            position=row.position,
            played=row.played,
            won=row.won,
            lost=row.lost,
            points_for=row.points_for,
            points_against=row.points_against,
            points=row.points,
            criterion=row.criterion,
            version=STANDINGS_VERSION,
        )
        for row in compute_standings(
            list(slots), finished_games(session, group), ruleset
        )
    ]


def refresh_group(session: Session, group_id: uuid.UUID) -> None:
    """Reescribe la tabla guardada del cuadro (si es todos contra todos). Sin commit."""
    group = session.get(Group, group_id)
    if not group or group.format != GroupFormat.ROUND_ROBIN:
        return
    session.exec(delete(StandingRow).where(col(StandingRow.group_id) == group.id))
    now = get_datetime_utc()
    for row in compute_rows(session, group):
        row.updated_at = now
        session.add(row)


def rebuild_all(session: Session) -> int:
    """Reconstruye la tabla de todos los cuadros todos contra todos. Devuelve cuántos."""
    groups = session.exec(
        select(Group.id).where(Group.format == GroupFormat.ROUND_ROBIN)
    ).all()
    for group_id in groups:
        refresh_group(session, group_id)
    session.commit()
    return len(groups)


def zones(fmt: TournamentFormat, group: Group) -> list[StandingZonePublic]:
    """A qué cuadro va cada puesto: los cupos de otros cuadros que toman posiciones de
    este, agrupados por cuadro de destino y ordenados por el primer puesto."""
    positions: dict[uuid.UUID, list[int]] = defaultdict(list)
    for target in fmt.groups:
        for slot in fmt.slots[target.id]:
            if slot.source_group_id == group.id:
                assert slot.source_position is not None
                positions[target.id].append(slot.source_position)
    return sorted(
        (
            StandingZonePublic(
                group_id=target_id,
                name=fmt.source_name(fmt.group_by_id[target_id]),
                positions=sorted(found),
            )
            for target_id, found in positions.items()
        ),
        key=lambda zone: zone.positions[0],
    )


def last_round(session: Session, group: Group) -> str | None:
    """La última fecha con resultados, si terminaron todos sus partidos y los de las
    fechas anteriores: con una fecha a medias, la tabla no es "después de" ninguna."""
    rounds = session.exec(
        select(
            Round.name,
            func.count(),
            func.count().filter(col(Game.status).in_(COUNTED)),
        )
        .join(Game, col(Game.round_id) == col(Round.id))
        .where(Round.group_id == group.id)
        .group_by(col(Round.id), col(Round.name), col(Round.number))
        .order_by(col(Round.number))
    ).all()
    last = None
    for index, (name, total, done) in enumerate(rounds):
        if done < total:
            # Una fecha sin terminar: si ella o alguna posterior tiene resultados, la
            # tabla está a mitad de camino.
            return None if any(d for _, _, d in rounds[index:]) else last
        last = name
    return last


def read_standings(session: Session, group: Group) -> StandingsPublic:
    if group.format != GroupFormat.ROUND_ROBIN:
        raise ConflictError(
            f"{group.name} es de eliminación: no tiene tabla de posiciones"
        )
    rows = session.exec(
        select(StandingRow)
        .where(StandingRow.group_id == group.id)
        .order_by(col(StandingRow.position))
    ).all()
    if not rows:
        # Antes del primer resultado (o de una tabla nunca guardada): la de cero.
        rows = compute_rows(session, group)
    fmt = load_format(session, _tournament(session, group))
    slots = {slot.id: slot for slot in fmt.slots[group.id]}
    return StandingsPublic(
        group_id=group.id,
        rows=[
            StandingRowPublic(
                position=row.position,
                slot_id=row.slot_id,
                label=(public := fmt.slot_public(slots[row.slot_id])).label,
                team=public.team,
                played=row.played,
                won=row.won,
                lost=row.lost,
                points_for=row.points_for,
                points_against=row.points_against,
                diff=row.points_for - row.points_against,
                points=row.points,
                criterion=row.criterion,
                criterion_name=CRITERION_NAMES[Criterion(row.criterion)],
            )
            for row in rows
        ],
        zones=zones(fmt, group),
        last_round=last_round(session, group),
    )
