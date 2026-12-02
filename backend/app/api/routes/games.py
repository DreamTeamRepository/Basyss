"""Programación de partidos (E3.9): la ven todos los miembros y la gestiona el
administrador. Cada árbitro o planillero ve sus partidos en `/games/mine`.

Estados del partido (E4.1): el planillero asignado lo pone en juego y lo finaliza; el
administrador además lo cierra y lo reabre, y ve las correcciones."""

import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, Response, status

from app.api.deps import OrgAdminDep, OrgContextDep, SessionDep
from app.models import (
    BoxScoreUpdate,
    FixturePublic,
    GameBoxScorePublic,
    GameClockPublic,
    GameClockUpdate,
    GameCorrectionsPublic,
    GameLeasePublic,
    GameLineupsPublic,
    GamePlayStatsPublic,
    GamePublic,
    GameResultUpdate,
    GameScheduleUpdate,
    GameStatus,
    GameStatusUpdate,
    LeaseRequest,
    LineupUpdate,
    OrgRole,
    PlayBatch,
    PlayBatchPublic,
    PlayCreate,
    PlayPublic,
    PlaysPublic,
    RoundScheduleCreate,
    TournamentGamesPublic,
)
from app.services import box_scores as box_score_service
from app.services import game_status as status_service
from app.services import lease as lease_service
from app.services import lineups as lineups_service
from app.services import plays as plays_service
from app.services import results as results_service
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


@router.post("/games/{game_id}/status", response_model=GamePublic)
def change_game_status(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
    data: GameStatusUpdate,
) -> Any:
    """Cambia el estado del partido: programado → en juego → finalizado → cerrado. El
    planillero asignado lo pone en juego y lo finaliza; el administrador también lo
    finaliza directo, lo cierra y lo reabre (queda registrado). 409 si ese paso no
    existe; 403 si no le toca a quien lo pide."""
    tournament, game = service.get_game(
        session, ctx.organization, tournament_id, game_id
    )
    actor = status_service.actor_for(
        game, ctx.user, ctx.roles, is_admin=ctx.has_role(OrgRole.ORG_ADMIN)
    )
    if data.status in (GameStatus.LIVE, GameStatus.FINAL) and game.status in (
        GameStatus.SCHEDULED,
        GameStatus.LIVE,
    ):
        service.ensure_teams_known(session, ctx.organization, tournament, game)
    status_service.change_status(session, game, ctx.user, actor, data.status)
    return service.game_public(session, ctx.organization, tournament, game)


@router.put("/games/{game_id}/result", response_model=GamePublic)
def save_game_result(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
    data: GameResultUpdate,
) -> Any:
    """Carga (o corrige) el resultado: jugado, con parciales opcionales; W.O. (20 a 0); o
    derrota por default. El planillero del partido, en juego o finalizado; el
    administrador también en un partido programado (pasa a finalizado) o cerrado (queda
    registrado)."""
    tournament, game = service.get_game(
        session, ctx.organization, tournament_id, game_id
    )
    actor = status_service.actor_for(
        game, ctx.user, ctx.roles, is_admin=ctx.has_role(OrgRole.ORG_ADMIN)
    )
    service.ensure_teams_known(session, ctx.organization, tournament, game)
    results_service.save_result(session, tournament, game, ctx.user, actor, data)
    return service.game_public(session, ctx.organization, tournament, game)


@router.get("/games/{game_id}/lineups", response_model=GameLineupsPublic)
def read_game_lineups(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
) -> Any:
    """Las alineaciones de los dos equipos (vacías si no se cargaron) y el máximo del
    reglamento."""
    tournament, game = service.get_game(
        session, ctx.organization, tournament_id, game_id
    )
    return lineups_service.read_lineups(session, ctx.organization, tournament, game)


@router.put(
    "/games/{game_id}/lineups/{registration_id}", response_model=GameLineupsPublic
)
def save_game_lineup(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
    registration_id: uuid.UUID,
    data: LineupUpdate,
) -> Any:
    """Guarda (reemplaza) la alineación de un equipo: jugadores de su plantel vigente el
    día del partido, cinco titulares, a lo sumo un capitán, el entrenador y el máximo del
    reglamento. La cargan el administrador, el planillero del partido y los delegados del
    equipo."""
    tournament, game = service.get_game(
        session, ctx.organization, tournament_id, game_id
    )
    actor = status_service.actor_for(
        game, ctx.user, ctx.roles, is_admin=ctx.has_role(OrgRole.ORG_ADMIN)
    )
    return lineups_service.save_lineup(
        session,
        ctx.organization,
        tournament,
        game,
        registration_id,
        ctx.user,
        actor,
        data,
    )


def _actor(ctx: OrgContextDep, game: Any) -> Any:
    return status_service.actor_for(
        game, ctx.user, ctx.roles, is_admin=ctx.has_role(OrgRole.ORG_ADMIN)
    )


@router.get("/games/{game_id}/lease", response_model=GameLeasePublic)
def read_game_lease(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
) -> Any:
    """Quién tiene la carga del partido (E7.3), si alguien la tiene."""
    _, game = service.get_game(session, ctx.organization, tournament_id, game_id)
    return lease_service.read_lease(session, game)


@router.post("/games/{game_id}/lease", response_model=GameLeasePublic)
def acquire_game_lease(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
    data: LeaseRequest,
) -> Any:
    """Toma o renueva la carga del partido para un dispositivo. Vence si no se renueva;
    el administrador la puede pasar a otro dispositivo (`take_over`)."""
    _, game = service.get_game(session, ctx.organization, tournament_id, game_id)
    return lease_service.acquire(session, game, ctx.user, _actor(ctx, game), data)


