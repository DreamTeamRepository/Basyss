"""Organizaciones de demo (E11.1): nunca se mezclan con las reales."""

from app.domain.demo import without_demo_mix


def demo(item: tuple[str, bool]) -> bool:
    return item[1]


def test_real_organizations_leave_demo_out() -> None:
    items = [("liga real", False), ("demo", True), ("otra real", False)]
    assert without_demo_mix(items, demo) == [("liga real", False), ("otra real", False)]


def test_only_demo_organizations_count_among_themselves() -> None:
    items = [("demo a", True), ("demo b", True)]
    assert without_demo_mix(items, demo) == items


def test_nothing() -> None:
    assert without_demo_mix([], demo) == []
