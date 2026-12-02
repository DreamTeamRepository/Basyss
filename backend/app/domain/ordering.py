"""Orden de juego de las jugadas (E7.2, ADR 0009): período + reloj + una clave
fraccional, nunca la hora de carga.

Dentro del mismo período y el mismo instante del reloj, la clave ordena las jugadas y
deja insertar una olvidada entre dos existentes sin tocar las demás (append-only). Las
claves son cadenas de dígitos en base 62 que se comparan como texto: entre dos claves
siempre hay otra.
"""

DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
BASE = len(DIGITS)
MID = DIGITS[BASE // 2]


class OrderingError(ValueError):
    pass


def _valid(key: str) -> bool:
    return bool(key) and all(c in DIGITS for c in key) and key[-1] != DIGITS[0]


def key_between(before: str | None, after: str | None) -> str:
    """Una clave estrictamente entre `before` y `after` (None = sin límite)."""
    for key in (before, after):
        if key is not None and not _valid(key):
            raise OrderingError(f"Clave de orden inválida: {key!r}")
    if before is not None and after is not None and before >= after:
        raise OrderingError("La clave de antes tiene que ser menor que la de después")
    lo = before or ""
    hi = after
    result = ""
    i = 0
    while True:
        a = DIGITS.index(lo[i]) if i < len(lo) else 0
        b = DIGITS.index(hi[i]) if hi is not None and i < len(hi) else BASE
        if b - a > 1:
            # Hay lugar en este dígito: el del medio.
            return result + DIGITS[(a + b) // 2]
        # Sin lugar: se copia el dígito de abajo y se sigue con el siguiente; desde
        # acá el límite de arriba deja de importar si el de abajo quedó por debajo.
        result += DIGITS[a]
        if b - a == 1:
            hi = None
        i += 1


def play_order(period: int, clock_ms: int, key: str) -> tuple[int, int, str]:
    """Para ordenar: por período, después por reloj (cuenta para atrás: más tiempo
    restante es antes) y después por la clave."""
    return (period, -clock_ms, key)
