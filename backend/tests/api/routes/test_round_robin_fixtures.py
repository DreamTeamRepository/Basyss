"""Armado del fixture de un cuadro todos contra todos, por la API."""

import random
import uuid
from collections import Counter
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.domain import draw
from app.models import (
    DocumentType,
    Game,
    GameReferee,
    GameStatus,
    OrgPerson,
    OrgRole,
    Person,
    Round,
)
from tests.utils.liga import (
    LIGA_EMPRESARIAL,
    Liga,
    positions,
    regular_season,
)
from tests.utils.organization import create_member


@pytest.fixture
def liga(client: TestClient, db: Session) -> Liga:
    return Liga(client, db)


def generate(liga: Liga, group: dict[str, Any], query: str = "") -> Any:
    return liga.call("post", liga.t(f"groups/{group['id']}/fixture/round-robin{query}"))


def pairs(round_: dict[str, Any]) -> list[tuple[str, str]]:
    return [(g["home"]["label"], g["away"]["label"]) for g in round_["games"]]


def byes(round_: dict[str, Any]) -> list[str]:
    return [side["label"] for side in round_["byes"]]


def first_game(db: Session, group: dict[str, Any]) -> Game:
    game = db.exec(select(Game).where(Game.group_id == uuid.UUID(group["id"]))).first()
    assert game
    return game


# --- Lo que se genera ----------------------------------------------------------------


def test_seven_teams_one_leg(db: Session, liga: Liga) -> None:
    _, group = regular_season(liga)
    r = generate(liga, group)
    assert r.status_code == 200, r.text
    fixture = r.json()
    rounds = fixture["rounds"]
    assert [x["name"] for x in rounds] == [f"Fecha {n}" for n in range(1, 8)]
    assert [x["number"] for x in rounds] == list(range(1, 8))
    assert all(len(x["games"]) == 3 and len(x["byes"]) == 1 for x in rounds)

    games = [game for x in rounds for game in x["games"]]
    assert len(games) == 21
    teams = [name for name, _ in LIGA_EMPRESARIAL]
    # Cada equipo juega una vez contra cada otro...
    met = Counter(frozenset(p) for x in rounds for p in pairs(x))
    assert set(met.values()) == {1}
    assert len(met) == 21
    # ...y tiene una sola fecha libre.
    assert sorted(b for x in rounds for b in byes(x)) == sorted(teams)
    # Fecha 1, como la arma el dominio: libre el cupo 1 (Maxikiosco Tato).
    assert byes(rounds[0]) == ["Maxikiosco Tato"]
    assert rounds[0]["byes"][0]["slot_id"] == group["slots"][0]["id"]

    # Programados, sin fecha, sede, árbitros ni planillero; con sus cupos.
    for game in games:
        assert game["status"] == GameStatus.SCHEDULED
        assert game["matchup_id"] is None
        assert game["scheduled_at"] is None
        assert game["venue_id"] is None
        assert game["scorekeeper_user_id"] is None
        assert game["referee_ids"] == []
        assert game["home"]["slot_id"] and game["away"]["slot_id"]

    # El GET devuelve lo mismo, y el cuadro queda con fixture.
    assert liga.ok("get", liga.t(f"groups/{group['id']}/fixture")) == fixture
    assert liga.ok("get", liga.t(f"groups/{group['id']}"))["has_fixture"] is True
    assert all(
        g.organization_id == liga.organization.id
        for g in db.exec(
            select(Game).where(Game.group_id == uuid.UUID(group["id"]))
        ).all()
    )


def test_eight_teams_two_legs(client: TestClient, db: Session) -> None:
    liga = Liga(client, db, [*LIGA_EMPRESARIAL, ("Club Octavo", "OCT")])
    stage = liga.stage("Fase regular")
    group = liga.group(
        stage,
        name="Fase regular",
        format="round_robin",
        legs=2,
        slots=liga.all_registrations(),
    )
    rounds = generate(liga, group).json()["rounds"]
    assert len(rounds) == 14
    assert rounds[-1]["name"] == "Fecha 14"
    assert all(len(x["games"]) == 4 and x["byes"] == [] for x in rounds)
    assert sum(len(x["games"]) for x in rounds) == 56

    # La segunda rueda repite las fechas con la localía invertida.
    for first, second in zip(rounds[:7], rounds[7:], strict=True):
        assert pairs(second) == [(away, home) for home, away in pairs(first)]
    # Cada cruce, una vez de local y una de visitante.
    assert set(Counter(p for x in rounds for p in pairs(x)).values()) == {1}
    assert set(Counter(frozenset(p) for x in rounds for p in pairs(x)).values()) == {2}


