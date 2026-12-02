"""Llave de un cuadro de eliminación (E3.8): armado, lectura, regeneración y permisos."""

import random
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.domain import draw
from app.models import Game, GameReferee, Group, Matchup, OrgRole, Round
from tests.api.routes.test_fixtures import referee
from tests.utils.liga import LIGA_EMPRESARIAL, Liga, positions, regular_season
from tests.utils.organization import create_member

OCHO = [*LIGA_EMPRESARIAL, ("Club Atlético Unión", "CAU")]


@pytest.fixture
def liga(client: TestClient, db: Session) -> Liga:
    return Liga(client, db, OCHO)


def knockout(liga: Liga, slots: int = 4, **options: Any) -> dict[str, Any]:
    """Un cuadro de eliminación con los primeros `slots` equipos inscriptos."""
    stage = liga.stage(f"Fase {uuid.uuid4().hex[:6]}")
    ids = [r["id"] for r in liga.registrations[:slots]]
    return liga.group(
        stage,
        name="Copa",
        format="knockout",
        slots={"registration_ids": ids} if ids else None,
        **options,
    )


def build(liga: Liga, group: dict[str, Any], query: str = "") -> Any:
    return liga.call("post", liga.t(f"groups/{group['id']}/fixture/knockout{query}"))


def fixture(liga: Liga, group: dict[str, Any]) -> Any:
    return liga.ok("get", liga.t(f"groups/{group['id']}/fixture"))


def bracket(rounds: list[dict[str, Any]]) -> list[tuple[str, list[tuple[str, str]]]]:
    """La llave resumida: nombre de cada ronda y las etiquetas de sus cruces."""
    return [
        (
            r["name"],
            [(m["home"]["label"], m["away"]["label"]) for m in r["matchups"]],
        )
        for r in rounds
    ]


def test_copa_de_oro_semis_final_and_third_place(liga: Liga) -> None:
    """Copa de Oro: 1° a 4° de Fase regular, semis 1-4 y 2-3, final y tercer puesto."""
    _, fase_regular = regular_season(liga)
    oro = liga.group(
        liga.stage("Fase final"),
        name="Copa de Oro",
        format="knockout",
        third_place=True,
        slots=positions(fase_regular, 1, 4),
    )
    r = build(liga, oro)
    assert r.status_code == 200, r.text
    built = r.json()
    assert built["group_id"] == oro["id"]
    rounds = built["rounds"]
    assert bracket(rounds) == [
        (
            "Semifinal",
            [
                ("1° de Fase regular", "4° de Fase regular"),
                ("2° de Fase regular", "3° de Fase regular"),
            ],
        ),
        ("Final", [("Ganador del cruce 1", "Ganador del cruce 2")]),
        ("Tercer puesto", [("Perdedor del cruce 1", "Perdedor del cruce 2")]),
    ]
    assert [r["number"] for r in rounds] == [1, 2, 3]
    semis = rounds[0]["matchups"]
    assert [m["number"] for m in semis] == [1, 2]
    assert semis[0]["home"]["slot_id"] == oro["slots"][0]["id"]
    assert semis[0]["away"]["slot_id"] == oro["slots"][3]["id"]
    [final] = rounds[1]["matchups"]
    assert final["home"]["from_matchup_id"] == semis[0]["id"]
    assert final["home"]["from_result"] == "winner"
    assert final["away"]["from_matchup_id"] == semis[1]["id"]
    [third] = rounds[2]["matchups"]
    assert (third["home"]["from_matchup_id"], third["home"]["from_result"]) == (
        semis[0]["id"],
        "loser",
    )
    assert (third["away"]["from_matchup_id"], third["away"]["from_result"]) == (
        semis[1]["id"],
        "loser",
    )
    # Un partido por cruce, programado y sin asignar.
    for round_ in rounds:
        assert round_["byes"] == []
        assert len(round_["games"]) == len(round_["matchups"])
        for game, matchup in zip(round_["games"], round_["matchups"], strict=True):
            assert game["matchup_id"] == matchup["id"]
            assert game["game_number"] == 1
            assert game["status"] == "scheduled"
            assert game["if_needed"] is False
            assert game["scheduled_at"] is None
            assert game["venue_id"] is None
            assert game["scorekeeper_user_id"] is None
            assert game["referee_ids"] == []
            assert game["home"] == matchup["home"]
    # La lectura devuelve lo mismo, y el cuadro queda con fixture.
    assert fixture(liga, oro) == built
    assert liga.ok("get", liga.t(f"groups/{oro['id']}"))["has_fixture"] is True


