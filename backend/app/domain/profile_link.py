"""Link propio (E13.2): cómo se arma `/j/<nombre-apellido>` del perfil de carrera.

Es pura: no sabe de la base ni de HTTP (la asignación está en
`app/services/profile_links.py`).

Reglas:
- El nombre y el apellido, sin tildes, con la ñ como n, en minúsculas, solo letras,
  números y guiones (sin guiones repetidos ni en los bordes): "José Ñañez" →
  `jose-nanez`. Un nombre sin ninguna letra ni número usable queda `jugador`.
- Las personas que solo jugaron en organizaciones de demo llevan `-demo` al final
  (`diego-bergese-demo`), para que la demo nunca le quite el link a una persona real.
- Si el link ya es de otra persona (o lo fue: los viejos redirigen y nunca se
  reasignan), se suma `-2`, `-3`… en el orden en que se crean.
"""

import re
import unicodedata
from collections.abc import Callable, Iterator

DEMO_SUFFIX = "demo"
FALLBACK = "jugador"
# Largo máximo de la base (sin el número): un link para la bio de Instagram.
MAX_BASE = 80
LINK_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def slugify(text: str) -> str:
    """El texto como parte de un link: sin tildes, ñ → n, minúsculas, [a-z0-9] y guiones
    simples. Vacío si no queda nada."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    ascii_only = "".join(c for c in decomposed if not unicodedata.combining(c))
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_only).strip("-")
    if len(slug) > MAX_BASE:
        slug = slug[:MAX_BASE].rstrip("-")
    return slug


def base_link(first_name: str, last_name: str, demo: bool = False) -> str:
    """El link sin número de una persona."""
    base = slugify(f"{first_name} {last_name}") or FALLBACK
    return f"{base}-{DEMO_SUFFIX}" if demo else base


def candidates(base: str) -> Iterator[str]:
    """`base`, `base-2`, `base-3`…"""
    yield base
    number = 2
    while True:
        yield f"{base}-{number}"
        number += 1


def fits(base: str, link: str) -> bool:
    """Si `link` es uno de los que salen de `base` (`base` o `base-N`, con N ≥ 2): una
    persona que ya lo tiene lo conserva."""
    if link == base:
        return True
    prefix = f"{base}-"
    if not link.startswith(prefix):
        return False
    number = link[len(prefix) :]
    return number.isdigit() and not number.startswith("0") and int(number) >= 2


def choose(base: str, taken: Callable[[str], bool]) -> str:
    """El primer link libre que sale de `base`."""
    return next(link for link in candidates(base) if not taken(link))


def is_valid(link: str) -> bool:
    return LINK_PATTERN.fullmatch(link) is not None
