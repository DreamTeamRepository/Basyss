"""Los datos inventados de la demo: nombres de personas, las dos organizaciones de demo
que se suman a la Asociación de Ligas Comerciales (E11.4), sus equipos con colores y
los sponsors.

Todo es inventado: los nombres salen de combinar nombres y apellidos comunes de la
zona (sin los apellidos del plantel real de Tiro y Gimnasia), los documentos están
fuera del rango de los DNI reales (90 a 92 millones) y los equipos, las sedes y los
sponsors no corresponden a nadie.
"""

import random
from dataclasses import dataclass, field

FIRST_NAMES = (
    "Martín", "Diego", "Pablo", "Gustavo", "Marcelo", "Sergio", "Leandro", "Nicolás",
    "Matías", "Lucas", "Ezequiel", "Fernando", "Andrés", "Ricardo", "Hugo", "Daniel",
    "Javier", "Cristian", "Germán", "Maximiliano", "Facundo", "Ignacio", "Rodrigo",
    "Gonzalo", "Mauricio", "Claudio", "Raúl", "Walter", "Damián", "Agustín", "Tomás",
    "Joaquín", "Franco", "Esteban", "Luciano", "Mariano", "Darío", "Adrián", "Fabián",
    "Emiliano",
)  # fmt: skip
LAST_NAMES = (
    "Bertola", "Ferrero", "Giordano", "Bustos", "Ledesma", "Quiroga", "Rinaldi",
    "Gallo", "Peralta", "Sosa", "Ríos", "Godoy", "Bianchi", "Costamagna", "Tosco",
    "Barbero", "Cerutti", "Olivero", "Pautasso", "Rossi", "Gaido", "Bonetto", "Druetta",
    "Mansilla", "Ponce", "Luna", "Acosta", "Herrera", "Molina", "Ferreyra", "Arias",
    "Paredes", "Ceballos", "Villarreal", "Sartori", "Bergese", "Zanotti", "Carignano",
    "Marengo", "Bossio", "Picco", "Baudino", "Ambrosino", "Tonello", "Garnero",
    "Peretti", "Bonfigli", "Grosso", "Morales", "Domínguez", "Benítez", "Aguirre",
    "Torres", "Romero", "Juárez", "Castro", "Gutiérrez", "Navarro", "Vivas", "Toledo",
)  # fmt: skip


def _names(count: int) -> list[tuple[str, str]]:
    """`count` nombres distintos, siempre los mismos (la semilla es reproducible)."""
    rng = random.Random("basyss-demo-nombres")
    names: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    while len(names) < count:
        name = (rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES))
        if name not in seen:
            seen.add(name)
            names.append(name)
    return names


NAMES = _names(400)


@dataclass(frozen=True)
class Identity:
    """Lo que identifica a una persona inventada: con el mismo documento, la API la
    vincula con la que ya existe (ADR 0006), así juega en más de una organización."""

    first_name: str
    last_name: str
    birth_date: str
    document_number: str


@dataclass(frozen=True)
class DemoTeam:
    name: str
    short_name: str
    primary_color: str
    secondary_color: str


@dataclass(frozen=True)
class Sponsor:
    name: str
    color: str
    # Lo que dice el logo (entra en una línea).
    logo_text: str


@dataclass(frozen=True)
class Venue:
    name: str
    address: str
    city: str
    province: str = "Córdoba"


@dataclass(frozen=True)
class DemoLeague:
    """Una organización de demo con un torneo todos contra todos: las fechas
    `played_rounds` ya jugadas (con planilla; las de `play_by_play`, jugada a jugada) y
    el resto programadas, una por semana el día `weekday` (0 es lunes)."""

    slug: str
    name: str
    tournament: str
    season: str
    category: str
    min_age: int | None
    # La categoría de ranking masculina a la que se asocia la categoría (ADR 0014).
    ranking_category: str
    venue: Venue
    teams: tuple[DemoTeam, ...]
    players_per_team: int
    sponsor: Sponsor
    period_minutes: int
    weekday: int
    start_time: str
    played_rounds: int
    # (fecha, partido) de los partidos cargados jugada a jugada, desde 0.
    play_by_play: tuple[tuple[int, int], ...]
    # Para los jugadores propios: el primer documento, el primer nombre de `NAMES` y
    # los años de nacimiento posibles.
    document_base: int
    name_offset: int
    birth_years: tuple[int, int]
    # Jugadores que ya juegan en otra organización de la demo, en orden: cuántos van a
    # cada equipo (el resto del plantel son jugadores propios).
    shared: tuple[Identity, ...] = field(default=())
    shared_per_team: tuple[int, ...] = field(default=())

    def own_player(self, team_index: int, n: int) -> Identity:
        """El jugador propio `n` (desde 1) del equipo `team_index` (desde 0)."""
        first, last = NAMES[self.name_offset + team_index * self.players_per_team + n]
        low, high = self.birth_years
        year = low + (team_index * 7 + n * 3) % (high - low + 1)
        return Identity(
            first_name=first,
            last_name=last,
            birth_date=f"{year}-{(n * 5) % 12 + 1:02d}-{(team_index * 3 + n) % 27 + 1:02d}",
            document_number=str(self.document_base + team_index * 100 + n),
        )


# --- La Asociación de Ligas Comerciales (la de siempre) --------------------------------

# Los planteles de ejemplo de la Liga Empresarial DEMO: 12 por equipo, salvo Tiro y
# Gimnasia (el real). El jugador `p` del equipo `t` (los dos desde 1).
EXAMPLE_PLAYERS = 12