def test_two_slots(liga: Liga) -> None:
    stage = liga.stage("Final")
    group = liga.group(
        stage,
        name="Final",
        format="round_robin",
        legs=2,
        slots={"registration_ids": [r["id"] for r in liga.registrations[:2]]},
    )
    rounds = generate(liga, group).json()["rounds"]
    assert [pairs(x) for x in rounds] == [
        [("Maxikiosco Tato", "Tiro y Gimnasia")],
        [("Tiro y Gimnasia", "Maxikiosco Tato")],
    ]
    assert all(x["byes"] == [] for x in rounds)


def test_position_slots_without_teams(liga: Liga) -> None:
    _, fase_regular = regular_season(liga)
    final = liga.stage("Fase final")
    plata = liga.group(
        final,
        name="Copa de Plata",
        format="round_robin",
        slots=positions(fase_regular, 5, 7),
    )
    rounds = generate(liga, plata).json()["rounds"]
    assert [x["name"] for x in rounds] == ["Fecha 1", "Fecha 2", "Fecha 3"]
    assert [byes(x) for x in rounds] == [
        ["5° de Fase regular"],
        ["6° de Fase regular"],
        ["7° de Fase regular"],
    ]
    assert all(len(x["games"]) == 1 for x in rounds)
    met = {frozenset(p) for x in rounds for p in pairs(x)}
    assert met == {
        frozenset({"5° de Fase regular", "6° de Fase regular"}),
        frozenset({"5° de Fase regular", "7° de Fase regular"}),
        frozenset({"6° de Fase regular", "7° de Fase regular"}),
    }
    # El cuadro de origen no se toca.
    assert (
        liga.ok("get", liga.t(f"groups/{fase_regular['id']}/fixture"))["rounds"] == []
    )


# --- Lo que no se puede --------------------------------------------------------------


def test_conflicts(liga: Liga) -> None:
    stage, group = regular_season(liga)
    final = liga.stage("Fase final")
    oro = liga.group(
        final, name="Copa de Oro", format="knockout", slots=positions(group, 1, 4)
    )
    r = generate(liga, oro)
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Copa de Oro no es todos contra todos: su fixture se arma como llave"
    )

    other_stage = liga.stage("Repechaje")
    lonely = liga.group(
        other_stage,
        name="Repechaje",
        format="round_robin",
        slots={"registration_ids": [liga.registrations[0]["id"]]},
    )
    empty = liga.group(other_stage, name="Vacío", format="round_robin")
    for target in (lonely, empty):
        r = generate(liga, target)
        assert r.status_code == 409
        assert r.json()["detail"] == (
            f"{target['name']} necesita al menos 2 cupos para armar el fixture"
        )

    liga.ok("post", liga.t(f"groups/{group['id']}/fixture/round-robin"))
    r = generate(liga, group)
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Fase regular ya tiene el fixture generado. Para armarlo de nuevo, "
        "regeneralo o borralo primero"
    )
    # Un cuadro con fixture no cambia sus cupos ni sus ruedas.
    r = liga.call("patch", liga.t(f"groups/{group['id']}"), {"legs": 2})
    assert r.status_code == 409