@router.delete("/games/{game_id}/lease", response_model=GameLeasePublic)
def release_game_lease(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
    device_id: str,
) -> Any:
    """Suelta la carga, para que la tome otro dispositivo."""
    _, game = service.get_game(session, ctx.organization, tournament_id, game_id)
    return lease_service.release(session, game, device_id)


@router.get("/games/{game_id}/clock", response_model=GameClockPublic | None)
def read_game_clock(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
) -> Any:
    """El reloj de juego: período, lo que falta y si corre."""
    _, game = service.get_game(session, ctx.organization, tournament_id, game_id)
    return lease_service.read_clock(session, game)


@router.put("/games/{game_id}/clock", response_model=GameClockPublic)
def set_game_clock(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
    data: GameClockUpdate,
) -> Any:
    """Arranca o frena el reloj de juego. Solo el dispositivo con la carga vigente."""
    _, game = service.get_game(session, ctx.organization, tournament_id, game_id)
    return lease_service.set_clock(session, game, _actor(ctx, game), data)


@router.get("/games/{game_id}/plays", response_model=PlaysPublic)
def read_game_plays(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
) -> Any:
    """Las jugadas del partido en el orden en que las aceptó el servidor, con el
    marcador que suman (E7.1)."""
    _, game = service.get_game(session, ctx.organization, tournament_id, game_id)
    return plays_service.list_plays(session, game)


@router.get("/games/{game_id}/play-stats", response_model=GamePlayStatsPublic)
def read_game_play_stats(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
) -> Any:
    """Lo que sale de las jugadas (E7.4): minutos y +/- de cada jugador, quintetos,
    posesiones y eficiencia de cada equipo, y lo que no cierra."""
    _, game = service.get_game(session, ctx.organization, tournament_id, game_id)
    return plays_service.play_stats_public(plays_service.projection(session, game))


@router.post("/games/{game_id}/play-stats/rebuild", response_model=GamePlayStatsPublic)
def rebuild_game_play_stats(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
) -> Any:
    """Rehace la planilla del partido desde sus jugadas (administrador)."""
    tournament, game = service.get_game(
        session, ctx.organization, tournament_id, game_id
    )
    result = plays_service.rebuild(session, ctx.organization, tournament, game)
    session.commit()
    return plays_service.play_stats_public(result)


@router.post("/games/{game_id}/plays/batch", response_model=PlayBatchPublic)
def create_game_plays_batch(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
    data: PlayBatch,
) -> Any:
    """Un lote de jugadas de la cola de salida de la mesa (E8.3), idempotente: cada una
    vuelve con su número de secuencia, si ya estaba o por qué no entró."""
    tournament, game = service.get_game(
        session, ctx.organization, tournament_id, game_id
    )
    return plays_service.create_batch(
        session, ctx.organization, tournament, game, ctx.user, _actor(ctx, game), data
    )


@router.post(
    "/games/{game_id}/plays",
    response_model=PlayPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_game_play(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
    data: PlayCreate,
    response: Response,
) -> Any:
    """Carga una jugada (append-only, ADR 0009). El id lo genera el dispositivo: si la
    misma jugada llega de nuevo, devuelve la que ya estaba (200) sin duplicarla. La
    cargan el planillero del partido y el administrador, con el partido en juego."""
    tournament, game = service.get_game(
        session, ctx.organization, tournament_id, game_id
    )
    actor = status_service.actor_for(
        game, ctx.user, ctx.roles, is_admin=ctx.has_role(OrgRole.ORG_ADMIN)
    )
    play, created = plays_service.create_play(
        session, ctx.organization, tournament, game, ctx.user, actor, data
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return plays_service.to_public(play)


@router.get("/games/{game_id}/box-score", response_model=GameBoxScorePublic)
def read_game_box_score(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
) -> Any:
    """La planilla de los dos equipos, con sus totales y el aviso si no suman el
    resultado."""
    tournament, game = service.get_game(
        session, ctx.organization, tournament_id, game_id
    )
    return box_score_service.read_box_score(session, ctx.organization, tournament, game)


@router.put(
    "/games/{game_id}/box-score/{registration_id}", response_model=GameBoxScorePublic
)
def save_game_box_score(
    session: SessionDep,
    ctx: OrgContextDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
    registration_id: uuid.UUID,
    data: BoxScoreUpdate,
) -> Any:
    """Guarda (reemplaza) la planilla de un equipo: los totales de cada jugador de su
    alineación. Sube el partido a "planilla posterior" sin tocar el resultado."""
    tournament, game = service.get_game(
        session, ctx.organization, tournament_id, game_id
    )
    actor = status_service.actor_for(
        game, ctx.user, ctx.roles, is_admin=ctx.has_role(OrgRole.ORG_ADMIN)
    )
    return box_score_service.save_box_score(
        session, ctx.organization, tournament, game, registration_id, actor, data
    )


@router.get("/games/{game_id}/corrections", response_model=GameCorrectionsPublic)
def read_game_corrections(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
) -> Any:
    """Las correcciones hechas al partido cerrado, de la más nueva a la más vieja."""
    _, game = service.get_game(session, ctx.organization, tournament_id, game_id)
    corrections = status_service.list_corrections(session, game)
    return GameCorrectionsPublic(data=corrections, count=len(corrections))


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