def example_player(t_index: int, p_index: int) -> Identity:
    first, last = NAMES[(t_index - 1) * EXAMPLE_PLAYERS + p_index - 1]
    return Identity(
        first_name=first,
        last_name=last,
        # Edad de Masters (35 a 50).
        birth_date=f"{1976 + (t_index * 3 + p_index) % 15}-"
        f"{p_index % 12 + 1:02d}-{(t_index + p_index) % 27 + 1:02d}",
        document_number=str(90_000_000 + t_index * 100 + p_index),
    )


# Los colores de los equipos de la Liga Empresarial DEMO, por sigla (solo en la demo: la
# liga piloto real no los inventa).
EMPRESARIAL_COLORS = {
    "MKT": ("#E63946", "#FFFFFF"),
    "TyG": ("#1D3557", "#F1FAEE"),
    "RUS": ("#0077B6", "#FFD166"),
    "AM": ("#2A9D8F", "#FFFFFF"),
    "MSC": ("#111827", "#F59E0B"),
    "BAL": ("#6A4C93", "#FFFFFF"),
    "RN19": ("#F77F00", "#1F2937"),
}
EMPRESARIAL_SPONSOR = Sponsor("Lácteos La Pradera", "#1E3A8A", "La Pradera")

# Los equipos de ejemplo de la Liga Empresarial (el índice de `TEAMS`, desde 1, sin
# Tiro y Gimnasia, que es el 2).
EXAMPLE_TEAMS = (1, 3, 4, 5, 6, 7)

# --- Maxi Básquet Villa María ------------------------------------------------------------

# 16 de los 80 jugadores del Maxi (20 %) juegan también en la Liga Empresarial: dos por
# equipo.
MAXI_SHARED = tuple(example_player(t, p) for t in EXAMPLE_TEAMS for p in (2, 5, 8))[:16]

MAXI = DemoLeague(
    slug="maxi-basquet-villa-maria",
    name="Maxi Básquet Villa María",
    tournament="Maxi +35",
    season="Temporada 2026",
    category="Maxi +35",
    ranking_category="Maxi +35",
    min_age=35,
    venue=Venue("Polideportivo Los Algarrobos", "Los Algarrobos 450", "Villa María"),
    teams=(
        DemoTeam("Carpinchos", "CAR", "#8B5E34", "#F2E8CF"),
        DemoTeam("Los Tilos", "TIL", "#2D6A4F", "#FFFFFF"),
        DemoTeam("Halcones", "HAL", "#1D4ED8", "#FACC15"),
        DemoTeam("Amigos del Parque", "ADP", "#059669", "#111827"),
        DemoTeam("Lobos", "LOB", "#374151", "#E5E7EB"),
        DemoTeam("Club de los Jueves", "CDJ", "#7C3AED", "#FDE68A"),
        DemoTeam("Cóndores", "CON", "#B91C1C", "#FFFFFF"),
        DemoTeam("Ribereños", "RIB", "#0891B2", "#FFFFFF"),
    ),
    players_per_team=10,
    sponsor=Sponsor("Corralón El Puente", "#B45309", "El Puente"),
    period_minutes=8,
    weekday=5,  # sábados
    start_time="18:00",
    played_rounds=4,
    play_by_play=((2, 0), (3, 1)),
    document_base=91_000_000,
    name_offset=100,
    birth_years=(1970, 1989),
    shared=MAXI_SHARED,
    shared_per_team=(2,) * 8,
)

# --- Liga de Verano Villa María ----------------------------------------------------------

# 10 de los 48 jugadores del Verano (21 %) juegan en otra organización de la demo: cuatro
# que ya están en las dos (Liga Empresarial y Maxi), cuatro de la Liga Empresarial y dos
# del Maxi.
VERANO_SHARED = (
    *MAXI_SHARED[:4],
    *(example_player(t, 11) for t in (1, 3, 4, 5)),
    MAXI.own_player(0, 1),
    MAXI.own_player(1, 1),
)

VERANO = DemoLeague(
    slug="liga-de-verano-villa-maria",
    name="Liga de Verano Villa María",
    tournament="Torneo de Verano 5×5",
    season="Verano 2026/27",
    category="Libre",
    ranking_category="Libre",
    min_age=None,
    venue=Venue("Playón del Parque Ribera", "Av. de la Ribera 1200", "Villa Nueva"),
    teams=(
        DemoTeam("Siesteros", "SIE", "#F59E0B", "#1F2937"),
        DemoTeam("Mosquitos", "MOS", "#65A30D", "#111827"),
        DemoTeam("Pileteros", "PIL", "#0EA5E9", "#FFFFFF"),
        DemoTeam("Calor Seco", "CAL", "#DC2626", "#FDE047"),
        DemoTeam("Chicharras", "CHI", "#15803D", "#FDE047"),
        DemoTeam("Tereré", "TER", "#DB2777", "#FFFFFF"),
    ),
    players_per_team=8,
    sponsor=Sponsor("Heladería Polo Sur", "#0284C7", "Polo Sur"),
    period_minutes=8,
    weekday=4,  # viernes
    start_time="20:00",
    played_rounds=3,
    play_by_play=((1, 0), (2, 2)),
    document_base=92_000_000,
    name_offset=200,
    birth_years=(1988, 2003),
    shared=VERANO_SHARED,
    shared_per_team=(2, 2, 2, 2, 1, 1),
)

LEAGUES = (MAXI, VERANO)