def test_regenerate_and_delete(db: Session, liga: Liga) -> None:
    _, group = regular_season(liga)
    first = generate(liga, group).json()
    first_ids = {g["id"] for x in first["rounds"] for g in x["games"]}

    second = generate(liga, group, "?regenerate=true").json()
    # Lo mismo (el armado es determinístico), pero todo nuevo.
    assert [pairs(x) for x in second["rounds"]] == [pairs(x) for x in first["rounds"]]
    second_ids = {g["id"] for x in second["rounds"] for g in x["games"]}
    assert len(second_ids) == 21
    assert not first_ids & second_ids
    group_id = uuid.UUID(group["id"])
    assert len(db.exec(select(Round).where(Round.group_id == group_id)).all()) == 7
    assert len(db.exec(select(Game).where(Game.group_id == group_id)).all()) == 21

    # Con el DELETE existente se borra, y se vuelve a generar sin regenerate.
    liga.ok("delete", liga.t(f"groups/{group['id']}/fixture"))
    assert liga.ok("get", liga.t(f"groups/{group['id']}"))["has_fixture"] is False
    assert generate(liga, group).status_code == 200


def test_regenerate_asks_before_losing_assignments(db: Session, liga: Liga) -> None:
    _, group = regular_season(liga)
    generate(liga, group)
    game = first_game(db, group)
    game.scheduled_at = datetime(2026, 12, 5, 21, tzinfo=UTC)
    db.add(game)
    db.commit()

    r = generate(liga, group, "?regenerate=true")
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Al regenerar el fixture de Fase regular se pierden la fecha, la sede, los "
        "árbitros y el planillero asignados a 1 partido. Confirmá que querés "
        "perderlos para seguir"
    )

    # Un árbitro en otro partido también cuenta.
    person = Person(
        first_name="Árbitro",
        last_name="De prueba",
        birth_date=date(1990, 1, 1),
        document_type=DocumentType.OTHER,
        document_number=uuid.uuid4().hex[:12],
    )
    db.add(person)
    db.flush()
    referee = OrgPerson(organization_id=liga.organization.id, person_id=person.id)
    db.add(referee)
    db.flush()
    other = db.exec(
        select(Game).where(Game.group_id == uuid.UUID(group["id"]), Game.id != game.id)
    ).first()
    assert other
    db.add(GameReferee(game_id=other.id, org_person_id=referee.id))
    db.commit()
    game_ids = (game.id, other.id)
    r = generate(liga, group, "?regenerate=true")
    assert r.status_code == 409
    assert "asignados a 2 partidos" in r.json()["detail"]
    # Sin regenerate, la confirmación sola no alcanza.
    r = generate(liga, group, "?discard_assignments=true")
    assert r.status_code == 409

    r = generate(liga, group, "?regenerate=true&discard_assignments=true")
    assert r.status_code == 200
    games = [g for x in r.json()["rounds"] for g in x["games"]]
    assert all(g["scheduled_at"] is None and g["referee_ids"] == [] for g in games)
    db.expunge_all()
    assert all(db.get(Game, game_id) is None for game_id in game_ids)
    assert (
        db.exec(select(GameReferee).where(GameReferee.game_id == game_ids[1])).all()
        == []
    )


def test_no_regenerate_once_a_game_left_scheduled(db: Session, liga: Liga) -> None:
    _, group = regular_season(liga)
    generate(liga, group)
    game = first_game(db, group)
    game.status = GameStatus.FINAL
    db.add(game)
    db.commit()
    for query in ("?regenerate=true", "?regenerate=true&discard_assignments=true"):
        r = generate(liga, group, query)
        assert r.status_code == 409
        assert r.json()["detail"] == (
            "No se puede regenerar el fixture de Fase regular: ya tiene partidos que "
            "no están programados"
        )


# --- Permisos y acceso cruzado -------------------------------------------------------


def test_only_the_admin_generates(client: TestClient, db: Session, liga: Liga) -> None:
    _, group = regular_season(liga)
    for role in (OrgRole.SCOREKEEPER, OrgRole.DELEGATE):
        member = create_member(db, client, liga.organization, role)
        for query in ("", "?regenerate=true"):
            r = liga.call(
                "post",
                liga.t(f"groups/{group['id']}/fixture/round-robin{query}"),
                member=member,
            )
            assert r.status_code == 403
    assert liga.ok("get", liga.t(f"groups/{group['id']}/fixture"))["rounds"] == []


