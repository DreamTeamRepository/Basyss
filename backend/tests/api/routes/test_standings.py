"""Tabla de posiciones por la API (E4.3): se guarda con cada resultado, reconstruirla da
lo mismo, puntos del reglamento, permisos y acceso cruzado."""

import random
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.models import Group, StandingRow
from app.services import standings as service
from tests.utils.liga import Liga, positions, regular_season


class Tabla:
    def __init__(self, client: TestClient, db: Session) -> None:
        self.db = db
        self.liga = liga = Liga(client, db)
        _, self.group = regular_season(liga)
        self.fixture = liga.ok(
            "post", liga.t(f"groups/{self.group['id']}/fixture/round-robin")
        )
        self.games = [g for r in self.fixture["rounds"] for g in r["games"]]

    def result(self, game: dict[str, Any], body: dict[str, Any]) -> Any:
        return self.liga.ok("put", self.liga.t(f"games/{game['id']}/result"), body)

    def status(self, game: dict[str, Any], status: str) -> Any:
        return self.liga.ok(
            "post", self.liga.t(f"games/{game['id']}/status"), {"status": status}
        )

    def standings(self) -> dict[str, Any]:
        data: dict[str, Any] = self.liga.ok(
            "get", self.liga.t(f"groups/{self.group['id']}/standings")
        )
        return data

    def stored_equals_rebuilt(self) -> None:
        self.db.expire_all()
        group = self.db.get(Group, self.group["id"])
        assert group
        rebuilt = [
            (r.slot_id, r.position, r.played, r.won, r.points_for, r.points)
            for r in service.compute_rows(self.db, group)
        ]
        shown = [
            (
                r["slot_id"],
                r["position"],
                r["played"],
                r["won"],
                r["points_for"],
                r["points"],
            )
            for r in self.standings()["rows"]
        ]
        assert [(str(a), *rest) for a, *rest in rebuilt] == shown


@pytest.fixture
def t(client: TestClient, db: Session) -> Tabla:
    return Tabla(client, db)


def test_empty_table_in_seed_order(t: Tabla) -> None:
    data = t.standings()
    assert data["group_id"] == t.group["id"]
    assert [r["label"] for r in data["rows"]] == [
        slot["label"] for slot in t.group["slots"]
    ]
    assert all(r["played"] == 0 for r in data["rows"])
    assert data["rows"][0]["team"]["short_name"] == "MKT"


def test_results_update_the_table(t: Tabla) -> None:
    game = t.games[0]
    t.result(game, {"home_score": 70, "away_score": 61})
    rows = {r["slot_id"]: r for r in t.standings()["rows"]}
    home, away = rows[game["home"]["slot_id"]], rows[game["away"]["slot_id"]]
    assert (home["played"], home["won"], home["points"], home["diff"]) == (1, 1, 2, 9)
    assert (away["played"], away["lost"], away["points"], away["diff"]) == (
        1,
        1,
        1,
        -9,
    )
    assert t.standings()["rows"][0]["slot_id"] == home["slot_id"]
    # Un partido en juego no cuenta.
    t.status(t.games[1], "live")
    t.result(t.games[1], {"home_score": 10, "away_score": 2})
    assert sum(r["played"] for r in t.standings()["rows"]) == 2
    # W.O.: 0 puntos al ausente (FIBA).
    t.result(t.games[2], {"outcome": "forfeit", "loser_side": "away"})
    rows = {r["slot_id"]: r for r in t.standings()["rows"]}
    assert rows[t.games[2]["away"]["slot_id"]]["points"] == 0
    t.stored_equals_rebuilt()


def test_points_follow_the_ruleset(t: Tabla) -> None:
    t.liga.ok(
        "patch",
        f"tournaments/{t.liga.tournament}",
        {"ruleset": {"points_win": 3, "points_loss": 0}},
    )
    game = t.games[0]
    t.result(game, {"home_score": 70, "away_score": 61})
    rows = {r["slot_id"]: r for r in t.standings()["rows"]}
    assert rows[game["home"]["slot_id"]]["points"] == 3
    assert rows[game["away"]["slot_id"]]["points"] == 0


def test_rebuilding_gives_the_same_table(t: Tabla, db: Session) -> None:
    """Una temporada al azar (con W.O., defaults, cierres y correcciones): después de
    cada cambio, la tabla guardada es la misma que la calculada desde cero."""
    rng = random.Random(41)
    for game in t.games:
        roll = rng.random()
        if roll < 0.1:
            body: dict[str, Any] = {
                "outcome": "forfeit",
                "loser_side": rng.choice(["home", "away"]),
            }
        elif roll < 0.2:
            body = {
                "outcome": "default_loss",
                "loser_side": rng.choice(["home", "away"]),
                "home_score": rng.randint(0, 60),
                "away_score": rng.randint(0, 60),
            }
        else:
            home = rng.randint(40, 100)
            body = {"home_score": home, "away_score": home + rng.choice([-7, 3, 12])}
        t.result(game, body)
        if rng.random() < 0.5:
            t.status(game, "closed")
            if rng.random() < 0.3:
                t.result(game, {"home_score": 1, "away_score": 0})
        t.stored_equals_rebuilt()
    data = t.standings()
    assert sum(r["played"] for r in data["rows"]) == 2 * len(t.games)
    # El administrador la reconstruye: da lo mismo.
    before = data["rows"]
    rebuilt = t.liga.ok("post", t.liga.t(f"groups/{t.group['id']}/standings/rebuild"))
    assert rebuilt["rows"] == before
    # Y el comando para todos los cuadros también.
    service.rebuild_all(db)
    assert t.standings()["rows"] == before
    stored = db.query(StandingRow).filter_by(group_id=t.group["id"]).count()
    assert stored == len(t.group["slots"])