def test_eight_slots(liga: Liga) -> None:
    group = knockout(liga, 8, third_place=True)
    rounds = build(liga, group).json()["rounds"]
    t = [name for name, _ in OCHO]
    assert bracket(rounds) == [
        (
            "Cuartos de final",
            [(t[0], t[7]), (t[3], t[4]), (t[1], t[6]), (t[2], t[5])],
        ),
        (
            "Semifinal",
            [
                ("Ganador del cruce 1", "Ganador del cruce 2"),
                ("Ganador del cruce 3", "Ganador del cruce 4"),
            ],
        ),
        ("Final", [("Ganador del cruce 5", "Ganador del cruce 6")]),
        ("Tercer puesto", [("Perdedor del cruce 5", "Perdedor del cruce 6")]),
    ]
    assert sum(len(r["games"]) for r in rounds) == 8


def test_six_slots_two_go_straight_to_the_semis(liga: Liga) -> None:
    group = knockout(liga, 6)
    rounds = build(liga, group).json()["rounds"]
    t = [name for name, _ in OCHO]
    assert bracket(rounds) == [
        ("Cuartos de final", [(t[3], t[4]), (t[2], t[5])]),
        (
            "Semifinal",
            [(t[0], "Ganador del cruce 1"), (t[1], "Ganador del cruce 2")],
        ),
        ("Final", [("Ganador del cruce 3", "Ganador del cruce 4")]),
    ]
    # Los dos mejores sembrados pasan directo la primera ronda.
    byes = rounds[0]["byes"]
    assert [b["label"] for b in byes] == [t[0], t[1]]
    assert [b["slot_id"] for b in byes] == [s["id"] for s in group["slots"][:2]]
    assert all(r["byes"] == [] for r in rounds[1:])


def test_best_of_three_series(liga: Liga) -> None:
    group = knockout(liga, 4, third_place=True, best_of=3)
    rounds = build(liga, group).json()["rounds"]
    t = [name for name, _ in OCHO]
    semis = rounds[0]
    assert [m["best_of"] for r in rounds for m in r["matchups"]] == [3, 3, 3, 3]
    assert len(semis["games"]) == 6
    first_series = [
        g for g in semis["games"] if g["matchup_id"] == semis["matchups"][0]["id"]
    ]
    assert [g["game_number"] for g in first_series] == [1, 2, 3]
    # El 3 se juega solo si hace falta.
    assert [g["if_needed"] for g in first_series] == [False, False, True]
    # Al mejor de 3, 1-1-1: el mejor ubicado es local en el 1 y el 3.
    assert [(g["home"]["label"], g["away"]["label"]) for g in first_series] == [
        (t[0], t[3]),
        (t[3], t[0]),
        (t[0], t[3]),
    ]
    # Los partidos van cruce por cruce, en el orden de la serie.
    assert [g["matchup_id"] for g in semis["games"]] == [
        semis["matchups"][0]["id"]
    ] * 3 + [semis["matchups"][1]["id"]] * 3
    [final_game_2] = [g for g in rounds[1]["games"] if g["game_number"] == 2]
    assert final_game_2["home"]["label"] == "Ganador del cruce 2"
    assert sum(len(r["games"]) for r in rounds) == 12
    assert fixture(liga, group) == {"group_id": group["id"], "rounds": rounds}


