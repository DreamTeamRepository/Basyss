"""Fixture de un cuadro: lectura, borrado y el chequeo de si ya está generado.

Lo que se genera (fechas o rondas, cruces y partidos) lo arman E3.7 (todos contra todos)
y E3.8 (eliminación), cada una en su módulo. Este módulo no depende de cómo se armó.

Reglas que sostiene:
- Un cuadro con fixture no cambia su estructura (formato, opciones ni cupos): primero se
  borra el fixture (`ensure_no_fixture`, 409).
- Borrar el fixture borra todas las rondas del cuadro y, en cascada, sus cruces, partidos
  y árbitros.
"""

import uuid
from collections import defaultdict
from collections.abc import Mapping

from sqlmodel import Session, col, func, select

from app.domain.draw import draw_order
from app.domain.knockout import MatchupResult
from app.errors import ConflictError
from app.models import (
    FixturePublic,
    Game,
    GamePublic,
    GameReferee,
    GameStatus,
    Group,
    GroupFormat,
    GroupSlot,
    Matchup,
    MatchupPublic,
    MatchupSidePublic,
    OrgPerson,
    Round,
    RoundPublic,
    Stage,
)

TO_BE_DEFINED = "A definir"


def groups_with_fixture(session: Session, group_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    """De esos cuadros, los que ya tienen rondas o partidos generados."""
    if not group_ids:
        return set()
    with_rounds = session.exec(
        select(Round.group_id).where(col(Round.group_id).in_(group_ids)).distinct()
    ).all()
    with_games = session.exec(
        select(Game.group_id).where(col(Game.group_id).in_(group_ids)).distinct()
    ).all()
    return set(with_rounds) | set(with_games)


def draw_slots(session: Session, slots: list[GroupSlot]) -> list[GroupSlot]:
    """Sortea el orden de los cupos (sin confirmar): los renumera desde 1 en un orden al
    azar, independiente del anterior, y los devuelve en ese orden. Lo usan los armados
    que sortean (`draw`) antes de generar el fixture con el orden nuevo."""
    drawn = draw_order(slots)
    for seed, slot in enumerate(drawn, start=1):
        slot.seed = seed
        session.add(slot)
    session.flush()
    return drawn


def has_fixture(session: Session, group: Group) -> bool:
    return bool(groups_with_fixture(session, [group.id]))


def ensure_no_fixture(session: Session, group: Group) -> None:
    """409 si el cuadro ya tiene el fixture generado."""
    if has_fixture(session, group):
        raise ConflictError(
            f"{group.name} ya tiene el fixture generado. Para cambiar su formato o sus "
            "cupos, primero borrá el fixture del cuadro"
        )


def _matchup_label(number: int, result: MatchupResult) -> str:
    who = "Ganador" if result == MatchupResult.WINNER else "Perdedor"
    return f"{who} del cruce {number}"


def fixture_public(
    session: Session,
    group: Group,
    slot_labels: Mapping[uuid.UUID, str],
    slot_registrations: Mapping[uuid.UUID, uuid.UUID | None] | None = None,
) -> FixturePublic:
    """Las rondas del cuadro, en orden, con sus cruces y partidos y las etiquetas de cada
    lado (`slot_labels`: la de cada cupo del cuadro; `slot_registrations`: su equipo, si
    ya se sabe)."""
    registrations = slot_registrations or {}
    rounds = session.exec(
        select(Round).where(Round.group_id == group.id).order_by(col(Round.number))
    ).all()
    matchups = session.exec(
        select(Matchup)
        .where(Matchup.group_id == group.id)
        .order_by(col(Matchup.number))
    ).all()
    games = session.exec(
        select(Game)
        .where(Game.group_id == group.id)
        .order_by(col(Game.created_at), col(Game.game_number))
    ).all()
    referees: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    if games:
        for game_id, person_id in session.exec(
            select(GameReferee.game_id, OrgPerson.person_id)
            .join(OrgPerson, col(OrgPerson.id) == col(GameReferee.org_person_id))
            .where(col(GameReferee.game_id).in_([game.id for game in games]))
            .order_by(col(GameReferee.created_at))
        ).all():
            referees[game_id].append(person_id)

    numbers = {matchup.id: matchup.number for matchup in matchups}

    def side(
        slot_id: uuid.UUID | None,
        from_matchup_id: uuid.UUID | None = None,
        from_result: MatchupResult | None = None,
    ) -> MatchupSidePublic:
        if slot_id is not None:
            label = slot_labels.get(slot_id, TO_BE_DEFINED)
        elif from_matchup_id is not None and from_result is not None:
            label = _matchup_label(numbers[from_matchup_id], from_result)
        else:
            label = TO_BE_DEFINED
        return MatchupSidePublic(
            slot_id=slot_id,
            from_matchup_id=from_matchup_id,
            from_result=from_result,
            label=label,
            registration_id=registrations.get(slot_id) if slot_id else None,
        )

    matchup_sides: dict[uuid.UUID, tuple[MatchupSidePublic, MatchupSidePublic]] = {}
    matchups_by_round: dict[uuid.UUID, list[MatchupPublic]] = defaultdict(list)
    for matchup in matchups:
        home = side(
            matchup.home_slot_id,
            matchup.home_from_matchup_id,
            matchup.home_from_result,
        )
        away = side(
            matchup.away_slot_id,
            matchup.away_from_matchup_id,
            matchup.away_from_result,
        )
        matchup_sides[matchup.id] = (home, away)
        matchups_by_round[matchup.round_id].append(
            MatchupPublic(
                id=matchup.id,
                round_id=matchup.round_id,
                number=matchup.number,
                best_of=matchup.best_of,
                home=home,
                away=away,
            )
        )

    games_by_round: dict[uuid.UUID, list[GamePublic]] = defaultdict(list)
    for game in games:
        # En eliminación los lados salen del cruce, salvo que el partido tenga sus cupos.
        from_matchup = matchup_sides.get(game.matchup_id) if game.matchup_id else None
        home = (
            side(game.home_slot_id)
            if game.home_slot_id or not from_matchup
            else from_matchup[0]
        )
        away = (
            side(game.away_slot_id)
            if game.away_slot_id or not from_matchup
            else from_matchup[1]
        )
        games_by_round[game.round_id].append(
            GamePublic(
                id=game.id,
                group_id=game.group_id,
                round_id=game.round_id,
                matchup_id=game.matchup_id,
                game_number=game.game_number,
                status=game.status,
                home=home,
                away=away,
                scheduled_at=game.scheduled_at,
                venue_id=game.venue_id,
                scorekeeper_user_id=game.scorekeeper_user_id,
                referee_ids=referees[game.id],
                home_score=game.home_score,
                away_score=game.away_score,
                periods=game.periods,
                outcome=game.outcome,
                loser_side=game.loser_side,
                detail_level=game.detail_level,
            )
        )

    def byes(round_id: uuid.UUID) -> list[MatchupSidePublic]:
        """Todos contra todos: los cupos (en orden) que no juegan en la fecha."""
        if group.format != GroupFormat.ROUND_ROBIN or not games_by_round[round_id]:
            return []
        playing = {
            slot_id
            for game in games_by_round[round_id]
            for slot_id in (game.home.slot_id, game.away.slot_id)
        }
        return [side(slot_id) for slot_id in slot_labels if slot_id not in playing]

    return FixturePublic(
        group_id=group.id,
        rounds=[
            RoundPublic(
                id=round_.id,
                number=round_.number,
                name=round_.name,
                matchups=matchups_by_round[round_.id],
                games=games_by_round[round_.id],
                byes=byes(round_.id),
            )
            for round_ in rounds
        ],
    )


def ensure_no_played_games(session: Session, group: Group, action: str) -> None:
    """409 si algún partido del cuadro ya empezó o terminó: borrarlo o rearmarlo
    perdería sus resultados. `action`: "borrar el fixture", "regenerar la llave"."""
    played = session.exec(
        select(func.count())
        .select_from(Game)
        .where(Game.group_id == group.id, Game.status != GameStatus.SCHEDULED)
    ).one()
    if played:
        raise ConflictError(
            f"No se puede {action} de {group.name}: tiene "
            f"{'1 partido jugado' if played == 1 else f'{played} partidos jugados'}"
        )


def delete_fixture(session: Session, group: Group) -> None:
    """Borra todo lo generado del cuadro: rondas y, en cascada, cruces, partidos y
    árbitros. No si tiene partidos jugados (409)."""
    ensure_no_played_games(session, group, "borrar el fixture")
    # Las rondas se llevan en cascada (en la base) sus cruces y partidos.
    for round_ in session.exec(select(Round).where(Round.group_id == group.id)).all():
        session.delete(round_)
    refresh_projections(session, group)
    session.commit()


def refresh_projections(session: Session, group: Group) -> None:
    """Rehace las proyecciones del torneo del cuadro (`projections`), sin commit: un
    fixture nuevo o borrado cambia si terminó el torneo."""
    # Adentro: `projections` arma el fixture con este módulo.
    from app.services import projections

    stage = session.get(Stage, group.stage_id)
    assert stage  # Clave obligatoria.
    projections.refresh_tournament(session, stage.tournament_id)
