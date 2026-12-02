"""Aceptación de la etapa 4 (E4.8): el Apertura de la Liga Empresarial jugado entero
cargando solo resultados, contra un caso resuelto a mano.

Fase regular (7 equipos, una rueda). El mejor sembrado gana 80 a 70, salvo:
- RUS le gana a TyG 80 a 70.
- MSC le gana a AM 73 a 70 y BAL le gana a MSC 90 a 70.
- RN19 no se presenta contra MKT: W.O. (20 a 0, 0 puntos para RN19).

A mano:
| Equipo | PG-PP | Puntos |
| MKT | 6-0 | 12 |
| RUS | 5-1 | 11 |
| TyG | 4-2 | 10 |
| AM, MSC, BAL | 2-4 | 8 cada uno |
| RN19 | 0-6 (un W.O.) | 5 |

AM, MSC y BAL empatan en 8 y entre sí cada uno ganó un partido (circular). Decide la
diferencia entre ellos (Apéndice D): BAL +20 −10 = +10; AM −3 +10 = +7; MSC +3 −20 = −17.
Tabla: 1 MKT, 2 RUS, 3 TyG, 4 BAL, 5 AM, 6 MSC, 7 RN19.

Fase final:
- Copa de Oro (1° a 4°): semis MKT-BAL y RUS-TyG. Ganan MKT y TyG. Final: TyG campeón.
  Tercer puesto: RUS le gana a BAL.
- Copa de Plata (5° a 7°, triangular): AM le gana a MSC y a RN19, MSC a RN19.
"""

from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session

from tests.utils.liga import Liga, positions, regular_season

ORDER = ["MKT", "TyG", "RUS", "AM", "MSC", "BAL", "RN19"]
UPSETS = {("RUS", "TyG"): (80, 70), ("MSC", "AM"): (73, 70), ("BAL", "MSC"): (90, 70)}


def short(side: dict[str, Any], teams: dict[str, str]) -> str:
    return teams[side["registration_id"]]


def play(liga: Liga, game: dict[str, Any], body: dict[str, Any]) -> None:
    r = liga.call("put", liga.t(f"games/{game['id']}/result"), body)
    assert r.status_code == 200, r.text
    r = liga.call("post", liga.t(f"games/{game['id']}/status"), {"status": "closed"})
    assert r.status_code == 200, r.text


def win(
    game: dict[str, Any], winner: str, teams: dict[str, str], w: int, lo: int
) -> dict[str, int]:
    home_wins = short(game["home"], teams) == winner
    return {"home_score": w if home_wins else lo, "away_score": lo if home_wins else w}


def fixture(liga: Liga, group: dict[str, Any]) -> dict[str, Any]:
    data: dict[str, Any] = liga.ok("get", liga.t(f"groups/{group['id']}/fixture"))
    return data


def standings(liga: Liga, group: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = liga.ok(
        "get", liga.t(f"groups/{group['id']}/standings")
    )["rows"]
    return rows


def test_a_whole_tournament_with_results_only(client: TestClient, db: Session) -> None:
    liga = Liga(client, db)
    teams = {r["id"]: r["team"]["short_name"] for r in liga.registrations}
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

    # Fase regular.
    for round_ in fixture(liga, fase_regular)["rounds"]:
        for game in round_["games"]:
            home, away = short(game["home"], teams), short(game["away"], teams)
            if {home, away} == {"MKT", "RN19"}:
                loser = "home" if home == "RN19" else "away"
                play(liga, game, {"outcome": "forfeit", "loser_side": loser})
                continue
            pair = next((p for p in UPSETS if set(p) == {home, away}), None)
            if pair:
                play(liga, game, win(game, pair[0], teams, *UPSETS[pair]))
            else:
                better = min(home, away, key=ORDER.index)
                play(liga, game, win(game, better, teams, 80, 70))

    rows = standings(liga, fase_regular)
    assert [(r["team"]["short_name"], r["points"]) for r in rows] == [
        ("MKT", 12),
        ("RUS", 11),
        ("TyG", 10),
        ("BAL", 8),
        ("AM", 8),
        ("MSC", 8),
        ("RN19", 5),
    ]
    by_team = {r["team"]["short_name"]: r for r in rows}
    assert {by_team[t]["criterion"] for t in ("BAL", "AM", "MSC")} == {
        "head_to_head_diff"
    }
    assert by_team["MKT"]["criterion"] == "points"
    assert (by_team["RN19"]["won"], by_team["RN19"]["lost"]) == (0, 6)

    # Copa de Oro.
    rounds = fixture(liga, oro)["rounds"]
    semis = rounds[0]["games"]
    assert [(short(g["home"], teams), short(g["away"], teams)) for g in semis] == [
        ("MKT", "BAL"),
        ("RUS", "TyG"),
    ]
    play(liga, semis[0], win(semis[0], "MKT", teams, 85, 70))
    play(liga, semis[1], win(semis[1], "TyG", teams, 77, 75))
    rounds = fixture(liga, oro)["rounds"]
    final_game, third = rounds[1]["games"][0], rounds[2]["games"][0]
    assert (short(final_game["home"], teams), short(final_game["away"], teams)) == (
        "MKT",
        "TyG",
    )
    assert (short(third["home"], teams), short(third["away"], teams)) == ("BAL", "RUS")
    play(liga, final_game, win(final_game, "TyG", teams, 70, 68))
    play(liga, third, win(third, "RUS", teams, 90, 80))
    rounds = fixture(liga, oro)["rounds"]
    champion = rounds[1]["games"][0]
    assert champion["status"] == "closed"
    assert (champion["home_score"], champion["away_score"]) == (68, 70)

    # Copa de Plata.
    plata_rounds = fixture(liga, plata)["rounds"]
    for round_ in plata_rounds:
        for game in round_["games"]:
            playing = {short(game["home"], teams), short(game["away"], teams)}
            winner = "AM" if "AM" in playing else "MSC"
            play(liga, game, win(game, winner, teams, 70, 60))
    assert [r["team"]["short_name"] for r in standings(liga, plata)] == [
        "AM",
        "MSC",
        "RN19",
    ]

    # Nada quedó sin jugar, y reconstruir las tablas da lo mismo.
    games = liga.ok("get", liga.t("games"))["data"]
    assert len(games) == 21 + 4 + 3
    assert {g["status"] for g in games} == {"closed"}
    for group in (fase_regular, plata):
        before = standings(liga, group)
        rebuilt = liga.ok("post", liga.t(f"groups/{group['id']}/standings/rebuild"))
        assert rebuilt["rows"] == before
