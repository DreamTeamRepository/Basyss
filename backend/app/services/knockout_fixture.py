"""Llave de un cuadro de eliminación: rondas, cruces y partidos (E3.8).

La llave la arma el dominio puro (`build_knockout`) con los cupos en orden de siembra;
este módulo la guarda y completa su lectura.

Reglas que sostiene:
- Solo un cuadro de eliminación, con al menos 2 cupos (4 si juega el tercer puesto).
- Una ronda por cada una de la llave ("Semifinal", "Final", "Tercer puesto"), un cruce por
  cada uno con sus lados (un cupo, el ganador o perdedor de otro cruce, o a definir en las
  rondas intermedias del reacomodo mejor contra peor) y, por cada cruce, los partidos de su
  serie (1..`best_of`), programados y sin fecha, sede, árbitros ni planillero.
- Con `draw`, antes de armarla se sortea el orden de los cupos (al azar, independiente del
  anterior) y se guarda: la llave sale de ese orden nuevo. Solo con cupos de equipos: si
  alguno es la posición de otro cuadro, la siembra la define la tabla (409).
- Un cuadro con fixture no se vuelve a armar salvo que se pida regenerarlo. Si algún
  partido ya tiene fecha, sede, árbitros o planillero, regenerar pide además confirmar que
  se pierden esas asignaciones. Borrar y volver a armar va en una sola transacción.
- En la lectura: la localía de cada partido de la serie (`top_side_hosts`, que depende de
  cuántos partidos tiene la serie), los partidos
  que se juegan solo si hacen falta (`if_needed`) y los cupos que pasan directo la
  primera ronda.
"""

import uuid
from collections.abc import Mapping

from sqlmodel import Session, col, select

from app.domain.knockout import THIRD_PLACE as THIRD_PLACE_NAME
from app.domain.knockout import (
    THIRD_PLACE_MIN_SLOTS,
    FromMatchup,
    MatchupResult,
    SeedSide,
    Side,
    build_knockout,
    if_needed,
    reseed_next_round,
    top_side_hosts,
)
from app.domain.results import Side as ResultSide
from app.domain.results import stored_result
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
    MatchupSidePublic,
    Organization,
    Round,
)
from app.services import fixtures

MIN_SLOTS = 2


def _slots(session: Session, group: Group) -> list[GroupSlot]:
    return list(
        session.exec(
            select(GroupSlot)
            .where(GroupSlot.group_id == group.id)
            .order_by(col(GroupSlot.seed))
        ).all()
    )


def has_assignments(session: Session, group: Group) -> bool:
    """Si algún partido del cuadro ya tiene fecha, sede, planillero o árbitros."""
    assigned = session.exec(
        select(Game.id)
        .where(
            Game.group_id == group.id,
            col(Game.scheduled_at).is_not(None)
            | col(Game.venue_id).is_not(None)
            | col(Game.scorekeeper_user_id).is_not(None),
        )
        .limit(1)
    ).first()
    if assigned:
        return True
    refereed = session.exec(
        select(GameReferee.id)
        .join(Game, col(Game.id) == col(GameReferee.game_id))
        .where(Game.group_id == group.id)
        .limit(1)
    ).first()
    return refereed is not None


def _check_can_build(
    session: Session,
    group: Group,
    slot_count: int,
    regenerate: bool,
    discard_assignments: bool,
) -> None:
    if group.format != GroupFormat.KNOCKOUT:
        raise ConflictError(
            f"{group.name} no es un cuadro de eliminación: su fixture no es una llave"
        )
    if slot_count < MIN_SLOTS:
        raise ConflictError(
            f"Para armar la llave, {group.name} necesita al menos {MIN_SLOTS} cupos "
            f"(tiene {slot_count})"
        )
    if group.third_place and slot_count < THIRD_PLACE_MIN_SLOTS:
        raise ConflictError(
            f"{group.name} juega el partido por el tercer puesto, que necesita al menos "
            f"{THIRD_PLACE_MIN_SLOTS} cupos (tiene {slot_count})"
        )
    if not fixtures.has_fixture(session, group):
        return
    if not regenerate:
        raise ConflictError(
            f"{group.name} ya tiene la llave armada. Para armarla de nuevo, regenerala"
        )
    if not discard_assignments and has_assignments(session, group):
        raise ConflictError(
            f"Algunos partidos de {group.name} ya tienen fecha, sede, árbitros o "
            "planillero. Si regenerás la llave, se pierden esas asignaciones: "
            "confirmalo para seguir"
        )


