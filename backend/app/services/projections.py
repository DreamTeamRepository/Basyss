"""Las proyecciones guardadas de un torneo (ADR 0002 y 0013): la tabla de posiciones de
sus cuadros todos contra todos (`standings`), las estadísticas de sus jugadores
(`player_stats`) y sus premios (`round_awards`).

`refresh_tournament` las rehace las tres desde cero, sin commit, en la misma transacción
que cambia algo de un partido del torneo. Se llama desde:

- la planilla de un partido terminado (`box_scores.save_box_score`) y las jugadas de un
  partido terminado, que son correcciones (`plays.rebuild`); las de un partido en vivo
  no, porque un partido en vivo no cuenta para ninguna de las tres;
- el estado (`game_status.change_status`) y el resultado o W.O. (`results.save_result`):
  definen si una fecha está completa y quién pasa en eliminación;
- lo que cambia el fixture o el torneo entero (`fixture_for` y si terminó): generar o
  borrar un fixture (`round_robin_fixture.generate`, `knockout_fixture.generate`,
  `fixtures.delete_fixture`), sumar, borrar, editar o reordenar fases y cuadros
  (`stages`) y el reglamento (`tournaments.update_tournament`);
- la fusión de dos personas de la misma organización (`people.merge_people`), que borra
  la persona en la organización de origen.

Al final asigna el link propio (E13.2, `profile_links.refresh_tournament`) a quienes
tienen su primer partido que cuenta en el torneo siendo mayores.

`rebuild_all` las reconstruye para todos los torneos (`python -m app.rebuild_standings`).
"""

import uuid

from sqlmodel import Session, col, select

from app.models import Game, GameStatus, Group, GroupFormat, Stage, Tournament
from app.services import player_stats, profile_links, round_awards, standings

COUNTED = (GameStatus.FINAL, GameStatus.CLOSED)


def refresh_tournament(session: Session, tournament_id: uuid.UUID) -> None:
    """Rehace la tabla, las estadísticas y los premios del torneo. Sin commit."""
    session.flush()
    groups = session.exec(
        select(Group.id)
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .where(
            Stage.tournament_id == tournament_id,
            Group.format == GroupFormat.ROUND_ROBIN,
        )
    ).all()
    for group_id in groups:
        standings.refresh_group(session, group_id)
    player_stats.refresh_tournament(session, tournament_id)
    round_awards.refresh_tournament(session, tournament_id)
    profile_links.refresh_tournament(session, tournament_id)


def refresh_game(session: Session, game: Game) -> None:
    """Las del torneo del partido."""
    refresh_tournament(session, player_stats.tournament_of_game(session, game))


def counts(game: Game) -> bool:
    """Si el partido cuenta para las proyecciones (finalizado o cerrado)."""
    return game.status in COUNTED


def rebuild_all(session: Session) -> int:
    """Reconstruye las proyecciones de todos los torneos y asigna los links propios que
    falten (o cambien). Devuelve cuántos torneos."""
    ids = session.exec(select(Tournament.id)).all()
    for tournament_id in ids:
        refresh_tournament(session, tournament_id)
    profile_links.assign_all(session)
    session.commit()
    return len(ids)
