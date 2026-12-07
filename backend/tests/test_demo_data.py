"""Lo que inventa la semilla de demo (`app/demo/`): escudos y logos PNG y partidos jugada
a jugada. La semilla entera, por la API, se prueba en `test_seed_demo.py`."""

import random
import struct
import zlib

import pytest

from app.demo import images
from app.demo.leagues import LEAGUES, NAMES
from app.demo.plays import simulate_game


def size(png: bytes) -> tuple[int, int]:
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    width, height = struct.unpack(">II", png[16:24])
    return width, height


def test_crest_and_logo_are_pngs() -> None:
    crest = images.crest("RN19", "#F77F00", "#1F2937")
    assert size(crest) == (192, 192)
    # La imagen se puede leer: 192 filas de un byte de filtro y 192 pixeles RGBA.
    idat = crest.index(b"IDAT")
    length = struct.unpack(">I", crest[idat - 4 : idat])[0]
    assert len(zlib.decompress(crest[idat + 4 : idat + 4 + length])) == 192 * (
        1 + 192 * 4
    )
    assert size(images.logo("Heladería Polo Sur", "#0284C7")) == (360, 120)
    # Sin letras que dibujar (tildes y signos se limpian), un signo de pregunta.
    assert images.crest("—", "#000000", "#FFFFFF") != crest


def test_invented_names_are_unique_and_leagues_share_people() -> None:
    assert len(set(NAMES)) == len(NAMES)
    for league in LEAGUES:
        assert sum(league.shared_per_team) == len(league.shared)
        own = league.players_per_team * len(league.teams) - len(league.shared)
        assert len(league.shared) / (own + len(league.shared)) >= 0.2


@pytest.mark.parametrize("players", [5, 8])
def test_simulated_games_never_tie_and_link_earlier_plays(players: int) -> None:
    for seed in range(30):
        rng = random.Random(seed)
        home = [f"h{n}" for n in range(players)]
        away = [f"a{n}" for n in range(players)]
        plays = simulate_game(rng, home, away, period_minutes=4)
        kinds = [p["kind"] for p in plays]
        assert kinds.count("period_start") == kinds.count("period_end") == 4
        assert kinds.count("starters") == 2
        seen: set[str] = set()
        score = {"home": 0, "away": 0}
        for play in plays:
            if "linked_play_id" in play:
                assert play["linked_play_id"] in seen
            seen.add(play["id"])
            if play.get("made"):
                score[play["side"]] += play.get("points", 1)
            if play["kind"] == "substitution":
                assert players > 5
        assert score["home"] != score["away"]
        # El reloj cuenta para atrás dentro de cada período.
        for period in range(1, 5):
            clocks = [p["clock_ms"] for p in plays if p["period"] == period]
            assert clocks == sorted(clocks, reverse=True)
