"""Reglamento de un torneo: el de FIBA salvo lo que el torneo cambia (ADR 0008).

El torneo guarda solo las diferencias con FIBA (los "cambios"); este módulo arma el
reglamento efectivo y valida los cambios. Es puro: no sabe de la base ni de HTTP.

Rangos: los que puede pedir una liga amateur o formativa sin que se rompa nada (cuartos
de 1 a 20 minutos, hasta 30 jugadores por alineación). El tope de la alineación por el
total del plantel se valida al armarla (etapa 6), no acá.
"""

from collections.abc import Mapping
from typing import Annotated, Any, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

# Cada regla con sus límites, para usarlos igual en el reglamento y en los cambios.
PeriodCount = Annotated[int, Field(ge=1, le=8)]
PeriodMinutes = Annotated[int, Field(ge=1, le=20)]
OvertimeMinutes = Annotated[int, Field(ge=1, le=10)]
FoulLimit = Annotated[int, Field(ge=1, le=10)]
Timeouts = Annotated[int, Field(ge=0, le=10)]
OvertimeTimeouts = Annotated[int, Field(ge=0, le=5)]
StandingPoints = Annotated[int, Field(ge=0, le=10)]
LineupPlayers = Annotated[int, Field(ge=1, le=30)]
Percent = Annotated[int, Field(ge=0, le=100)]
MarginMinutes = Annotated[int, Field(ge=0, le=120)]


class Ruleset(BaseModel):
    """El reglamento efectivo. Sin argumentos, es el de FIBA."""

    # En la API solo sale en respuestas: con todas las reglas, siempre presentes.
    model_config = ConfigDict(
        frozen=True, extra="forbid", json_schema_serialization_defaults_required=True
    )

    # --- Juego -------------------------------------------------------------------------
    period_count: PeriodCount = 4
    period_minutes: PeriodMinutes = 10
    overtime_minutes: OvertimeMinutes = 5
    # Faltas personales con las que un jugador queda fuera del partido.
    personal_foul_limit: FoulLimit = 5
    # Faltas de equipo por cuarto; desde la siguiente, el rival tira libres (bonus).
    team_foul_limit: FoulLimit = 4
    timeouts_first_half: Timeouts = 2
    timeouts_second_half: Timeouts = 3
    timeouts_per_overtime: OvertimeTimeouts = 1

    # --- Clasificación -----------------------------------------------------------------
    points_win: StandingPoints = 2
    # La derrota por default da lo mismo que cualquier derrota.
    points_loss: StandingPoints = 1
    points_forfeit: StandingPoints = 0

    # --- Jugadores ---------------------------------------------------------------------
    lineup_max_players: LineupPlayers = 12
    # Para entrar en los líderes, un jugador tiene que haber jugado al menos este
    # porcentaje de los partidos de su equipo en el torneo. No es una regla de juego de
    # FIBA: 50 % es el valor de BasquetApp, para que un jugador que fue a un solo partido
    # no encabece una estadística al final del torneo.
    leaders_min_games_percent: Percent = 50

    # --- Programación ------------------------------------------------------------------
    # Lo que se suma al tiempo de juego para estimar cuánto ocupa la cancha un partido
    # (entretiempo, minutos pedidos, reloj detenido y el cambio de cancha) en los avisos
    # de superposición. No es de FIBA: 45 es el valor de Basyss; una liga que programa un
    # partido por hora con cuartos de 8 minutos usa 25 o menos.
    schedule_margin_minutes: MarginMinutes = 45

    @model_validator(mode="after")
    def _points(self) -> Self:
        if self.points_win <= self.points_loss:
            raise ValueError(
                "Un partido ganado tiene que dar más puntos que uno perdido"
            )
        if self.points_forfeit > self.points_loss:
            raise ValueError(
                "Perder por W.O. no puede dar más puntos que perder jugando"
            )
        return self


