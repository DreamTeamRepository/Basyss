"""Cómo se arma el link propio (E13.2): siempre válido, idempotente y sin colisiones."""

from hypothesis import given
from hypothesis import strategies as st

from app.domain.profile_link import (
    FALLBACK,
    base_link,
    choose,
    fits,
    is_valid,
    slugify,
)

names = st.text(max_size=120)


def test_examples() -> None:
    assert base_link("José María", "Ñañez") == "jose-maria-nanez"
    assert base_link("  Diego ", "Bergese") == "diego-bergese"
    assert base_link("Diego", "Bergese", demo=True) == "diego-bergese-demo"
    assert base_link("Ana-Lía", "O'Connor   Müller") == "ana-lia-o-connor-muller"
    assert base_link("???", "!!!") == FALLBACK
    assert slugify("--a--b--") == "a-b"


@given(names, names, st.booleans())
def test_always_valid(first: str, last: str, demo: bool) -> None:
    link = base_link(first, last, demo)
    assert is_valid(link)
    assert len(link) <= 100
    if demo:
        assert link.endswith("-demo")
        assert link.removesuffix("-demo") == base_link(first, last)


@given(names)
def test_idempotent(text: str) -> None:
    once = slugify(text)
    assert slugify(once) == once
    assert once == "" or is_valid(once)


@given(st.lists(st.tuples(names, names), max_size=30))
def test_no_collisions(people: list[tuple[str, str]]) -> None:
    """Asignados uno detrás del otro, cada uno sale de su nombre y no se repite."""
    taken: set[str] = set()
    for first, last in people:
        base = base_link(first, last)
        link = choose(base, taken.__contains__)
        assert link not in taken
        assert fits(base, link)
        taken.add(link)
    assert len(taken) == len(people)


def test_fits() -> None:
    assert fits("juan-perez", "juan-perez")
    assert fits("juan-perez", "juan-perez-2")
    assert fits("juan-perez", "juan-perez-13")
    assert not fits("juan-perez", "juan-perez-1")
    assert not fits("juan-perez", "juan-perez-02")
    assert not fits("juan-perez", "juan-perez-demo")
    assert not fits("juan-perez", "juan-perez2")
    assert not fits("juan-perez", "juan")
