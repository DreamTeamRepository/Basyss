"""Jugadas del partido (E7.1): cargarlas una sola vez, validar sus vínculos y leerlas en
el orden en que las aceptó el servidor."""

import uuid
from typing import Any

from sqlmodel import Session, col, func, select

from app.domain.game_status import Actor, GameStatus
from app.domain.plays import (
    PlayError,
    PlayFacts,
    Side,
    check_link,
    check_play,
    points,
)
from app.errors import ConflictError, ForbiddenError, NotFoundError, UnprocessableError
from app.models import (
    BoxScoreLine,
    DetailLevel,
    Game,
    Organization,
    Play,
    PlayCreate,
    PlayPublic,
    PlaysPublic,
    RosterEntry,
    Tournament,
    User,
)
from app.services import lineups

# Lo propio de cada tipo, guardado en `details`.
_DETAILS = (
    "points",
    "made",
    "free_throw_number",
    "free_throw_of",
    "rebound",
    "foul",
    "foul_on",
    "player_in_id",
    "starters",
)


def _details(data: PlayCreate) -> dict[str, Any]:
    dumped = data.model_dump(mode="json", include=set(_DETAILS))
    return {k: v for k, v in dumped.items() if v not in (None, [])}


def _facts_from_create(data: PlayCreate) -> PlayFacts:
    return PlayFacts(
        id=data.id,
        kind=data.kind,
        side=data.side,
        player=data.roster_entry_id,
        points=data.points,
        made=data.made,
        rebound=data.rebound,
        foul=data.foul,
        foul_on=data.foul_on,
        player_in=data.player_in_id,
        starters=tuple(data.starters),
        free_throw=(
            (data.free_throw_number, data.free_throw_of)
            if data.free_throw_number is not None and data.free_throw_of is not None
            else None
        ),
    )


def to_public(play: Play) -> PlayPublic:
    return PlayPublic.model_validate(
        {
            **play.details,
            "id": play.id,
            "kind": play.kind,
            "side": play.side,
            "roster_entry_id": play.roster_entry_id,
            "period": play.period,
            "clock_ms": play.clock_ms,
            "linked_play_id": play.linked_play_id,
            "tags": play.tags,
            "x": play.x,
            "y": play.y,
            "seq": play.seq,
            "created_at": play.created_at,
        }
    )


def _facts(play: Play) -> PlayFacts:
    return _facts_from_create(to_public(play))


def _same(play: Play, data: PlayCreate) -> bool:
    return (
        to_public(play).model_dump(exclude={"seq", "created_at"}) == data.model_dump()
    )


def _check_people(
    session: Session,
    data: PlayCreate,
    sides: dict[Side, uuid.UUID | None],
) -> None:
    """Que los jugadores sean del plantel del equipo de la jugada."""
    people = [data.roster_entry_id, data.player_in_id, *data.starters]
    ids = {p for p in people if p is not None}
    if not ids:
        return
    registration = sides.get(data.side) if data.side else None
    entries = session.exec(
        select(RosterEntry).where(col(RosterEntry.id).in_(ids))
    ).all()
    if len(entries) != len(ids) or any(
        e.registration_id != registration for e in entries
    ):
        raise UnprocessableError(
            "Los jugadores tienen que ser del plantel de ese equipo"
        )


def create_play(
    session: Session,
    organization: Organization,
    tournament: Tournament,
    game: Game,
    user: User,
    actor: Actor,
    data: PlayCreate,
) -> tuple[Play, bool]:
    """Carga una jugada. Devuelve la jugada y si es nueva: mandar la misma de nuevo (mismo
    id y mismos datos) devuelve la que ya estaba; con otros datos, 409."""
    existing = session.get(Play, data.id)
    if existing:
        if existing.game_id != game.id or not _same(existing, data):
            raise ConflictError("Ya hay una jugada con ese id y otros datos")
        return existing, False
    if actor not in (Actor.ADMIN, Actor.SCOREKEEPER):
        raise ForbiddenError("Las jugadas las carga el planillero del partido")
    if game.status == GameStatus.SCHEDULED:
        raise ConflictError("Poné el partido en juego antes de cargar jugadas")
    if game.status == GameStatus.CLOSED and actor != Actor.ADMIN:
        raise ForbiddenError("El partido está cerrado: lo corrige el administrador")
    if (
        game.detail_level == DetailLevel.BOX_SCORE
        and session.exec(
            select(BoxScoreLine.id).where(BoxScoreLine.game_id == game.id).limit(1)
        ).first()
    ):
        raise ConflictError(
            "Este partido ya tiene planilla posterior: no lleva jugadas"
        )

    facts = _facts_from_create(data)
    linked = None
    if data.linked_play_id is not None:
        linked_play = session.get(Play, data.linked_play_id)
        if not linked_play or linked_play.game_id != game.id:
            raise UnprocessableError("La jugada vinculada no es de este partido")
        linked = _facts(linked_play)
    try:
        check_play(facts)
        check_link(facts, linked)
    except PlayError as e:
        raise UnprocessableError(str(e)) from e
    home, away = lineups.sides(session, organization, tournament, game)
    _check_people(session, data, {Side.HOME: home, Side.AWAY: away})

    # Un número de secuencia por partido, sin huecos: se bloquea el partido.
    session.exec(select(Game).where(Game.id == game.id).with_for_update()).one()
    seq = session.exec(
        select(func.coalesce(func.max(Play.seq), 0)).where(Play.game_id == game.id)
    ).one()
    play = Play(
        id=data.id,
        game_id=game.id,
        seq=seq + 1,
        kind=data.kind,
        side=data.side,
        roster_entry_id=data.roster_entry_id,
        period=data.period,
        clock_ms=data.clock_ms,
        linked_play_id=data.linked_play_id,
        details=_details(data),
        tags=[t.value for t in data.tags],
        x=data.x,
        y=data.y,
        created_by_id=user.id,
    )
    game.detail_level = DetailLevel.PLAY_BY_PLAY
    session.add_all([play, game])
    session.commit()
    session.refresh(play)
    return play, True


def list_plays(session: Session, game: Game) -> PlaysPublic:
    plays = session.exec(
        select(Play).where(Play.game_id == game.id).order_by(col(Play.seq))
    ).all()
    public = [to_public(p) for p in plays]
    score = {Side.HOME: 0, Side.AWAY: 0}
    for p in plays:
        if p.side:
            score[Side(p.side)] += points(_facts(p))
    return PlaysPublic(
        data=public,
        count=len(public),
        home_score=score[Side.HOME],
        away_score=score[Side.AWAY],
    )


def get_play(session: Session, game: Game, play_id: uuid.UUID) -> Play:
    play = session.get(Play, play_id)
    if not play or play.game_id != game.id:
        raise NotFoundError("Jugada no encontrada")
    return play