class RulesetOverrides(BaseModel):
    """Los cambios de un torneo sobre FIBA. Una regla en null es la de FIBA."""

    model_config = ConfigDict(extra="forbid")

    period_count: PeriodCount | None = None
    period_minutes: PeriodMinutes | None = None
    overtime_minutes: OvertimeMinutes | None = None
    personal_foul_limit: FoulLimit | None = None
    team_foul_limit: FoulLimit | None = None
    timeouts_first_half: Timeouts | None = None
    timeouts_second_half: Timeouts | None = None
    timeouts_per_overtime: OvertimeTimeouts | None = None
    points_win: StandingPoints | None = None
    points_loss: StandingPoints | None = None
    points_forfeit: StandingPoints | None = None
    lineup_max_players: LineupPlayers | None = None
    leaders_min_games_percent: Percent | None = None
    schedule_margin_minutes: MarginMinutes | None = None


FIBA_RULESET = Ruleset()

# Cómo se llama cada regla en los mensajes de error.
RULE_LABELS: dict[str, str] = {
    "period_count": "Cuartos",
    "period_minutes": "Minutos por cuarto",
    "overtime_minutes": "Minutos del suplementario",
    "personal_foul_limit": "Faltas personales para quedar fuera",
    "team_foul_limit": "Faltas de equipo antes del bonus",
    "timeouts_first_half": "Tiempos muertos del primer tiempo",
    "timeouts_second_half": "Tiempos muertos del segundo tiempo",
    "timeouts_per_overtime": "Tiempos muertos por suplementario",
    "points_win": "Puntos por partido ganado",
    "points_loss": "Puntos por partido perdido",
    "points_forfeit": "Puntos por W.O.",
    "lineup_max_players": "Jugadores por alineación",
    "leaders_min_games_percent": "Mínimo de partidos para los líderes",
    "schedule_margin_minutes": "Margen entre partidos",
}


class InvalidRulesetError(ValueError):
    """Un cambio que no vale: una regla que no existe, un valor fuera de rango o puntos
    incoherentes."""


def limits(name: str) -> tuple[int, int]:
    """El mínimo y el máximo que admite una regla."""
    low = high = 0
    for constraint in Ruleset.model_fields[name].metadata:
        low = getattr(constraint, "ge", low)
        high = getattr(constraint, "le", high)
    return low, high


def _message(error: ValidationError) -> str:
    first = error.errors()[0]
    name = ".".join(str(part) for part in first["loc"])
    if first["type"] == "value_error":
        return str(first.get("ctx", {}).get("error", first["msg"]))
    if first["type"] == "extra_forbidden":
        return f"El reglamento no tiene una regla {name}"
    label = RULE_LABELS.get(name, name)
    if first["type"] in ("greater_than_equal", "less_than_equal"):
        low, high = limits(name)
        return f"{label}: tiene que ser un número de {low} a {high}"
    return f"{label}: tiene que ser un número entero"


def effective_ruleset(overrides: Mapping[str, Any] | None = None) -> Ruleset:
    """FIBA con los cambios del torneo (InvalidRulesetError, con el motivo en español,
    si alguno no vale)."""
    try:
        return Ruleset.model_validate(dict(overrides or {}))
    except ValidationError as error:
        raise InvalidRulesetError(_message(error)) from error


def overrides_of(ruleset: Ruleset) -> dict[str, int]:
    """Lo que el reglamento cambia de FIBA: lo único que se guarda del torneo."""
    return {
        name: value
        for name, value in ruleset.model_dump().items()
        if value != getattr(FIBA_RULESET, name)
    }


def apply_overrides(
    current: Mapping[str, Any], changes: Mapping[str, int | None]
) -> dict[str, int]:
    """Los cambios que quedan después de editar el reglamento.

    Una regla en null vuelve a la de FIBA, y una con el mismo valor que FIBA también
    (deja de figurar como cambio). Las que no se mandan quedan como estaban. Valida el
    reglamento que resulta, no solo lo que se manda.
    """
    merged = {
        **current,
        **{name: value for name, value in changes.items() if value is not None},
    }
    for name, value in changes.items():
        if value is None:
            merged.pop(name, None)
    return overrides_of(effective_ruleset(merged))
