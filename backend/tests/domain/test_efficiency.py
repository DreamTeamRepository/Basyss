"""Valoración FIBA y MVP (E6.4), con empates."""

from app.domain.box_score import StatLine
from app.domain.efficiency import (
    LEADER_STATS,
    Candidate,
    LeaderCandidate,
    SeasonCandidate,
    efficiency,
    game_mvp,
    leaders,
    min_games,
    tournament_mvp,
)


def winner(candidate: Candidate | SeasonCandidate | None) -> object:
    assert candidate is not None
    return candidate.player


def test_efficiency() -> None:
    line = StatLine(
        two_made=5,
        two_attempted=9,  # 4 errados
        three_made=2,
        three_attempted=6,  # 4 errados
        free_made=3,
        free_attempted=4,  # 1 errado
        offensive_rebounds=2,
        defensive_rebounds=5,
        assists=4,
        steals=2,
        blocks=1,
        fouls_drawn=3,
        turnovers=3,
        fouls=2,
    )
    # 19 puntos + 7 + 4 + 2 + 1 + 3 − 8 − 1 − 3 − 2 = 22
    assert efficiency(line) == 22
    assert efficiency(StatLine()) == 0
    assert efficiency(StatLine(two_attempted=3, turnovers=2)) == -5


def c(name: str, eff: int, pts: int = 10, won: bool = False) -> Candidate:
    return Candidate(name, name, eff, pts, won)


def test_game_mvp_and_ties() -> None:
    assert game_mvp([]) is None
    assert winner(game_mvp([c("A", 10), c("B", 15)])) == "B"
    # Empate en valoración: el del ganador.
    assert winner(game_mvp([c("A", 15), c("B", 15, won=True)])) == "B"
    # Mismo equipo: más puntos.
    assert winner(game_mvp([c("A", 15, 10, True), c("B", 15, 20, True)])) == "B"
    # Todo igual: orden alfabético.
    assert winner(game_mvp([c("Zeta", 15), c("Alfa", 15)])) == "Alfa"


def s(
    name: str, games: int, total: int, team_games: int = 10, pts: int = 100
) -> SeasonCandidate:
    return SeasonCandidate(name, name, games, team_games, total, pts)


def test_tournament_mvp_needs_the_minimum_games() -> None:
    assert min_games(7, 50) == 4
    assert min_games(10, 50) == 5
    # El de mejor promedio jugó poco: no entra.
    mvp = tournament_mvp([s("Pocos", 2, 60), s("Muchos", 8, 160)], 50)
    assert mvp is not None and mvp.player == "Muchos"
    assert tournament_mvp([s("Pocos", 2, 60)], 50) is None
    # Con 0 % entra cualquiera que haya jugado.
    assert (
        winner(tournament_mvp([s("Pocos", 2, 60), s("Muchos", 8, 160)], 0)) == "Pocos"
    )


def test_tournament_mvp_ties() -> None:
    # Mismo promedio (20): más valoración total.
    assert winner(tournament_mvp([s("A", 5, 100), s("B", 6, 120)], 50)) == "B"
    # Todo igual menos los puntos.
    assert (
        winner(tournament_mvp([s("A", 5, 100, pts=90), s("B", 5, 100, pts=95)], 50))
        == "B"
    )


def lc(name: str, games: int, points: int, team_games: int = 4) -> LeaderCandidate:
    totals = dict.fromkeys(LEADER_STATS, 0) | {"points": points}
    return LeaderCandidate(name, name, games, team_games, totals)


def test_leaders_need_the_minimum_games() -> None:
    ranking = leaders(
        [lc("Uno", 1, 40), lc("Dos", 2, 30), lc("Tres", 4, 48)], "points", 50
    )
    # "Uno" promedia 40 pero jugó 1 de 4 (menos del 50 %): no aparece.
    assert [(c.player, avg) for c, avg in ranking] == [("Dos", 15.0), ("Tres", 12.0)]


def test_leaders_ties() -> None:
    # Mismo promedio: más total; después, alfabético.
    ranking = leaders([lc("B", 2, 20), lc("A", 4, 40), lc("C", 4, 40)], "points", 50)
    assert [c.player for c, _ in ranking] == ["A", "C", "B"]
