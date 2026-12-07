"""Valoración FIBA y MVP (E6.4).

Es pura: no sabe de la base ni de HTTP.

Valoración (la de FIBA, la que muestra la página para que se entienda):
    puntos + rebotes + asistencias + robos + tapas + faltas recibidas
    − tiros de campo errados − libres errados − pérdidas − faltas cometidas

MVP, con desempate definido (en este orden):
- Del partido: mayor valoración; empatados, el del equipo ganador; después más puntos;
  después el orden alfabético (apellido y nombre), para que siempre haya uno solo.
- De la fecha: lo mismo entre los jugadores de todos los partidos de la fecha.
- Del torneo: mayor valoración promedio entre los que jugaron al menos el porcentaje de
  partidos de su equipo que pide el reglamento (`leaders_min_games_percent`); empatados,
  más valoración total, más puntos y el orden alfabético.
"""

from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from math import ceil

from app.domain.box_score import StatLine, Totals


def efficiency(line: StatLine | Totals) -> int:
    missed_field = (line.two_attempted - line.two_made) + (
        line.three_attempted - line.three_made
    )
    missed_free = line.free_attempted - line.free_made
    return (
        line.points
        + line.rebounds
        + line.assists
        + line.steals
        + line.blocks
        + line.fouls_drawn
        - missed_field
        - missed_free
        - line.turnovers
        - line.fouls
    )


@dataclass(frozen=True)
class Candidate:
    player: Hashable
    # "Apellido Nombre", para el último desempate.
    sort_name: str
    efficiency: int
    points: int
    won: bool = False


def mvp_key(candidate: Candidate) -> tuple[int, bool, int, str]:
    """El orden del MVP: mayor valoración, el del equipo ganador, más puntos y el orden
    alfabético. Lo usan también el equipo ideal de la fecha (`round_awards.py`)."""
    c = candidate
    return (-c.efficiency, not c.won, -c.points, c.sort_name)


def game_mvp(candidates: Sequence[Candidate]) -> Candidate | None:
    """El MVP de un partido o de una fecha (None si no hay planillas)."""
    if not candidates:
        return None
    return min(candidates, key=mvp_key)


@dataclass(frozen=True)
class SeasonCandidate:
    player: Hashable
    sort_name: str
    games: int
    team_games: int
    total_efficiency: int
    points: int

    @property
    def average(self) -> float:
        return self.total_efficiency / self.games if self.games else 0.0


def min_games(team_games: int, percent: int) -> int:
    """Los partidos que tiene que haber jugado un jugador (redondeando para arriba)."""
    return ceil(team_games * percent / 100)


def tournament_mvp(
    candidates: Sequence[SeasonCandidate], min_percent: int
) -> SeasonCandidate | None:
    eligible = [
        c
        for c in candidates
        if c.games > 0 and c.games >= min_games(c.team_games, min_percent)
    ]
    if not eligible:
        return None
    return min(
        eligible,
        key=lambda c: (-c.average, -c.total_efficiency, -c.points, c.sort_name),
    )


LEADER_STATS = ("points", "rebounds", "assists", "steals", "blocks", "efficiency")


@dataclass(frozen=True)
class LeaderCandidate:
    player: Hashable
    sort_name: str
    games: int
    team_games: int
    # Totales del torneo por estadística (las de LEADER_STATS).
    totals: dict[str, int]


def leaders(
    candidates: Sequence[LeaderCandidate], stat: str, min_percent: int, limit: int = 5
) -> list[tuple[LeaderCandidate, float]]:
    """Los líderes de una estadística por promedio por partido, entre los que jugaron al
    menos `min_percent` de los partidos de su equipo (E6.5). Empatados: más total y
    después el orden alfabético."""
    eligible = [
        c
        for c in candidates
        if c.games > 0 and c.games >= min_games(c.team_games, min_percent)
    ]
    ranked = sorted(
        eligible,
        key=lambda c: (-c.totals[stat] / c.games, -c.totals[stat], c.sort_name),
    )
    return [(c, round(c.totals[stat] / c.games, 1)) for c in ranked[:limit]]
