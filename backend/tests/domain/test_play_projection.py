"""Proyecciones desde las jugadas (E7.4): un caso armado a mano y propiedades."""

import uuid

from hypothesis import given
from hypothesis import strategies as st

from app.domain.play_projection import TimedPlay, project
from app.domain.plays import FoulOn, FoulType, PlayFacts, PlayKind, ReboundType, Side

H, V = Side.HOME, Side.AWAY
home = [uuid.uuid4() for _ in range(7)]
away = [uuid.uuid4() for _ in range(7)]


def tp(
    clock: int,
    kind: PlayKind,
    side: Side | None = None,
    player: uuid.UUID | None = None,
    *,
    linked: uuid.UUID | None = None,
    period: int = 1,
    **kw: object,
) -> TimedPlay:
    facts = PlayFacts(id=uuid.uuid4(), kind=kind, side=side, player=player, **kw)  # type: ignore[arg-type]
    return TimedPlay(facts, period, clock, linked)


def start(side: Side, players: list[uuid.UUID], clock: int = 600_000) -> TimedPlay:
    return tp(clock, PlayKind.STARTERS, side, starters=tuple(players[:5]))


def test_hand_made_quarter() -> None:
    foul = tp(
        420_000,
        PlayKind.FOUL,
        V,
        away[1],
        foul=FoulType.PERSONAL,
        foul_on=FoulOn.PLAYER,
    )
    plays = [
        tp(600_000, PlayKind.PERIOD_START),
        start(H, home),
        start(V, away),
        tp(540_000, PlayKind.SHOT, H, home[0], points=2, made=True),
        tp(540_000, PlayKind.ASSIST, H, home[1]),
        tp(480_000, PlayKind.SHOT, V, away[0], points=3, made=False),
        tp(480_000, PlayKind.REBOUND, H, home[2], rebound=ReboundType.DEFENSIVE),
        foul,
        # El cambio entra antes de los libres: el libre cuenta para el quinteto de la falta.
        tp(420_000, PlayKind.SUBSTITUTION, H, home[4], player_in=home[5]),
        tp(
            420_000,
            PlayKind.FREE_THROW,
            H,
            home[0],
            made=True,
            free_throw=(1, 2),
            linked=foul.facts.id,
        ),
        tp(
            420_000,
            PlayKind.FREE_THROW,
            H,
            home[0],
            made=False,
            free_throw=(2, 2),
            linked=foul.facts.id,
        ),
        tp(400_000, PlayKind.TURNOVER, V, away[3]),
        tp(0, PlayKind.PERIOD_END),
    ]
    p = project(plays)
    assert p.warnings == []
    h1, h5, h6 = p.players[home[0]], p.players[home[4]], p.players[home[5]]
    assert (h1.played_ms, h5.played_ms, h6.played_ms) == (600_000, 180_000, 420_000)
    assert (h1.points, h1.two_made, h1.free_attempted) == (3, 1, 2)
    assert (h5.plus_minus, h6.plus_minus) == (3, 0)
    assert p.players[away[0]].plus_minus == -3
    assert (
        p.players[home[1]].assists == 1 and p.players[home[2]].defensive_rebounds == 1
    )
    assert p.players[away[1]].fouls == 1 and p.players[away[3]].turnovers == 1
    assert p.teams[H].points == 3 and p.teams[V].points == 0
    assert p.teams[H].possessions == 1 + 0.44 * 2
    assert p.teams[V].possessions == 2 and p.teams[V].efficiency == 0
    first, second = [lu for lu in p.lineups if lu.side == H][::-1]
    assert (first.played_ms, first.plus_minus) == (180_000, 3)
    assert (second.played_ms, second.plus_minus) == (420_000, 0)


def test_missing_starters_are_flagged() -> None:
    p = project(
        [
            tp(600_000, PlayKind.PERIOD_START),
            start(H, home),
            tp(500_000, PlayKind.TIMEOUT, V),
        ]
    )
    assert p.warnings == [
        "Período 1: visitante no tiene cinco en cancha mientras corre el reloj"
    ]


@given(
    st.lists(
        st.tuples(
            st.integers(min_value=0, max_value=30_000),
            st.sampled_from([H, V]),
            st.sampled_from(["two", "three", "miss", "sub"]),
            st.integers(min_value=0, max_value=6),
        ),
        max_size=40,
    )
)
def test_minutes_and_plus_minus_add_up(
    events: list[tuple[int, Side, str, int]],
) -> None:
    """Con cinco siempre en cancha: los minutos de cada equipo suman cinco veces el
    tiempo jugado, y el +/- de sus jugadores, cinco veces la diferencia."""
    clock = 600_000
    on = {H: list(home[:5]), V: list(away[:5])}
    bench = {H: list(home[5:]), V: list(away[5:])}
    plays = [tp(clock, PlayKind.PERIOD_START), start(H, home), start(V, away)]
    for elapsed, side, what, n in events:
        clock = max(0, clock - elapsed)
        if what == "sub":
            out, inn = on[side][n % 5], bench[side][n % 2]
            on[side][n % 5], bench[side][n % 2] = inn, out
            plays.append(tp(clock, PlayKind.SUBSTITUTION, side, out, player_in=inn))
        else:
            shooter = on[side][n % 5]
            value = 3 if what == "three" else 2
            plays.append(
                tp(
                    clock,
                    PlayKind.SHOT,
                    side,
                    shooter,
                    points=value,
                    made=what != "miss",
                )
            )
    plays.append(tp(0, PlayKind.PERIOD_END))
    p = project(plays)
    assert p.warnings == []
    for roster in (home, away):
        assert (
            sum(p.players[x].played_ms for x in roster if x in p.players) == 5 * 600_000
        )
    diff = p.teams[H].points - p.teams[V].points
    assert sum(p.players[x].plus_minus for x in home if x in p.players) == 5 * diff
    assert sum(lu.played_ms for lu in p.lineups if lu.side == H) == 600_000