def test_best_vs_worst_leaves_the_semis_to_be_defined(liga: Liga) -> None:
    group = knockout(liga, 8, reseeding="best_vs_worst", third_place=True)
    rounds = build(liga, group).json()["rounds"]
    assert [r["name"] for r in rounds] == [
        "Cuartos de final",
        "Semifinal",
        "Final",
        "Tercer puesto",
    ]
    assert bracket(rounds)[1] == (
        "Semifinal",
        [("A definir", "A definir"), ("A definir", "A definir")],
    )
    for matchup in rounds[1]["matchups"]:
        for side in (matchup["home"], matchup["away"]):
            assert side == {
                "slot_id": None,
                "from_matchup_id": None,
                "from_result": None,
                "label": "A definir",
                "registration_id": None,
            }
    assert bracket(rounds)[2] == (
        "Final",
        [("Ganador del cruce 5", "Ganador del cruce 6")],
    )
    # Los partidos de las semis existen aunque sus equipos estén a definir.
    assert len(rounds[1]["games"]) == 2


def test_six_slots_best_vs_worst_shows_the_byes(liga: Liga) -> None:
    group = knockout(liga, 6, reseeding="best_vs_worst")
    rounds = build(liga, group).json()["rounds"]
    assert [b["label"] for b in rounds[0]["byes"]] == [OCHO[0][0], OCHO[1][0]]
    assert bracket(rounds)[1][1] == [("A definir", "A definir")] * 2


def test_two_slots_play_the_final(liga: Liga) -> None:
    group = knockout(liga, 2, best_of=5)
    rounds = build(liga, group).json()["rounds"]
    assert bracket(rounds) == [("Final", [(OCHO[0][0], OCHO[1][0])])]
    assert [g["if_needed"] for g in rounds[0]["games"]] == [
        False,
        False,
        False,
        True,
        True,
    ]


def test_cannot_build(db: Session, liga: Liga) -> None:
    _, fase_regular = regular_season(liga)
    r = build(liga, fase_regular)
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Fase regular no es un cuadro de eliminación: su fixture no es una llave"
    )

    lonely = knockout(liga, 1)
    r = build(liga, lonely)
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Para armar la llave, Copa necesita al menos 2 cupos (tiene 1)"
    )
    empty = knockout(liga, 0)
    assert build(liga, empty).status_code == 409

    # El tercer puesto con menos de 4 cupos no se puede guardar por la API, pero si
    # llegara a pasar, la llave no se arma.
    three = knockout(liga, 3)
    row = db.get(Group, uuid.UUID(three["id"]))
    assert row
    row.third_place = True
    db.add(row)
    db.commit()
    r = build(liga, three)
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Copa juega el partido por el tercer puesto, que necesita al menos 4 cupos "
        "(tiene 3)"
    )
    assert fixture(liga, three)["rounds"] == []


def test_already_built_and_regenerate(db: Session, liga: Liga) -> None:
    group = knockout(liga, 4, third_place=True)
    first = build(liga, group).json()
    r = build(liga, group)
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Copa ya tiene la llave armada. Para armarla de nuevo, regenerala"
    )

    # Sin asignaciones, se regenera directo: la misma llave con partidos nuevos.
    r = build(liga, group, "?regenerate=true")
    assert r.status_code == 200, r.text
    second = r.json()
    assert bracket(second["rounds"]) == bracket(first["rounds"])
    old_ids = {g["id"] for rnd in first["rounds"] for g in rnd["games"]}
    new_ids = {g["id"] for rnd in second["rounds"] for g in rnd["games"]}
    assert old_ids.isdisjoint(new_ids)
    group_id = uuid.UUID(group["id"])
    db.expire_all()
    assert len(db.exec(select(Round).where(Round.group_id == group_id)).all()) == 3
    assert len(db.exec(select(Matchup).where(Matchup.group_id == group_id)).all()) == 4
    assert len(db.exec(select(Game).where(Game.group_id == group_id)).all()) == 4


