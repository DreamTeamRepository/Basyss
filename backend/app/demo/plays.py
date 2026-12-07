"""Un partido inventado jugada a jugada, para la semilla de demo.

Arma, con un generador al azar, las jugadas que cargaría la mesa (las mismas que manda
la pantalla de carga, ADR 0009): el inicio y el final de cada período, los titulares,
los cambios y cada posesión (tiros con su posición, asistencias, tapas, rebotes,
pérdidas y robos, faltas con sus libres). El servidor las valida y arma la planilla
como con cualquier partido cargado jugada a jugada. Es pura: no sabe de la base.
"""

import math
import random
import uuid
from typing import Any

HOME, AWAY = "home", "away"
# Hasta cuántas faltas se le cobran a un jugador (nunca llega a quedar fuera).
MAX_FOULS = 4


def other(side: str) -> str:
    return AWAY if side == HOME else HOME


def shot_spot(rng: random.Random, three: bool) -> tuple[float, float]:
    """Dónde fue el tiro (0 a 1 en el ancho y el largo de la media cancha, con el aro
    arriba al medio, como el mapa de tiros)."""
    angle = rng.uniform(0.12, 0.88) * math.pi
    distance = rng.uniform(0.47, 0.52) if three else rng.uniform(0.03, 0.38)
    x = 0.5 + distance * math.cos(angle)
    y = 0.106 + distance * math.sin(angle) * 100 / 94
    return round(min(max(x, 0.02), 0.98), 3), round(min(max(y, 0.02), 0.98), 3)


def simulate_game(
    rng: random.Random,
    home: list[str],
    away: list[str],
    *,
    periods: int = 4,
    period_minutes: int = 10,
) -> list[dict[str, Any]]:
    """Las jugadas de un partido entre `home` y `away` (los ids de las entradas del
    plantel de cada alineación; los cinco primeros son los titulares). Nunca termina
    empatado."""
    plays: list[dict[str, Any]] = []
    court = {HOME: list(home[:5]), AWAY: list(away[:5])}
    bench = {HOME: list(home[5:]), AWAY: list(away[5:])}
    fouls: dict[str, int] = {}
    score = {HOME: 0, AWAY: 0}
    period = 1
    clock = 0

    def add(kind: str, side: str | None = None, **fields: Any) -> dict[str, Any]:
        play = {
            "id": str(uuid.uuid7()),
            "kind": kind,
            "period": period,
            "clock_ms": clock,
            **({"side": side} if side else {}),
            **fields,
        }
        plays.append(play)
        return play

    def pick(side: str, besides: str | None = None) -> str:
        return rng.choice([p for p in court[side] if p != besides])

    def substitution(side: str) -> None:
        if not bench[side]:
            return
        out, entering = rng.choice(court[side]), rng.choice(bench[side])
        add("substitution", side, roster_entry_id=out, player_in_id=entering)
        court[side][court[side].index(out)] = entering
        bench[side][bench[side].index(entering)] = out

    def rebound(side: str, shot: dict[str, Any]) -> bool:
        """El rebote del tiro errado; si es ofensivo, la posesión sigue."""
        offensive = rng.random() < 0.28
        team = side if offensive else other(side)
        add(
            "rebound",
            team,
            roster_entry_id=pick(team),
            rebound="offensive" if offensive else "defensive",
            linked_play_id=shot["id"],
        )
        return offensive

    def possession(side: str) -> None:
        rival = other(side)
        for _ in range(3):  # con rebotes ofensivos, hasta tres intentos
            roll = rng.random()
            shooter = pick(side)
            defender = pick(rival)
            if roll < 0.13:
                turnover = add("turnover", side, roster_entry_id=shooter)
                if rng.random() < 0.5:
                    add(
                        "steal",
                        rival,
                        roster_entry_id=defender,
                        linked_play_id=turnover["id"],
                    )
                return
            if roll < 0.24 and fouls.get(defender, 0) < MAX_FOULS:
                fouls[defender] = fouls.get(defender, 0) + 1
                foul = add(
                    "foul",
                    rival,
                    roster_entry_id=defender,
                    foul="personal",
                    foul_on="player",
                )
                add(
                    "foul_drawn",
                    side,
                    roster_entry_id=shooter,
                    linked_play_id=foul["id"],
                )
                last: dict[str, Any] = {}
                for n in (1, 2):
                    made = rng.random() < 0.66
                    score[side] += made
                    last = add(
                        "free_throw",
                        side,
                        roster_entry_id=shooter,
                        made=made,
                        free_throw_number=n,
                        free_throw_of=2,
                        linked_play_id=foul["id"],
                    )
                if not last["made"] and not rebound(side, last):
                    return
                if last["made"]:
                    return
                continue
            three = rng.random() < 0.3
            made = rng.random() < (0.33 if three else 0.47)
            x, y = shot_spot(rng, three)
            shot = add(
                "shot",
                side,
                roster_entry_id=shooter,
                points=3 if three else 2,
                made=made,
                x=x,
                y=y,
            )
            if made:
                score[side] += 3 if three else 2
                if rng.random() < 0.55:
                    add(
                        "assist",
                        side,
                        roster_entry_id=pick(side, besides=shooter),
                        linked_play_id=shot["id"],
                    )
                return
            if not three and rng.random() < 0.08:
                add("block", rival, roster_entry_id=defender, linked_play_id=shot["id"])
            if not rebound(side, shot):
                return

    offense = rng.choice((HOME, AWAY))
    for period in range(1, periods + 1):
        clock = period_minutes * 60_000
        add("period_start")
        if period == 1:
            for side in (HOME, AWAY):
                add("starters", side, starters=list(court[side]))
        else:
            for side in (HOME, AWAY):
                substitution(side)
                substitution(side)
        possessions = 0
        while True:
            clock -= rng.randint(12, 26) * 1000
            if clock <= 2_000:
                break
            possession(offense)
            offense = other(offense)
            possessions += 1
            if possessions % 6 == 0:
                substitution(rng.choice((HOME, AWAY)))
        if period == periods and score[HOME] == score[AWAY]:
            clock = 1_000
            winner = rng.choice((HOME, AWAY))
            score[winner] += 2
            x, y = shot_spot(rng, False)
            add(
                "shot",
                winner,
                roster_entry_id=pick(winner),
                points=2,
                made=True,
                x=x,
                y=y,
            )
        clock = 0
        add("period_end")
    return plays