def generate(
    session: Session,
    organization: Organization,
    group: Group,
    *,
    regenerate: bool = False,
    discard_assignments: bool = False,
    draw: bool = False,
) -> None:
    """Arma (o vuelve a armar) la llave del cuadro con sus cupos en orden de siembra; con
    `draw`, después de sortear ese orden."""
    slots = _slots(session, group)
    _check_can_build(session, group, len(slots), regenerate, discard_assignments)
    fixtures.ensure_no_played_games(session, group, "regenerar la llave")
    if draw:
        if any(slot.registration_id is None for slot in slots):
            raise ConflictError(
                f"Los cupos de {group.name} salen de las posiciones de otro cuadro: "
                "los cruces los define la tabla, no se sortean"
            )
        slots = fixtures.draw_slots(session, slots)

    # Lo anterior se borra en la misma transacción: las rondas se llevan en cascada (en
    # la base) sus cruces, partidos y árbitros.
    for old in session.exec(select(Round).where(Round.group_id == group.id)).all():
        session.delete(old)
    session.flush()

    bracket = build_knockout(
        len(slots), group.reseeding, group.third_place, group.best_of
    )
    matchups: dict[int, Matchup] = {}

    def side(
        spec: Side | None,
    ) -> tuple[uuid.UUID | None, uuid.UUID | None, MatchupResult | None]:
        """(cupo, cruce de origen, ganador o perdedor) de un lado del cruce."""
        if isinstance(spec, SeedSide):
            return slots[spec.seed - 1].id, None, None
        if isinstance(spec, FromMatchup):
            return None, matchups[spec.matchup].id, spec.result
        return None, None, None

    for spec_round in bracket.rounds:
        round_ = Round(
            group_id=group.id, number=spec_round.number, name=spec_round.name
        )
        session.add(round_)
        session.flush()
        for spec in spec_round.matchups:
            home_slot, home_from, home_result = side(spec.home)
            away_slot, away_from, away_result = side(spec.away)
            matchup = Matchup(
                group_id=group.id,
                round_id=round_.id,
                number=spec.number,
                best_of=spec.best_of,
                home_slot_id=home_slot,
                home_from_matchup_id=home_from,
                home_from_result=home_result,
                away_slot_id=away_slot,
                away_from_matchup_id=away_from,
                away_from_result=away_result,
            )
            matchups[spec.number] = matchup
            session.add(matchup)
            session.flush()
            for game_number in range(1, spec.max_games + 1):
                session.add(
                    Game(
                        organization_id=organization.id,
                        group_id=group.id,
                        round_id=round_.id,
                        matchup_id=matchup.id,
                        game_number=game_number,
                    )
                )
        session.flush()
    fixtures.refresh_projections(session, group)
    session.commit()


def fixture_public(
    session: Session,
    group: Group,
    slot_labels: Mapping[uuid.UUID, str],
    slot_registrations: Mapping[uuid.UUID, uuid.UUID | None] | None = None,
    *,
    seeds: Mapping[uuid.UUID, int] | None = None,
    team_names: Mapping[uuid.UUID, str] | None = None,
) -> FixturePublic:
    """El fixture de un cuadro de eliminación: el de `fixtures.fixture_public` con la
    localía de cada partido de la serie, los partidos que se juegan solo si hacen falta y
    los cupos que pasan directo la primera ronda."""
    registrations = slot_registrations or {}
    fixture = fixtures.fixture_public(session, group, slot_labels, registrations)
    if not fixture.rounds:
        return fixture

    matchups = {
        matchup.id: matchup for round_ in fixture.rounds for matchup in round_.matchups
    }

    def series_order(game: GamePublic) -> tuple[int, int]:
        """Cruce por cruce y, dentro de cada uno, en el orden de la serie."""
        matchup = matchups.get(game.matchup_id) if game.matchup_id else None
        return (matchup.number if matchup else 0, game.game_number)

    for round_ in fixture.rounds:
        for game in round_.games:
            matchup = matchups.get(game.matchup_id) if game.matchup_id else None
            if matchup is None:
                continue
            game.if_needed = if_needed(game.game_number, matchup.best_of)
            if not top_side_hosts(game.game_number, matchup.best_of):
                game.home, game.away = game.away, game.home
        round_.games.sort(key=series_order)

    first = fixture.rounds[0]
    playing = {
        side.slot_id
        for matchup in first.matchups
        for side in (matchup.home, matchup.away)
        if side.slot_id is not None
    }
    first.byes = [
        MatchupSidePublic(
            slot_id=slot.id,
            from_matchup_id=None,
            from_result=None,
            label=slot_labels.get(slot.id, fixtures.TO_BE_DEFINED),
            registration_id=registrations.get(slot.id),
        )
        for slot in _slots(session, group)
        if slot.id not in playing
    ]
    _advance(fixture, group, seeds or {}, team_names or {})
    return fixture


