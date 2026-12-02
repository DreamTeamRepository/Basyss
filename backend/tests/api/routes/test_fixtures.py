"""Fixture de un cuadro: lectura, borrado, cascadas y el bloqueo de la estructura.

El armado lo suman E3.7 y E3.8; acá las rondas, cruces y partidos se cargan directo en
la base.
"""

import uuid
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, col, select

from app.domain.knockout import MatchupResult
from app.models import (
    DocumentType,
    Game,
    GameReferee,
    GameStatus,
    Group,
    GroupSlot,
    Matchup,
    OrgPerson,
    Person,
    Round,
    Stage,
)
from app.services import fixtures as service
from tests.utils.liga import Liga, positions, regular_season


@pytest.fixture
def liga(client: TestClient, db: Session) -> Liga:
    return Liga(client, db)


def referee(db: Session, liga: Liga) -> OrgPerson:
    person = Person(
        first_name="Árbitro",
        last_name="De prueba",
        birth_date=date(1990, 1, 1),
        document_type=DocumentType.OTHER,
        document_number=uuid.uuid4().hex[:12],
    )
    db.add(person)
    db.flush()
    org_person = OrgPerson(organization_id=liga.organization.id, person_id=person.id)
    db.add(org_person)
    db.commit()
    db.refresh(org_person)
    return org_person


def round_robin_fixture(
    db: Session, liga: Liga, group: dict[str, Any]
) -> tuple[Round, Game]:
    """Fecha 1 con un partido entre los cupos 1 y 2, y un árbitro."""
    slots = group["slots"]
    round_ = Round(group_id=uuid.UUID(group["id"]), number=1, name="Fecha 1")
    db.add(round_)
    db.flush()
    game = Game(
        organization_id=liga.organization.id,
        group_id=round_.group_id,
        round_id=round_.id,
        home_slot_id=uuid.UUID(slots[0]["id"]),
        away_slot_id=uuid.UUID(slots[1]["id"]),
    )
    db.add(game)
    db.flush()
    db.add(GameReferee(game_id=game.id, org_person_id=referee(db, liga).id))
    db.commit()
    return round_, game


def knockout_fixture(db: Session, liga: Liga, group: dict[str, Any]) -> list[Matchup]:
    """Semis 1-4 y 2-3, final y tercer puesto, con un partido por cruce."""
    group_id = uuid.UUID(group["id"])
    slot = [uuid.UUID(s["id"]) for s in group["slots"]]
    semis = Round(group_id=group_id, number=1, name="Semifinal")
    final = Round(group_id=group_id, number=2, name="Final")
    third = Round(group_id=group_id, number=3, name="Tercer puesto")
    db.add_all([semis, final, third])
    db.flush()
    m1 = Matchup(
        group_id=group_id,
        round_id=semis.id,
        number=1,
        home_slot_id=slot[0],
        away_slot_id=slot[3],
    )
    m2 = Matchup(
        group_id=group_id,
        round_id=semis.id,
        number=2,
        home_slot_id=slot[1],
        away_slot_id=slot[2],
    )
    db.add_all([m1, m2])
    db.flush()
    m3 = Matchup(
        group_id=group_id,
        round_id=final.id,
        number=3,
        home_from_matchup_id=m1.id,
        home_from_result=MatchupResult.WINNER,
        away_from_matchup_id=m2.id,
        away_from_result=MatchupResult.WINNER,
    )
    m4 = Matchup(
        group_id=group_id,
        round_id=third.id,
        number=4,
        home_from_matchup_id=m1.id,
        home_from_result=MatchupResult.LOSER,
    )
    db.add_all([m3, m4])
    db.flush()
    for matchup in (m1, m2, m3, m4):
        db.add(
            Game(
                organization_id=liga.organization.id,
                group_id=group_id,
                round_id=matchup.round_id,
                matchup_id=matchup.id,
            )
        )
    db.commit()
    return [m1, m2, m3, m4]


def test_empty_fixture(liga: Liga) -> None:
    _, group = regular_season(liga)
    fixture = liga.ok("get", liga.t(f"groups/{group['id']}/fixture"))
    assert fixture == {"group_id": group["id"], "rounds": []}
    # Borrar un fixture vacío no hace nada malo.
    r = liga.call("delete", liga.t(f"groups/{group['id']}/fixture"))
    assert r.json() == {"message": "Borraste el fixture de Fase regular"}


def test_round_robin_fixture_with_labels(db: Session, liga: Liga) -> None:
    _, group = regular_season(liga)
    round_, game = round_robin_fixture(db, liga, group)
    fixture = liga.ok("get", liga.t(f"groups/{group['id']}/fixture"))
    [read] = fixture["rounds"]
    assert (read["id"], read["number"], read["name"]) == (str(round_.id), 1, "Fecha 1")
    assert read["matchups"] == []
    [read_game] = read["games"]
    assert read_game["id"] == str(game.id)
    assert read_game["status"] == GameStatus.SCHEDULED
    assert read_game["game_number"] == 1
    assert read_game["matchup_id"] is None
    assert read_game["home"]["label"] == "Maxikiosco Tato"
    assert read_game["away"]["label"] == "Tiro y Gimnasia"
    assert read_game["home"]["slot_id"] == group["slots"][0]["id"]
    assert len(read_game["referee_ids"]) == 1
    assert read_game["scheduled_at"] is None
    assert liga.ok("get", liga.t(f"groups/{group['id']}"))["has_fixture"] is True


