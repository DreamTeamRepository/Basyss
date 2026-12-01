"""Programación de partidos (E3.9): la ven todos los miembros y la gestiona el
administrador. Cada árbitro o planillero ve sus partidos en `/games/mine`."""

import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter

from app.api.deps import OrgAdminDep, OrgContextDep, SessionDep
from app.models import (
    FixturePublic,
    GamePublic,
    GameScheduleUpdate,
    RoundScheduleCreate,
    TournamentGamesPublic,
)
from app.services import schedule as service
from app.services import stages as stages_service
from app.services.tournaments import get_tournament

router = APIRouter(
    prefix="/orgs/{org_slug}/tournaments/{tournament_id}", tags=["games"]
)
mine_router = APIRouter(prefix="/orgs/{org_slug}/games", tags=["games"])


@router.get("/games", response_model=TournamentGamesPublic)
def read_tournament_games(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    date_from: date | None = None,
    date_to: date | None = None,
    group_id: uuid.UUID | None = None,
) -> Any:
    """Los partidos de todos los cuadros del torneo por día y hora (los que no tienen,
    al final). Los días van en la hora de Argentina; con un rango, solo los partidos con
    día dentro del rango (ambos incluidos)."""
    games = service.tournament_games(
        session,
        ctx.organization,
        tournament_id,
        date_from=date_from,
        date_to=date_to,
        group_id=group_id,
    )
    return TournamentGamesPublic(data=games, count=len(games))


@router.get("/games/{game_id}", response_model=GamePublic)
def read_game(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
) -> Any:
    tournament, game = service.get_game(
        session, ctx.organization, tournament_id, game_id
    )
    return service.game_public(session, ctx.organization, tournament, game)


@router.patch("/games/{game_id}", response_model=GamePublic)
def update_game_schedule(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
    data: GameScheduleUpdate,
) -> Any:
    """Programa el partido: día y hora (sin zona, hora de Argentina), sede, planillero y
    árbitros. Solo cambia lo que se manda; null lo borra. Devuelve el partido con los
    avisos de superposición, que no bloquean."""
    tournament, game = service.get_game(
        session, ctx.organization, tournament_id, game_id
    )
    service.update_schedule(session, ctx.organization, game, data)
    return service.game_public(session, ctx.organization, tournament, game)


@router.post(
    "/groups/{group_id}/rounds/{round_id}/schedule", response_model=FixturePublic
)
def schedule_round(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
    round_id: uuid.UUID,
    data: RoundScheduleCreate,
) -> Any:
    """Programa una fecha o ronda entera: sus partidos el mismo día, en el orden en que
    se muestran, cada uno `interval_minutes` después del anterior (y en la misma sede,
    si se elige). Devuelve el fixture del cuadro con los avisos."""
    group = stages_service.get_group(session, ctx.organization, tournament_id, group_id)
    tournament = get_tournament(session, ctx.organization, tournament_id)
    service.schedule_round(session, ctx.organization, tournament, group, round_id, data)
    return service.group_fixture(session, ctx.organization, tournament, group)


@mine_router.get("/mine", response_model=TournamentGamesPublic)
def read_my_games(session: SessionDep, ctx: OrgContextDep) -> Any:
    """Los partidos de la organización en los que el usuario actual es planillero o
    árbitro (por la persona que reclamó), por día y hora."""
    games = service.my_games(session, ctx.organization, ctx.user)
    return TournamentGamesPublic(data=games, count=len(games))
