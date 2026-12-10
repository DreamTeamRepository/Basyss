"""Hitos de puntos y rachas por la API pública (E12.2): la racha cruza organizaciones
en el orden de las fechas de los partidos (no en el de carga), un partido de menos de
10 la corta, el hito cae en el partido que cruza el número y un menor no tiene ninguno."""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.models import Person
from tests.api.routes.test_achievements import Equipo
from tests.api.routes.test_achievements import person_achievements as achievements
from tests.utils.utils import unique_document

# Los tipos de E12.2. Los premios de E12.3 (MVP del partido, de la fecha, equipo
# ideal) caen en estos mismos partidos y se prueban en `test_round_awards.py`.
KINDS = frozenset({"points_milestone", "scoring_streak"})


def person_achievements(client: TestClient, person_id: str) -> list[dict[str, Any]]:
    return achievements(client, person_id, kinds=KINDS)


def kinds(found: list[dict[str, Any]], kind: str) -> list[tuple[Any, ...]]:
    return [
        (a["game_id"], a["value"], a["previous"], a["current"], a["best"])
        for a in found
        if a["kind"] == kind
    ]


def test_streak_and_milestone_across_two_organizations(
    client: TestClient, db: Session
) -> None:
    a = Equipo(client, db)
    player = a.entry()
    person_id = player["person_id"]
    person = db.get(Person, uuid.UUID(person_id))
    assert person
    b = Equipo(client, db)
    in_b = b.add_player(person)

    a.play(0, "2027-03-01", player, points=30)
    a.play(1, "2027-03-15", player, points=12)
    assert kinds(person_achievements(client, person_id), "scoring_streak") == []
    # Se carga después, pero se jugó entre los dos: la racha llega a tres en el último.
    b.play(0, "2027-03-08", in_b, points=40)
    [streak] = a.game_achievements(1, KINDS)
    assert streak["kind"] == "scoring_streak"
    assert (streak["value"], streak["current"], streak["best"]) == (3, True, True)
    assert streak["organization_slug"] == a.liga.organization.slug

    # En la otra organización la estira a cuatro y pasa los 100 puntos (82 + 25).
    b.play(1, "2027-03-22", in_b, points=25)
    milestone, longer = b.game_achievements(1, KINDS)
    assert milestone["kind"] == "points_milestone"
    assert (milestone["value"], milestone["previous"]) == (100, 82)
    assert milestone["line"]["points"] == 25
    assert milestone["key"].endswith(":100")
    assert longer["kind"] == "scoring_streak" and longer["value"] == 4
    assert longer["current"] and longer["best"]

    # Un partido de menos de 10 la corta: la racha ya no está vigente, pero sigue
    # siendo la mejor.
    a.play(2, "2027-03-29", player, points=8)
    assert a.game_achievements(2, KINDS) == []
    found = person_achievements(client, person_id)
    games = (a.games[1]["id"], b.games[1]["id"])
    assert kinds(found, "scoring_streak") == [
        (games[1], 4, None, False, True),
        (games[0], 3, None, False, False),
    ]
    assert kinds(found, "points_milestone") == [(games[1], 100, 82, True, False)]

    # Una corrección que baja el partido de la otra liga a 6 puntos corta la racha en
    # tres y saca el hito (76 puntos en total).
    b.box(1, in_b, points=6)
    assert b.game_achievements(1, KINDS) == []
    found = person_achievements(client, person_id)
    assert kinds(found, "scoring_streak") == [(games[0], 3, None, False, True)]
    assert kinds(found, "points_milestone") == []


def test_a_minor_has_no_milestones_or_streaks(client: TestClient, db: Session) -> None:
    a = Equipo(client, db)
    minor = a.liga.ok(
        "post",
        a.liga.t(f"registrations/{a.registration}/roster/new-player"),
        {
            "first_name": "Tomás",
            "last_name": "Goleador",
            "birth_date": "2012-05-01",
            "document_type": "dni",
            "document_number": unique_document(),
            "jersey_number": 77,
        },
    )
    for number in range(4):
        a.play(number, f"2027-03-0{number + 1}", minor, points=40)
    assert person_achievements(client, minor["person_id"]) == []
    assert all(a.game_achievements(n, KINDS) == [] for n in range(4))