def test_knockout_fixture_with_labels(db: Session, liga: Liga) -> None:
    _, fase_regular = regular_season(liga)
    final = liga.stage("Fase final")
    oro = liga.group(
        final,
        name="Copa de Oro",
        format="knockout",
        third_place=True,
        slots=positions(fase_regular, 1, 4),
    )
    knockout_fixture(db, liga, oro)
    rounds = liga.ok("get", liga.t(f"groups/{oro['id']}/fixture"))["rounds"]
    assert [r["name"] for r in rounds] == ["Semifinal", "Final", "Tercer puesto"]
    semis = rounds[0]["matchups"]
    assert [(m["home"]["label"], m["away"]["label"]) for m in semis] == [
        ("1° de Fase regular", "4° de Fase regular"),
        ("2° de Fase regular", "3° de Fase regular"),
    ]
    [final_matchup] = rounds[1]["matchups"]
    assert final_matchup["home"]["label"] == "Ganador del cruce 1"
    assert final_matchup["home"]["from_result"] == "winner"
    assert final_matchup["away"]["label"] == "Ganador del cruce 2"
    [third] = rounds[2]["matchups"]
    assert third["home"]["label"] == "Perdedor del cruce 1"
    assert third["away"]["label"] == "A definir"
    # Los lados del partido salen del cruce.
    [final_game] = rounds[1]["games"]
    assert final_game["matchup_id"] == final_matchup["id"]
    assert final_game["home"]["label"] == "Ganador del cruce 1"
    assert rounds[0]["games"][0]["home"]["label"] == "1° de Fase regular"


def test_structure_is_locked_while_there_is_a_fixture(db: Session, liga: Liga) -> None:
    _, group = regular_season(liga)
    round_robin_fixture(db, liga, group)
    url = liga.t(f"groups/{group['id']}")
    slots = group["slots"]
    locked = (
        "Fase regular ya tiene el fixture generado. Para cambiar su formato o sus "
        "cupos, primero borrá el fixture del cuadro"
    )
    for method, path, body in [
        ("patch", url, {"legs": 2}),
        ("patch", url, {"format": "knockout"}),
        ("post", f"{url}/slots", positions({"id": str(uuid.uuid4())}, 1, 1)),
        ("put", f"{url}/slots/order", {"slot_ids": [s["id"] for s in slots]}),
        ("delete", f"{url}/slots/{slots[-1]['id']}", None),
    ]:
        r = liga.call(method, path, body)
        assert r.status_code == 409, (method, path)
        assert r.json()["detail"] == locked
    # El nombre sí, y mandar lo mismo que ya tiene no cambia la estructura.
    renamed = liga.ok("patch", url, {"name": "Zona única", "legs": 1})
    assert renamed["name"] == "Zona única"

    r = liga.call("delete", f"{url}/fixture")
    assert r.json() == {"message": "Borraste el fixture de Zona única"}
    assert (
        db.exec(select(Game).where(Game.group_id == uuid.UUID(group["id"]))).all() == []
    )
    assert liga.ok("patch", url, {"legs": 2})["has_fixture"] is False


def test_delete_fixture_removes_matchups_games_and_referees(
    db: Session, liga: Liga
) -> None:
    _, group = regular_season(liga)
    oro_stage = liga.stage("Fase final")
    oro = liga.group(
        oro_stage,
        name="Copa de Oro",
        format="knockout",
        slots=positions(group, 1, 4),
    )
    _, game = round_robin_fixture(db, liga, group)
    knockout_fixture(db, liga, oro)
    group_id = uuid.UUID(oro["id"])
    liga.ok("delete", liga.t(f"groups/{oro['id']}/fixture"))
    db.expire_all()
    assert db.exec(select(Matchup).where(Matchup.group_id == group_id)).all() == []
    assert db.exec(select(Round).where(Round.group_id == group_id)).all() == []
    assert db.exec(select(Game).where(Game.group_id == group_id)).all() == []
    # El de otro cuadro sigue.
    assert db.get(Game, game.id) is not None
    assert service.has_fixture(db, db.get(Group, uuid.UUID(group["id"])))  # type: ignore[arg-type]
    assert not service.groups_with_fixture(db, [])


def test_deleting_a_group_stage_or_tournament_cascades(db: Session, liga: Liga) -> None:
    _, fase_regular = regular_season(liga)
    final = liga.stage("Fase final")
    oro = liga.group(
        final,
        name="Copa de Oro",
        format="knockout",
        slots=positions(fase_regular, 1, 4),
    )
    plata = liga.group(
        final,
        name="Copa de Plata",
        format="round_robin",
        slots=positions(fase_regular, 5, 7),
    )
    rr_game_id = round_robin_fixture(db, liga, fase_regular)[1].id
    knockout_fixture(db, liga, oro)
    round_robin_fixture(db, liga, plata)

    # Borrar un cuadro de eliminación se lleva rondas, cruces, partidos y cupos.
    liga.ok("delete", liga.t(f"groups/{oro['id']}"))
    db.expire_all()
    oro_id = uuid.UUID(oro["id"])
    for model in (Round, Matchup, Game, GroupSlot):
        column = GroupSlot.group_id if model is GroupSlot else model.group_id  # type: ignore[attr-defined]
        assert db.exec(select(model).where(column == oro_id)).all() == []

    # Borrar la fase final se lleva Copa de Plata.
    liga.ok("delete", liga.t(f"stages/{final['id']}"))
    db.expire_all()
    assert db.get(Group, uuid.UUID(plata["id"])) is None

    # Borrar el torneo se lleva todo, árbitros incluidos.
    liga.ok("delete", f"tournaments/{liga.tournament}")
    db.expire_all()
    assert db.get(Game, rr_game_id) is None
    assert (
        db.exec(select(GameReferee).where(GameReferee.game_id == rr_game_id)).all()
        == []
    )
    assert (
        db.exec(
            select(Stage).where(col(Stage.tournament_id) == uuid.UUID(liga.tournament))
        ).all()
        == []
    )