@pytest.mark.parametrize(
    "assignment", ["scheduled_at", "venue", "scorekeeper", "referee"]
)
def test_regenerate_asks_to_confirm_losing_assignments(
    client: TestClient, db: Session, liga: Liga, assignment: str
) -> None:
    group = knockout(liga, 4)
    built = build(liga, group).json()
    game_id = uuid.UUID(built["rounds"][0]["games"][0]["id"])
    game = db.get(Game, game_id)
    assert game
    if assignment == "scheduled_at":
        game.scheduled_at = datetime(2026, 12, 12, 21, tzinfo=UTC)
    elif assignment == "venue":
        game.venue_id = uuid.UUID(
            liga.ok(
                "post",
                "venues",
                {
                    "name": "Club Rivadavia",
                    "address": "Rivadavia 1200",
                    "city": "Concepción del Uruguay",
                    "province": "Entre Ríos",
                },
            )["id"]
        )
    elif assignment == "scorekeeper":
        game.scorekeeper_user_id = create_member(
            db, client, liga.organization, OrgRole.SCOREKEEPER
        ).user.id
    else:
        db.add(GameReferee(game_id=game.id, org_person_id=referee(db, liga).id))
    db.add(game)
    db.commit()

    r = build(liga, group, "?regenerate=true")
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Algunos partidos de Copa ya tienen fecha, sede, árbitros o planillero. Si "
        "regenerás la llave, se pierden esas asignaciones: confirmalo para seguir"
    )
    # Nada cambió.
    assert fixture(liga, group)["rounds"][0]["games"][0]["id"] == str(game_id)

    r = build(liga, group, "?regenerate=true&discard_assignments=true")
    assert r.status_code == 200, r.text
    games = [g for rnd in r.json()["rounds"] for g in rnd["games"]]
    assert all(
        g["scheduled_at"] is None
        and g["venue_id"] is None
        and g["scorekeeper_user_id"] is None
        and g["referee_ids"] == []
        for g in games
    )
    db.expire_all()
    assert db.get(Game, game_id) is None


def test_delete_and_build_again(liga: Liga) -> None:
    group = knockout(liga, 4)
    build(liga, group)
    liga.ok("delete", liga.t(f"groups/{group['id']}/fixture"))
    assert fixture(liga, group)["rounds"] == []
    assert build(liga, group).status_code == 200


def test_only_the_admin_builds_the_bracket(
    client: TestClient, db: Session, liga: Liga
) -> None:
    group = knockout(liga, 4)
    for role in (OrgRole.SCOREKEEPER, OrgRole.DELEGATE, OrgRole.REFEREE):
        member = create_member(db, client, liga.organization, role)
        r = liga.call(
            "post", liga.t(f"groups/{group['id']}/fixture/knockout"), member=member
        )
        assert r.status_code == 403, role
    assert fixture(liga, group)["rounds"] == []
    # Cualquier miembro ve la llave.
    build(liga, group)
    member = create_member(db, client, liga.organization, OrgRole.SCOREKEEPER)
    r = liga.call("get", liga.t(f"groups/{group['id']}/fixture"), member=member)
    assert r.status_code == 200
    assert len(r.json()["rounds"]) == 2


def test_platform_admin_builds_any_bracket(
    client: TestClient, liga: Liga, superuser_token_headers: dict[str, str]
) -> None:
    group = knockout(liga, 4)
    r = client.post(
        liga.url(liga.t(f"groups/{group['id']}/fixture/knockout")),
        headers=superuser_token_headers,
    )
    assert r.status_code == 200


def test_cross_organization_bracket(client: TestClient, db: Session) -> None:
    a = Liga(client, db, LIGA_EMPRESARIAL[:2])
    b = Liga(client, db, LIGA_EMPRESARIAL[:2])
    group_b = knockout(b, 2)

    # Con el cuadro de B por el torneo de A: no existe.
    r = a.call("post", a.t(f"groups/{group_b['id']}/fixture/knockout"))
    assert r.status_code == 404
    # Con el torneo de B por la organización de A: el torneo no existe.
    r = a.call(
        "post", f"tournaments/{b.tournament}/groups/{group_b['id']}/fixture/knockout"
    )
    assert r.status_code == 404
    # Por la ruta de B, sin ser miembro: la organización no existe.
    r = a.call("post", b.t(f"groups/{group_b['id']}/fixture/knockout"))
    assert r.status_code == 404
    assert fixture(b, group_b)["rounds"] == []


# --- Localía de las series (formato NBA) ------------------------------------------------


