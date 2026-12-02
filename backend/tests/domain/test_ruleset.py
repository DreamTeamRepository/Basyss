"""Reglamento efectivo de un torneo: FIBA más sus cambios (ADR 0008)."""

import pytest

from app.domain.ruleset import (
    FIBA_RULESET,
    RULE_LABELS,
    InvalidRulesetError,
    Ruleset,
    RulesetOverrides,
    apply_overrides,
    effective_ruleset,
    limits,
    overrides_of,
)


def test_without_changes_it_is_fiba() -> None:
    ruleset = effective_ruleset({})
    assert ruleset == FIBA_RULESET
    assert effective_ruleset() == FIBA_RULESET
    assert effective_ruleset(None) == FIBA_RULESET


def test_fiba_values() -> None:
    assert FIBA_RULESET.model_dump() == {
        "period_count": 4,
        "period_minutes": 10,
        "overtime_minutes": 5,
        "personal_foul_limit": 5,
        "team_foul_limit": 4,
        "timeouts_first_half": 2,
        "timeouts_second_half": 3,
        "timeouts_per_overtime": 1,
        "points_win": 2,
        "points_loss": 1,
        "points_forfeit": 0,
        "lineup_max_players": 12,
        "leaders_min_games_percent": 50,
        "schedule_margin_minutes": 45,
    }


def test_changes_replace_only_their_rules() -> None:
    ruleset = effective_ruleset({"period_minutes": 8, "lineup_max_players": 15})
    assert ruleset.period_minutes == 8
    assert ruleset.lineup_max_players == 15
    assert ruleset.model_dump() == {
        **FIBA_RULESET.model_dump(),
        "period_minutes": 8,
        "lineup_max_players": 15,
    }


def test_overrides_of_keeps_only_the_differences() -> None:
    assert overrides_of(FIBA_RULESET) == {}
    ruleset = effective_ruleset({"period_minutes": 8, "points_win": 2})
    assert overrides_of(ruleset) == {"period_minutes": 8}


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"quarters": 4}, "El reglamento no tiene una regla quarters"),
        (
            {"period_minutes": 0},
            "Minutos por cuarto: tiene que ser un número de 1 a 20",
        ),
        (
            {"period_minutes": 21},
            "Minutos por cuarto: tiene que ser un número de 1 a 20",
        ),
        ({"period_count": 9}, "Cuartos: tiene que ser un número de 1 a 8"),
        ({"timeouts_first_half": -1}, None),
        ({"timeouts_per_overtime": 6}, None),
        ({"personal_foul_limit": 0}, None),
        (
            {"lineup_max_players": 0},
            "Jugadores por alineación: tiene que ser un número de 1 a 30",
        ),
        ({"lineup_max_players": 31}, None),
        ({"leaders_min_games_percent": 101}, None),
        (
            {"schedule_margin_minutes": 121},
            "Margen entre partidos: tiene que ser un número de 0 a 120",
        ),
        ({"points_win": 11}, None),
        (
            {"period_minutes": "diez"},
            "Minutos por cuarto: tiene que ser un número entero",
        ),
        ({"period_minutes": 8.5}, None),
        (
            {"points_win": 1},
            "Un partido ganado tiene que dar más puntos que uno perdido",
        ),
        (
            {"points_loss": 0, "points_forfeit": 1},
            "Perder por W.O. no puede dar más puntos que perder jugando",
        ),
    ],
)
def test_invalid_changes(overrides: dict[str, object], message: str | None) -> None:
    with pytest.raises(InvalidRulesetError) as error:
        effective_ruleset(overrides)
    if message:
        assert str(error.value) == message


@pytest.mark.parametrize(
    "overrides",
    [
        {"lineup_max_players": 1},
        {"lineup_max_players": 30},
        {"period_count": 2, "period_minutes": 20},
        {"points_win": 3, "points_loss": 0},
        {"points_win": 3, "points_forfeit": 1},
        {"timeouts_first_half": 0, "timeouts_second_half": 0},
        {"leaders_min_games_percent": 0},
        {"schedule_margin_minutes": 25},
    ],
)
def test_valid_changes(overrides: dict[str, int]) -> None:
    ruleset = effective_ruleset(overrides)
    assert overrides_of(ruleset) == overrides


def test_apply_overrides_merges_with_the_current_changes() -> None:
    current = {"period_minutes": 8}
    assert apply_overrides(current, {"lineup_max_players": 15}) == {
        "period_minutes": 8,
        "lineup_max_players": 15,
    }
    # No toca lo que recibe.
    assert current == {"period_minutes": 8}


def test_apply_overrides_back_to_fiba() -> None:
    current = {"period_minutes": 8, "lineup_max_players": 15}
    # En null o con el valor de FIBA, la regla deja de ser un cambio.
    assert apply_overrides(current, {"period_minutes": None}) == {
        "lineup_max_players": 15
    }
    assert apply_overrides(current, {"lineup_max_players": 12}) == {"period_minutes": 8}
    assert apply_overrides({}, {"period_minutes": None}) == {}


def test_apply_overrides_checks_the_result() -> None:
    """Los puntos se validan con lo que queda, no solo con lo que se manda."""
    current = {"points_win": 3, "points_loss": 2}
    with pytest.raises(InvalidRulesetError):
        apply_overrides(current, {"points_win": None})
    assert apply_overrides(current, {"points_loss": None}) == {"points_win": 3}


def test_overrides_model_has_every_rule() -> None:
    assert list(RulesetOverrides.model_fields) == list(Ruleset.model_fields)
    assert list(RULE_LABELS) == list(Ruleset.model_fields)


def test_limits() -> None:
    assert limits("lineup_max_players") == (1, 30)
    assert limits("timeouts_first_half") == (0, 10)
    for name in Ruleset.model_fields:
        low, high = limits(name)
        assert low <= getattr(FIBA_RULESET, name) <= high
