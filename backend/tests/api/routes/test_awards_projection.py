"""Premios guardados (#262, ADR 0013): después de cualquier cambio de los partidos de un
torneo, lo guardado es lo mismo que calcularlo desde cero; también en eliminación, al
sumar o sacar fases, sin premios guardados (los logros salen sin premios) y al fusionar
dos personas de la misma organización."""

import random
import uuid
from typing import Any

from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from sqlmodel import Session, col, delete

from app.core.config import settings as app_settings
from app.core.db import engine
from app.models import (
    AwardGame,
    AwardRound,
    AwardRoundPlayer,
    AwardTournament,
    Tournament,
)
from app.services import round_awards
from tests.api.routes.test_knockout_fixtures import build, knockout
from tests.api.routes.test_round_awards import Torneo, kinds, person_achievements
from tests.utils.utils import unique_document

API = app_settings.API_V1_STR
AWARD_KINDS = ("game_mvp", "round_mvp", "round_ideal_team")


def check(t: Torneo) -> round_awards.TournamentAwards:
    """Lo guardado es lo calculado desde cero; devuelve lo guardado."""
    with Session(engine) as session:
        tournament = session.get(Tournament, uuid.UUID(t.liga.tournament))
        assert tournament
        stored = round_awards.stored_awards(session, tournament.id)
        assert stored == round_awards.tournament_awards(session, tournament)
        return stored


def lines(t: Torneo, game: dict[str, Any], seed: int) -> dict[str, dict[str, int]]:
    """Puntos y rebotes al azar para los diez jugadores del partido (con empates)."""
    rng = random.Random(seed)
    return {
        entry["id"]: {
            "points": rng.choice((0, 4, 10, 10, 18, 25)),
            "defensive_rebounds": rng.choice((0, 3, 5)),
        }
        for side in ("home", "away")
        for entry in t.roster[game[side]["registration_id"]]
    }


def status(t: Torneo, game: dict[str, Any], target: str) -> None:
    t.liga.ok("post", t.liga.t(f"games/{game['id']}/status"), {"status": target})


OPERATIONS = ("play", "box", "close", "reopen", "forfeit", "result")