def test_series_home_court(liga: Liga) -> None:
    """El mejor ubicado (el lado de arriba) es local a 1 partido y, en las series, como
    en la NBA: 1-1-1, 2-2-1 y 2-2-1-1-1."""
    t = [name for name, _ in OCHO]
    for best_of, top_hosts in [
        (1, [True]),
        (3, [True, False, True]),
        (5, [True, True, False, False, True]),
        (7, [True, True, False, False, True, False, True]),
    ]:
        group = knockout(liga, 2, best_of=best_of)
        [final] = build(liga, group).json()["rounds"]
        assert [(g["home"]["label"], g["away"]["label"]) for g in final["games"]] == [
            (t[0], t[1]) if top else (t[1], t[0]) for top in top_hosts
        ], best_of


# --- Sorteo ---------------------------------------------------------------------------


def seeded(monkeypatch: pytest.MonkeyPatch, seed: int) -> list[int]:
    """Cambia el azar del sorteo por uno con semilla; devuelve cómo queda [0..7]."""
    monkeypatch.setattr(draw, "_system_random", random.Random(seed))
    return draw.draw_order(list(range(8)), random.Random(seed))


def test_draw_the_bracket(monkeypatch: pytest.MonkeyPatch, liga: Liga) -> None:
    group = knockout(liga, 8)
    before = [s["id"] for s in group["slots"]]
    order = seeded(monkeypatch, 5)
    assert order != list(range(8))

    r = build(liga, group, "?draw=true")
    assert r.status_code == 200, r.text
    rounds = r.json()["rounds"]
    # Los cupos quedan en el orden sorteado, numerados desde 1...
    after = liga.ok("get", liga.t(f"groups/{group['id']}"))["slots"]
    assert [s["id"] for s in after] == [before[i] for i in order]
    assert [s["seed"] for s in after] == list(range(1, 9))
    # ...y la llave sale de ese orden: el nuevo cupo 1 contra el nuevo 8.
    labels = [s["label"] for s in after]
    assert bracket(rounds)[0] == (
        "Cuartos de final",
        [
            (labels[0], labels[7]),
            (labels[3], labels[4]),
            (labels[1], labels[6]),
            (labels[2], labels[5]),
        ],
    )

    # Con fixture, sortear de nuevo es regenerar; el orden no depende del anterior.
    r = build(liga, group, "?draw=true")
    assert r.status_code == 409
    order = seeded(monkeypatch, 11)
    r = build(liga, group, "?draw=true&regenerate=true")
    assert r.status_code == 200, r.text
    again = liga.ok("get", liga.t(f"groups/{group['id']}"))["slots"]
    assert [s["id"] for s in again] == [after[i]["id"] for i in order]


def test_position_slots_are_not_drawn(liga: Liga) -> None:
    _, fase_regular = regular_season(liga)
    final = liga.stage("Fase final")
    oro = liga.group(
        final,
        name="Copa de Oro",
        format="knockout",
        slots=positions(fase_regular, 1, 4),
    )
    r = build(liga, oro, "?draw=true")
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Los cupos de Copa de Oro salen de las posiciones de otro cuadro: los cruces "
        "los define la tabla, no se sortean"
    )
    assert fixture(liga, oro)["rounds"] == []
    assert liga.ok("get", liga.t(f"groups/{oro['id']}"))["slots"] == oro["slots"]


def test_reordering_the_slots_changes_the_bracket(liga: Liga) -> None:
    group = knockout(liga, 4)
    t = [name for name, _ in OCHO]
    assert bracket(build(liga, group).json()["rounds"])[0][1] == [
        (t[0], t[3]),
        (t[1], t[2]),
    ]
    # Con la llave armada, los cupos no se mueven: se borra, se reordena y se arma.
    slots = [s["id"] for s in group["slots"]]
    url = liga.t(f"groups/{group['id']}/slots/order")
    new_order = [slots[0], slots[2], slots[1], slots[3]]
    assert liga.call("put", url, {"slot_ids": new_order}).status_code == 409
    liga.ok("delete", liga.t(f"groups/{group['id']}/fixture"))
    liga.ok("put", url, {"slot_ids": new_order})
    assert bracket(build(liga, group).json()["rounds"])[0][1] == [
        (t[0], t[3]),
        (t[2], t[1]),
    ]