def test_knockout_has_no_table(t: Tabla) -> None:
    stage = t.liga.stage("Fase final")
    copa = t.liga.group(
        stage,
        name="Copa",
        format="knockout",
        slots={"registration_ids": [r["id"] for r in t.liga.registrations[:4]]},
    )
    r = t.liga.call("get", t.liga.t(f"groups/{copa['id']}/standings"))
    assert r.status_code == 409


def test_permissions_and_cross_access(
    client: TestClient, db: Session, t: Tabla
) -> None:
    from app.models import OrgRole
    from tests.utils.organization import create_member

    player = create_member(db, client, t.liga.organization, OrgRole.PLAYER)
    path = t.liga.t(f"groups/{t.group['id']}/standings")
    assert t.liga.call("get", path, member=player).status_code == 200
    assert t.liga.call("post", f"{path}/rebuild", member=player).status_code == 403
    other = Liga(client, db)
    assert other.call("get", path).status_code == 404
    r = client.get(t.liga.url(path), headers=other.admin.headers)
    assert r.status_code == 404


def test_tiebreak_criterion_is_shown(t: Tabla) -> None:
    """Dos equipos con los mismos puntos: el que ganó el partido entre ellos va arriba,
    y la tabla dice por qué (Apéndice D, E4.4)."""
    first = t.games[0]
    winner_slot, loser_slot = first["home"]["slot_id"], first["away"]["slot_id"]
    t.result(first, {"home_score": 70, "away_score": 61})

    def slots_of(game: dict[str, Any]) -> set[str]:
        return {game["home"]["slot_id"], game["away"]["slot_id"]}

    def another_game(slot: str, avoid: set[str]) -> dict[str, Any]:
        """Un partido de `slot` contra alguien que no esté en `avoid`."""
        return next(
            g
            for g in t.games
            if slot in slots_of(g) and not (slots_of(g) - {slot}) & avoid
        )

    def play(game: dict[str, Any], slot: str, *, wins: bool) -> None:
        mine = "home_score" if game["home"]["slot_id"] == slot else "away_score"
        theirs = "away_score" if mine == "home_score" else "home_score"
        t.result(game, {mine: 80 if wins else 60, theirs: 60 if wins else 80})

    # El ganador pierde otro partido y el perdedor gana otro: los dos con 3 puntos.
    lost = another_game(winner_slot, {loser_slot})
    play(lost, winner_slot, wins=False)
    won = another_game(loser_slot, {winner_slot} | slots_of(lost))
    play(won, loser_slot, wins=True)
    rows = {r["slot_id"]: r for r in t.standings()["rows"]}
    winner, beaten = rows[winner_slot], rows[loser_slot]
    assert winner["points"] == beaten["points"] == 3
    assert winner["position"] < beaten["position"]
    assert winner["criterion"] == "head_to_head_points"
    assert winner["criterion_name"] == "Puntos entre los empatados"
    t.stored_equals_rebuilt()


def test_zones_say_where_each_position_goes(t: Tabla) -> None:
    """Las zonas de la tabla (E11.7): los puestos que toman los cuadros siguientes, con
    el nombre del cuadro, o el de su fase si es el único de la fase."""
    assert t.standings()["zones"] == []
    final = t.liga.stage("Fase final")
    plata = t.liga.group(
        final,
        name="Copa de Plata",
        format="round_robin",
        slots=positions(t.group, 3, 4),
    )
    oro = t.liga.group(
        final, name="Copa de Oro", format="knockout", slots=positions(t.group, 1, 2)
    )
    repechaje = t.liga.group(
        t.liga.stage("Reclasificación"),
        name="Cuadro",
        format="round_robin",
        slots=positions(t.group, 5, 7),
    )
    assert t.standings()["zones"] == [
        {"group_id": oro["id"], "name": "Copa de Oro", "positions": [1, 2]},
        {"group_id": plata["id"], "name": "Copa de Plata", "positions": [3, 4]},
        {
            "group_id": repechaje["id"],
            "name": "Reclasificación",
            "positions": [5, 6, 7],
        },
    ]


def test_last_round_only_when_complete(t: Tabla) -> None:
    """ "Después de la Fecha N" (E11.7): la última fecha con resultados, si terminó."""
    assert t.standings()["last_round"] is None
    first, second = t.fixture["rounds"][0], t.fixture["rounds"][1]
    for game in first["games"]:
        t.result(game, {"home_score": 70, "away_score": 61})
    assert t.standings()["last_round"] == first["name"]
    # Con la fecha siguiente a medias, la tabla no es "después de" ninguna.
    t.result(second["games"][0], {"home_score": 70, "away_score": 61})
    if len(second["games"]) > 1:
        assert t.standings()["last_round"] is None
    for game in second["games"][1:]:
        t.result(game, {"home_score": 70, "away_score": 61})
    assert t.standings()["last_round"] == second["name"]


def test_last_round_waits_for_earlier_rounds(t: Tabla) -> None:
    """Si una fecha terminó pero una anterior tiene un partido sin resultado, la tabla no
    es "después de" ninguna (E11.7)."""
    first, second = t.fixture["rounds"][0], t.fixture["rounds"][1]
    for game in first["games"][1:]:
        t.result(game, {"home_score": 70, "away_score": 61})
    for game in second["games"]:
        t.result(game, {"home_score": 70, "away_score": 61})
    assert t.standings()["last_round"] is None
    t.result(first["games"][0], {"home_score": 70, "away_score": 61})
    assert t.standings()["last_round"] == second["name"]