@settings(
    max_examples=6,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
@given(
    steps=st.lists(
        st.tuples(
            st.sampled_from(OPERATIONS), st.integers(0, 5), st.integers(0, 10_000)
        ),
        min_size=4,
        max_size=10,
    )
)
def test_stored_awards_match_from_scratch(
    client: TestClient, db: Session, steps: list[tuple[str, int, int]]
) -> None:
    """Cargar, corregir, cerrar, reabrir, W.O. y resultados en cualquier orden: después
    de cada paso, los premios guardados son los calculados desde cero."""
    # Hypothesis fija `random` en cada ejemplo: sin esto, cada liga tendría el mismo
    # identificador y los mismos documentos que la anterior.
    random.seed(uuid.uuid4().int)
    t = Torneo(client, db)
    games = [game for round_ in t.round_robin() for game in round_["games"]]
    state = {game["id"]: "scheduled" for game in games}
    # Los partidos con alineación (jugados con `play`): solo esos aceptan planilla.
    lined: set[str] = set()
    check(t)
    for operation, index, seed in steps:
        game = games[index]
        current = state[game["id"]]
        rng = random.Random(seed)
        home, away = rng.choice(((80, 70), (61, 64), (70, 69), (55, 90)))
        if operation == "play" and current == "scheduled":
            t.play(game, lines(t, game, seed), home, away)
            state[game["id"]] = "final"
            lined.add(game["id"])
        elif operation == "box" and game["id"] in lined:
            t.box(game, lines(t, game, seed))
        elif operation == "close" and current == "final":
            status(t, game, "closed")
            state[game["id"]] = "closed"
        elif operation == "reopen" and current == "closed":
            status(t, game, "final")
            state[game["id"]] = "final"
        elif operation == "forfeit":
            t.forfeit(game)
            state[game["id"]] = "final" if current == "scheduled" else current
        elif operation == "result" and current != "live":
            t.result_only(game, home, away)
            state[game["id"]] = "final" if current == "scheduled" else current
        else:
            continue
        check(t)


def test_knockout_and_stages(client: TestClient, db: Session) -> None:
    """En eliminación se guardan los lados ya resueltos de cada partido (el fixture no se
    vuelve a armar al leer), y sumar o sacar una fase cambia si terminó el torneo."""
    t = Torneo(client, db)
    group = knockout(t.liga, 4)
    semis, final = build(t.liga, group).json()["rounds"]
    for game in semis["games"]:
        t.play(game, lines(t, game, 1), 80, 70)
    stored = check(t)
    assert not stored.finished
    [final_game] = t.liga.ok("get", t.liga.t(f"groups/{group['id']}/fixture"))[
        "rounds"
    ][1]["games"]
    assert final_game["home"]["registration_id"]
    t.play(final_game, lines(t, final_game, 2), 66, 64)
    stored = check(t)
    assert stored.finished
    sides = stored.games[uuid.UUID(final_game["id"])]
    assert str(sides.home_registration_id) == final_game["home"]["registration_id"]
    assert sides.home_label == t.names[final_game["home"]["registration_id"]]
    # Los premios de la ronda final, con su partido más parejo.
    [*_, last] = t.awards()
    assert last["round_name"] == final["name"]
    assert last["closest_game"]["id"] == final_game["id"]
    assert last["closest_game"]["home"] == sides.home_label

    # Una fase nueva (vacía) deja el torneo sin terminar; sacarla lo vuelve a terminar.
    stage = t.liga.stage("Repechaje")
    assert not check(t).finished
    t.liga.ok("delete", t.liga.t(f"stages/{stage['id']}"))
    assert check(t).finished


def test_without_stored_awards(client: TestClient, db: Session) -> None:
    """Un torneo sin premios guardados (antes de reconstruir) muestra los logros sin
    premios y la fecha sin premios; reconstruir los devuelve."""
    t = Torneo(client, db)
    first, second = t.round_robin()[0]["games"]
    star = t.entry(first, "home", 0)
    t.play(first, {**lines(t, first, 0), star["id"]: {"points": 50}}, 80, 70)
    t.play(second, lines(t, second, 1), 80, 70)
    before = person_achievements(client, star["person_id"])
    assert {kind for kind, *_ in kinds(before, *AWARD_KINDS)} == set(AWARD_KINDS)
    assert t.awards()
    tournament_id = uuid.UUID(t.liga.tournament)
    with Session(engine) as session:
        for model in (AwardRoundPlayer, AwardRound, AwardGame, AwardTournament):
            session.exec(delete(model).where(col(model.tournament_id) == tournament_id))
        session.commit()
    assert t.awards() == []
    after = person_achievements(client, star["person_id"])
    assert kinds(after, *AWARD_KINDS) == []
    assert [a for a in after if a["kind"] not in AWARD_KINDS] == [
        a for a in before if a["kind"] not in AWARD_KINDS
    ]
    with Session(engine) as session:
        round_awards.refresh_tournament(session, tournament_id)
        session.commit()
    assert person_achievements(client, star["person_id"]) == before


def test_merge_keeps_the_awards(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    """Fusionar a dos personas de la misma organización (la misma persona cargada dos
    veces, en dos torneos) pasa sus premios a la que queda."""
    t = Torneo(client, db)
    game = t.round_robin()[0]["games"][0]
    home = game["home"]["registration_id"]
    # La persona de origen, MVP del partido.
    source = t.player(home, "Doble", "Carga", replace=0)
    t.play(game, {source["id"]: {"points": 40}}, 90, 60)
    # La de destino, la misma persona cargada otra vez en otro torneo de la organización.
    other = t.liga.new_tournament("Clausura 2026")
    registration = t.liga.ok(
        "post",
        f"tournaments/{other}/registrations",
        {"team_ids": [t.liga.registrations[0]["team"]["id"]]},
    )["data"][0]
    target = t.liga.ok(
        "post",
        f"tournaments/{other}/registrations/{registration['id']}/roster/new-player",
        {
            "first_name": "Doble",
            "last_name": "Carga",
            "birth_date": "1995-01-01",
            "document_type": "dni",
            "document_number": unique_document(),
            "jersey_number": 99,
        },
    )
    assert kinds(person_achievements(client, source["person_id"]), "game_mvp") == [
        ("game_mvp", 1, True)
    ]
    r = client.post(
        f"{API}/platform/people/merge",
        headers=superuser_token_headers,
        json={
            "source_person_id": source["person_id"],
            "target_person_id": target["person_id"],
        },
    )
    assert r.status_code == 200, r.text
    stored = check(t)
    assert stored.games[uuid.UUID(game["id"])].mvp is not None
    assert kinds(person_achievements(client, target["person_id"]), "game_mvp") == [
        ("game_mvp", 1, True)
    ]