def test_platform_admin_generates_in_any_organization(
    client: TestClient, liga: Liga, superuser_token_headers: dict[str, str]
) -> None:
    _, group = regular_season(liga)
    r = client.post(
        liga.url(liga.t(f"groups/{group['id']}/fixture/round-robin")),
        headers=superuser_token_headers,
    )
    assert r.status_code == 200
    assert len(r.json()["rounds"]) == 7


def test_cross_organization(client: TestClient, db: Session) -> None:
    a = Liga(client, db, LIGA_EMPRESARIAL[:3])
    b = Liga(client, db, LIGA_EMPRESARIAL[:3])
    _, group_b = regular_season(b)
    _, group_a = regular_season(a)

    # El cuadro de B por el torneo de A, el torneo de B por la organización de A y la
    # ruta de B sin ser miembro: no existen.
    for path in (
        a.t(f"groups/{group_b['id']}/fixture/round-robin"),
        f"tournaments/{b.tournament}/groups/{group_b['id']}/fixture/round-robin",
        f"tournaments/{a.tournament}/groups/{group_b['id']}/fixture/round-robin",
    ):
        r = a.call("post", path)
        assert r.status_code == 404, path
    r = a.client.post(
        b.url(b.t(f"groups/{group_b['id']}/fixture/round-robin")),
        headers=a.admin.headers,
    )
    assert r.status_code == 404
    # Ni con el cuadro de A por el torneo de B.
    r = b.call("post", b.t(f"groups/{group_a['id']}/fixture/round-robin"))
    assert r.status_code == 404
    assert b.ok("get", b.t(f"groups/{group_b['id']}/fixture"))["rounds"] == []
    assert a.ok("get", a.t(f"groups/{group_a['id']}/fixture"))["rounds"] == []


# --- Sorteo ---------------------------------------------------------------------------


def test_draw_the_order(monkeypatch: pytest.MonkeyPatch, liga: Liga) -> None:
    _, group = regular_season(liga)
    before = [s["id"] for s in group["slots"]]
    monkeypatch.setattr(draw, "_system_random", random.Random(2))
    order = draw.draw_order(list(range(7)), random.Random(2))
    assert order != list(range(7))

    r = generate(liga, group, "?draw=true")
    assert r.status_code == 200, r.text
    rounds = r.json()["rounds"]
    after = liga.ok("get", liga.t(f"groups/{group['id']}"))["slots"]
    # Guarda el orden sorteado, numerado desde 1...
    assert [s["id"] for s in after] == [before[i] for i in order]
    assert [s["seed"] for s in after] == list(range(1, 8))
    # ...y el fixture es válido y sale de ese orden: la Fecha 1 libra el nuevo cupo 1.
    met = Counter(frozenset(p) for x in rounds for p in pairs(x))
    assert len(met) == 21 and set(met.values()) == {1}
    assert byes(rounds[0]) == [after[0]["label"]]
    assert sorted(b for x in rounds for b in byes(x)) == sorted(
        s["label"] for s in after
    )

    # Con fixture, hace falta regenerar; el sorteo nuevo no depende del anterior.
    assert generate(liga, group, "?draw=true").status_code == 409
    monkeypatch.setattr(draw, "_system_random", random.Random(9))
    order = draw.draw_order(list(range(7)), random.Random(9))
    r = generate(liga, group, "?draw=true&regenerate=true")
    assert r.status_code == 200, r.text
    again = liga.ok("get", liga.t(f"groups/{group['id']}"))["slots"]
    assert [s["id"] for s in again] == [after[i]["id"] for i in order]


def test_draw_with_position_slots(liga: Liga) -> None:
    """Todos contra todos, con cupos de posiciones también se sortea: el orden solo
    define en qué fecha juega cada cruce."""
    _, fase_regular = regular_season(liga)
    second = liga.stage("Segunda fase")
    group = liga.group(
        second, name="Zona", format="round_robin", slots=positions(fase_regular, 1, 4)
    )
    r = generate(liga, group, "?draw=true")
    assert r.status_code == 200, r.text
    after = liga.ok("get", liga.t(f"groups/{group['id']}"))["slots"]
    assert sorted(s["source_position"] for s in after) == [1, 2, 3, 4]
    assert [s["seed"] for s in after] == [1, 2, 3, 4]