def _winner_side(game: GamePublic) -> MatchupSidePublic | None:
    """El lado (como se muestra) que ganó un partido terminado, o None."""
    if (
        game.status not in (GameStatus.FINAL, GameStatus.CLOSED)
        or game.outcome is None
        or game.home_score is None
        or game.away_score is None
    ):
        return None
    result = stored_result(
        game.home_score, game.away_score, game.outcome, game.loser_side
    )
    return game.home if result.winner == ResultSide.HOME else game.away


def _advance(
    fixture: FixturePublic,
    group: Group,
    seeds: Mapping[uuid.UUID, int],
    team_names: Mapping[uuid.UUID, str],
) -> None:
    """E4.5: completa los lados de la llave con los resultados. Un cruce se define cuando
    un lado llega a las victorias necesarias de la serie; su ganador y su perdedor pasan a
    los cruces que los esperan. Con reacomodo mejor contra peor, los cruces de una ronda
    intermedia se arman cuando se definió toda la ronda anterior. Los lados son los mismos
    objetos en el cruce y en sus partidos, así que completarlos completa los dos."""
    wins_needed = group.best_of // 2 + 1
    decided: dict[uuid.UUID, tuple[MatchupSidePublic, MatchupSidePublic]] = {}

    def fill(side: MatchupSidePublic, source: MatchupSidePublic) -> None:
        side.registration_id = source.registration_id
        side.slot_id = side.slot_id or source.slot_id
        if source.registration_id is not None:
            side.label = team_names.get(source.registration_id, source.label)

    standing = [*fixture.rounds[0].byes]  # Los que pasan directo la primera ronda.
    for round_ in fixture.rounds:
        empty = [
            m
            for m in round_.matchups
            if m.home.slot_id is None
            and m.home.from_matchup_id is None
            and m.away.slot_id is None
            and m.away.from_matchup_id is None
        ]
        if empty and len(standing) == 2 * len(empty):
            by_seed = {
                seeds[s.slot_id]: s
                for s in standing
                if s.slot_id is not None and s.slot_id in seeds
            }
            if len(by_seed) == len(standing):
                pairs = reseed_next_round(list(by_seed))
                for matchup, (top, bottom) in zip(empty, pairs, strict=True):
                    fill(matchup.home, by_seed[top])
                    fill(matchup.away, by_seed[bottom])
        next_standing: list[MatchupSidePublic] = []
        for matchup in round_.matchups:
            for side in (matchup.home, matchup.away):
                source = side.from_matchup_id
                if (
                    source is not None
                    and source in decided
                    and side.registration_id is None
                ):
                    winner, loser = decided[source]
                    fill(
                        side,
                        winner if side.from_result == MatchupResult.WINNER else loser,
                    )
            if (
                matchup.home.registration_id is None
                or matchup.away.registration_id is None
            ):
                continue
            wins = {id(matchup.home): 0, id(matchup.away): 0}
            for game in round_.games:
                if game.matchup_id != matchup.id:
                    continue
                winner_side = _winner_side(game)
                if winner_side is not None and id(winner_side) in wins:
                    wins[id(winner_side)] += 1
            if wins[id(matchup.home)] >= wins_needed:
                decided[matchup.id] = (matchup.home, matchup.away)
            elif wins[id(matchup.away)] >= wins_needed:
                decided[matchup.id] = (matchup.away, matchup.home)
            if matchup.id in decided:
                next_standing.append(decided[matchup.id][0])
        if round_.name != THIRD_PLACE_NAME:
            standing = (
                next_standing
                if round_ is not fixture.rounds[0]
                else [
                    *standing,
                    *next_standing,
                ]
            )
