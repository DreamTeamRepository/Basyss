"""Avance automático (E4.5): los cupos de posición se completan cuando termina el cuadro
de origen, y los cruces avanzan con cada resultado (tercer puesto, series al mejor de N y
reacomodo mejor contra peor)."""

from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session

from tests.utils.liga import LIGA_EMPRESARIAL, Liga, positions, regular_season


def result(liga: Liga, game: dict[str, Any], home: int, away: int) -> Any:
    return liga.call(
        "put",
        liga.t(f"games/{game['id']}/result"),
        {"home_score": home, "away_score": away},
    )


def fixture(liga: Liga, group: dict[str, Any]) -> dict[str, Any]:
    data: dict[str, Any] = liga.ok("get", liga.t(f"groups/{group['id']}/fixture"))
    return data


def play_regular_season(liga: Liga, group: dict[str, Any]) -> None:
    """El mejor sembrado le gana siempre al peor: la tabla queda en el orden de la lista
    (1 MKT, 2 TyG, ... 7 RN19)."""
    seed = {slot["id"]: slot["seed"] for slot in group["slots"]}
    for round_ in fixture(liga, group)["rounds"]:
        for game in round_["games"]:
            home_better = seed[game["home"]["slot_id"]] < seed[game["away"]["slot_id"]]
            r = result(liga, game, 80 if home_better else 60, 60 if home_better else 80)
            assert r.status_code == 200, r.text


def test_regular_season_fills_the_cups_and_semis_define_the_final(
    client: TestClient, db: Session
) -> None:
    liga = Liga(client, db)
    _, fase_regular = regular_season(liga)
    liga.ok("post", liga.t(f"groups/{fase_regular['id']}/fixture/round-robin"))
    final = liga.stage("Fase final")
    oro = liga.group(
        final,
        name="Copa de Oro",
        format="knockout",
        third_place=True,
        slots=positions(fase_regular, 1, 4),
    )
    plata = liga.group(
        final,
        name="Copa de Plata",
        format="round_robin",
        slots=positions(fase_regular, 5, 7),
    )
    liga.ok("post", liga.t(f"groups/{oro['id']}/fixture/knockout"))
    liga.ok("post", liga.t(f"groups/{plata['id']}/fixture/round-robin"))

    # Antes de terminar la fase regular, no se sabe quién juega.
    semi = fixture(liga, oro)["rounds"][0]["games"][0]
    assert semi["home"]["registration_id"] is None
    r = result(liga, semi, 70, 60)
    assert r.status_code == 409
    assert "Todavía no se sabe quién juega" in r.json()["detail"]
    r = liga.call("post", liga.t(f"games/{semi['id']}/status"), {"status": "live"})
    assert r.status_code == 409

    play_regular_season(liga, fase_regular)
    names = [name for name, _ in LIGA_EMPRESARIAL]

    # Las copas, con sus equipos (también en el formato).
    stages = {g["name"]: g for s in liga.stages() for g in s["groups"]}
    assert [s["label"] for s in stages["Copa de Oro"]["slots"]] == names[:4]
    assert [s["label"] for s in stages["Copa de Plata"]["slots"]] == names[4:]
    assert stages["Copa de Oro"]["slots"][0]["team"]["short_name"] == "MKT"
    oro_fixture = fixture(liga, oro)
    semis = oro_fixture["rounds"][0]["matchups"]
    assert [(m["home"]["label"], m["away"]["label"]) for m in semis] == [
        (names[0], names[3]),
        (names[1], names[2]),
    ]
    plata_teams = {
        side["label"]
        for r in fixture(liga, plata)["rounds"]
        for g in r["games"]
        for side in (g["home"], g["away"])
    }
    assert plata_teams == set(names[4:])

    # Semis: gana MKT y pierde TyG.
    first, second = oro_fixture["rounds"][0]["games"]
    assert result(liga, first, 75, 70).status_code == 200
    final_game = fixture(liga, oro)["rounds"][1]["games"][0]
    assert final_game["home"]["label"] == names[0]
    assert final_game["away"]["registration_id"] is None
    assert result(liga, second, 60, 66).status_code == 200
    rounds = fixture(liga, oro)["rounds"]
    final_game, third = rounds[1]["games"][0], rounds[2]["games"][0]
    assert (final_game["home"]["label"], final_game["away"]["label"]) == (
        names[0],
        names[2],
    )
    assert (third["home"]["label"], third["away"]["label"]) == (names[3], names[1])
    assert rounds[1]["matchups"][0]["home"]["from_matchup_id"] == semis[0]["id"]
    assert result(liga, final_game, 81, 79).status_code == 200


def test_best_of_three_series(client: TestClient, db: Session) -> None:
    liga = Liga(client, db)
    copa = liga.group(
        liga.stage("Playoffs"),
        name="Playoffs",
        format="knockout",
        best_of=3,
        slots={"registration_ids": [r["id"] for r in liga.registrations[:4]]},
    )
    built = liga.ok("post", liga.t(f"groups/{copa['id']}/fixture/knockout"))
    semi_games = [
        g
        for g in built["rounds"][0]["games"]
        if g["matchup_id"] == built["rounds"][0]["matchups"][0]["id"]
    ]
    top = built["rounds"][0]["matchups"][0]["home"]["label"]

    def win_for_top(game: dict[str, Any]) -> None:
        # En los partidos pares el de arriba es visitante.
        top_home = game["home"]["label"] == top
        assert (
            result(
                liga, game, 70 if top_home else 60, 60 if top_home else 70
            ).status_code
            == 200
        )

    win_for_top(semi_games[0])
    final = fixture(liga, copa)["rounds"][1]["matchups"][0]
    assert final["home"]["registration_id"] is None
    win_for_top(semi_games[1])
    final = fixture(liga, copa)["rounds"][1]["matchups"][0]
    assert final["home"]["label"] == top


def test_best_vs_worst_reseeding(client: TestClient, db: Session) -> None:
    """Seis cupos con mejor contra peor: 1 y 2 pasan directo; en cuartos 3-6 y 4-5. Si
    ganan 6 y 4, las semis son 1-6 y 2-4."""
    liga = Liga(client, db)
    copa = liga.group(
        liga.stage("Playoffs"),
        name="Playoffs",
        format="knockout",
        reseeding="best_vs_worst",
        slots={"registration_ids": [r["id"] for r in liga.registrations[:6]]},
    )
    built = liga.ok("post", liga.t(f"groups/{copa['id']}/fixture/knockout"))
    names = [name for name, _ in LIGA_EMPRESARIAL]
    quarters = built["rounds"][0]["games"]
    labels = {(g["home"]["label"], g["away"]["label"]): g for g in quarters}
    assert set(labels) == {(names[3], names[4]), (names[2], names[5])}
    assert result(liga, labels[(names[2], names[5])], 60, 70).status_code == 200
    semis = fixture(liga, copa)["rounds"][1]["matchups"]
    assert all(m["home"]["registration_id"] is None for m in semis)
    assert result(liga, labels[(names[3], names[4])], 70, 60).status_code == 200
    semis = fixture(liga, copa)["rounds"][1]["matchups"]
    assert [(m["home"]["label"], m["away"]["label"]) for m in semis] == [
        (names[0], names[5]),
        (names[1], names[3]),
    ]
