"""Proyecciones de un partido cargado jugada a jugada (E7.4, ADR 0009).

Una función pura: recibe las jugadas que cuentan (sin las anuladas ni reemplazadas), en
orden de juego, y devuelve la planilla de cada jugador con sus minutos y su +/-, los
quintetos con sus minutos y su +/-, y las posesiones (Oliver) y la eficiencia de cada
equipo. Reconstruir es volver a llamarla: siempre da lo mismo.

- Minutos y +/- por tramos con un quinteto fijo: el reloj que corre entre dos jugadas se
  suma a los que estaban en cancha.
- Los libres cuentan para el +/- del quinteto que estaba en cancha cuando se cometió la
  falta a la que están vinculados.
- Posesiones = intentos de campo - rebotes ofensivos + pérdidas + 0,44 x libres
  intentados; eficiencia = puntos cada 100 posesiones.
- Lo que no cierra (un equipo sin cinco en cancha mientras corre el reloj) se marca;
  nunca se corrige solo.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field

from app.domain.plays import FoulOn, PlayFacts, PlayKind, ReboundType, Side, points

VERSION = 1

# Duración del período cuando la jugada de inicio no la dice (FIBA: 10 y 5 minutos).
REGULAR_MS = 10 * 60 * 1000
OVERTIME_MS = 5 * 60 * 1000


@dataclass(frozen=True)
class TimedPlay:
    facts: PlayFacts
    period: int
    clock_ms: int
    linked_id: uuid.UUID | None = None


@dataclass
class PlayerLine:
    two_made: int = 0
    two_attempted: int = 0
    three_made: int = 0
    three_attempted: int = 0
    free_made: int = 0
    free_attempted: int = 0
    offensive_rebounds: int = 0
    defensive_rebounds: int = 0
    assists: int = 0
    steals: int = 0
    turnovers: int = 0
    blocks: int = 0
    fouls: int = 0
    fouls_drawn: int = 0
    played_ms: int = 0
    plus_minus: int = 0

    @property
    def points(self) -> int:
        return 2 * self.two_made + 3 * self.three_made + self.free_made


@dataclass
class LineupLine:
    side: Side
    players: frozenset[uuid.UUID]
    played_ms: int = 0
    points_for: int = 0
    points_against: int = 0

    @property
    def plus_minus(self) -> int:
        return self.points_for - self.points_against


@dataclass
class TeamTotals:
    points: int = 0
    field_attempts: int = 0
    offensive_rebounds: int = 0
    team_turnovers: int = 0
    free_attempts: int = 0

    @property
    def possessions(self) -> float:
        return (
            self.field_attempts
            - self.offensive_rebounds
            + self.team_turnovers
            + 0.44 * self.free_attempts
        )

    @property
    def efficiency(self) -> float | None:
        possessions = self.possessions
        return round(100 * self.points / possessions, 1) if possessions > 0 else None


@dataclass
class Projection:
    version: int = VERSION
    players: dict[uuid.UUID, PlayerLine] = field(default_factory=dict)
    player_side: dict[uuid.UUID, Side] = field(default_factory=dict)
    lineups: list[LineupLine] = field(default_factory=list)
    teams: dict[Side, TeamTotals] = field(
        default_factory=lambda: {Side.HOME: TeamTotals(), Side.AWAY: TeamTotals()}
    )
    warnings: list[str] = field(default_factory=list)


def _other(side: Side) -> Side:
    return Side.AWAY if side == Side.HOME else Side.HOME


def project(plays: list[TimedPlay]) -> Projection:
    out = Projection()
    on_court: dict[Side, set[uuid.UUID]] = {Side.HOME: set(), Side.AWAY: set()}
    lineups: dict[tuple[Side, frozenset[uuid.UUID]], LineupLine] = {}
    at_foul: dict[uuid.UUID, dict[Side, frozenset[uuid.UUID]]] = {}
    warned: set[tuple[int, Side]] = set()
    period = 0
    clock: int | None = None
    lines: defaultdict[uuid.UUID, PlayerLine] = defaultdict(PlayerLine)

    def lineup(side: Side, players: frozenset[uuid.UUID]) -> LineupLine:
        key = (side, players)
        if key not in lineups:
            lineups[key] = LineupLine(side, players)
        return lineups[key]

    def run_clock(to: int) -> None:
        nonlocal clock
        if clock is not None and to < clock:
            elapsed = clock - to
            for side, players in on_court.items():
                if len(players) != 5 and (period, side) not in warned:
                    warned.add((period, side))
                    out.warnings.append(
                        f"Período {period}: {'local' if side == Side.HOME else 'visitante'} "
                        f"no tiene cinco en cancha mientras corre el reloj"
                    )
                for p in players:
                    lines[p].played_ms += elapsed
                if players:
                    lineup(side, frozenset(players)).played_ms += elapsed
        clock = to

    def score(side: Side, pts: int, court: dict[Side, frozenset[uuid.UUID]]) -> None:
        out.teams[side].points += pts
        for p in court[side]:
            lines[p].plus_minus += pts
        for p in court[_other(side)]:
            lines[p].plus_minus -= pts
        if court[side]:
            lineup(side, court[side]).points_for += pts
        if court[_other(side)]:
            lineup(_other(side), court[_other(side)]).points_against += pts

    for tp in plays:
        f = tp.facts
        if tp.period != period:
            period, clock = tp.period, None
        if f.kind == PlayKind.PERIOD_START:
            clock = tp.clock_ms or (REGULAR_MS if period <= 4 else OVERTIME_MS)
            continue
        run_clock(tp.clock_ms)
        court = {s: frozenset(ps) for s, ps in on_court.items()}
        side = f.side
        player = f.player
        if side is not None and player is not None:
            out.player_side[player] = side
        if f.kind == PlayKind.STARTERS and side is not None:
            on_court[side] = set(f.starters)
            for p in f.starters:
                out.player_side[p] = side
                lines[p]  # noqa: B018 - que aparezca en la planilla aunque no haga nada
        elif f.kind == PlayKind.SUBSTITUTION and side is not None and player:
            on_court[side].discard(player)
            if f.player_in is not None:
                on_court[side].add(f.player_in)
                out.player_side[f.player_in] = side
                lines[f.player_in]  # noqa: B018
        elif f.kind == PlayKind.SHOT and side is not None and player:
            line = lines[player]
            if f.points == 3:
                line.three_attempted += 1
                line.three_made += int(bool(f.made))
            else:
                line.two_attempted += 1
                line.two_made += int(bool(f.made))
            out.teams[side].field_attempts += 1
            if f.made:
                score(side, points(f), court)
        elif f.kind == PlayKind.FREE_THROW and side is not None and player:
            lines[player].free_attempted += 1
            out.teams[side].free_attempts += 1
            if f.made:
                lines[player].free_made += 1
                foul_court = at_foul.get(tp.linked_id) if tp.linked_id else None
                score(side, 1, foul_court or court)
        elif f.kind == PlayKind.REBOUND and side is not None:
            offensive = f.rebound == ReboundType.OFFENSIVE
            if offensive:
                out.teams[side].offensive_rebounds += 1
            if player:
                if offensive:
                    lines[player].offensive_rebounds += 1
                else:
                    lines[player].defensive_rebounds += 1
        elif f.kind == PlayKind.TURNOVER and side is not None:
            out.teams[side].team_turnovers += 1
            if player:
                lines[player].turnovers += 1
        elif f.kind == PlayKind.FOUL:
            at_foul[f.id] = court
            if player and f.foul_on == FoulOn.PLAYER:
                lines[player].fouls += 1
        elif player and f.kind in (
            PlayKind.ASSIST,
            PlayKind.STEAL,
            PlayKind.BLOCK,
            PlayKind.FOUL_DRAWN,
        ):
            attr = {
                PlayKind.ASSIST: "assists",
                PlayKind.STEAL: "steals",
                PlayKind.BLOCK: "blocks",
                PlayKind.FOUL_DRAWN: "fouls_drawn",
            }[f.kind]
            setattr(lines[player], attr, getattr(lines[player], attr) + 1)

    out.players = dict(lines)
    out.lineups = sorted(
        lineups.values(), key=lambda lu: (lu.side.value, -lu.played_ms)
    )
    return out
