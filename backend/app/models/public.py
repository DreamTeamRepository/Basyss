"""Lo que ve cualquiera, sin iniciar sesión, en las páginas públicas (E4.6 y E6.6).

Solo datos públicos: nada de documentos, fechas de nacimiento, usuarios, correos ni
quién es el planillero. Los nombres de jugadores, equipos y árbitros sí, como en una
planilla de papel.
"""

import uuid
from datetime import date, datetime

from sqlmodel import SQLModel

from app.domain.game_status import GameStatus
from app.domain.results import Outcome
from app.models.achievements import AchievementLine, PublicAchievement
from app.models.season_summary import SeasonLeaderPlace, SeasonTotals
from app.models.teams import TeamBrand
from app.models.tournaments import SponsorPublic


class PublicTournament(SQLModel):
    id: uuid.UUID
    name: str
    season_name: str
    category_name: str
    # Para agrupar por temporada en el inicio (E10.4): la más nueva primero.
    season_id: uuid.UUID | None = None
    season_starts_on: date | None = None


class PublicLiveGame(SQLModel):
    """Un partido que se está jugando (E9.2), para el inicio de la organización."""

    id: uuid.UUID
    tournament_id: uuid.UUID
    tournament_name: str
    home: str
    away: str
    home_score: int | None
    away_score: int | None


class PublicOrganization(SQLModel):
    name: str
    slug: str
    # Organización de demo (E11.1): las páginas muestran "Datos de ejemplo".
    is_demo: bool = False
    # La ciudad y la provincia (ADR 0014), si están cargadas.
    city_code: str | None = None
    city_name: str | None = None
    province_code: str | None = None
    province_name: str | None = None
    tournaments: list[PublicTournament]
    # Qué secciones se muestran, según el plan.
    player_stats: bool
    live_games: list[PublicLiveGame] = []


class PublicGame(SQLModel):
    id: uuid.UUID
    group_id: uuid.UUID
    stage_name: str
    group_name: str
    round_name: str
    status: GameStatus
    scheduled_at: datetime | None
    venue_name: str | None
    home: str
    away: str
    home_score: int | None
    away_score: int | None
    periods: list[list[int]] | None
    outcome: Outcome | None
    referees: list[str]
    # El escudo de cada lado (E11.2); null si el cupo todavía no tiene equipo.
    home_brand: TeamBrand | None = None
    away_brand: TeamBrand | None = None
    # La sigla de cada lado (E11.5), para la placa cuando el nombre no entra; null si el
    # cupo todavía no tiene equipo.
    home_short_name: str | None = None
    away_short_name: str | None = None
    # El equipo de cada lado (E13.5), el mismo en todos sus torneos: con él se siguen
    # equipos desde el dispositivo. Null si el cupo todavía no tiene equipo.
    home_team_id: uuid.UUID | None = None
    away_team_id: uuid.UUID | None = None


class PublicGroup(SQLModel):
    id: uuid.UUID
    stage_name: str
    name: str
    format: str


class PublicBye(SQLModel):
    """La fecha libre (E11.9): el cupo de un cuadro todos contra todos que no juega esa
    fecha. `label` es el equipo o, si el cupo todavía no tiene, "5° de Fase regular"."""

    group_id: uuid.UUID
    round_name: str
    label: str


class PublicTournamentDetail(PublicTournament):
    organization_name: str
    player_stats: bool
    groups: list[PublicGroup]
    games: list[PublicGame]
    # Las fechas libres de los cuadros todos contra todos (E11.9), para el fixture y la
    # placa de la previa.
    byes: list[PublicBye] = []
    # El sponsor (E11.3), solo si el plan de la organización lo incluye y el torneo
    # tiene uno.
    sponsor: SponsorPublic | None = None


class PublicTeamPlayer(SQLModel):
    person_id: uuid.UUID
    # Los menores, con nombre e inicial (y nunca con foto).
    name: str
    jersey_number: int | None
    # Ocultó su perfil de carrera (E13.4): sin link a su página ni a su perfil.
    profile_hidden: bool = False


class PublicTeam(SQLModel):
    registration_id: uuid.UUID
    # El equipo (E13.5), el mismo en todos sus torneos: es lo que se sigue.
    team_id: uuid.UUID
    name: str
    players: list[PublicTeamPlayer]
    games: list[PublicGame]
    points: int | None
    player_stats: bool
    # E11.2: la sigla y el escudo, para la cabecera.
    short_name: str
    brand: TeamBrand


class PublicPlayer(SQLModel):
    person_id: uuid.UUID
    name: str
    registration_id: uuid.UUID
    team_name: str
    games: int
    points: int
    rebounds: int
    assists: int
    steals: int
    blocks: int
    efficiency: int
    efficiency_average: float
    efficiency_explained: str
    # Un menor no tiene placa individual (E11.6).
    is_minor: bool
    # Los partidos terminados en los que tiene planilla, del primero al último: de ahí
    # sale la placa de su línea (E11.6).
    game_ids: list[uuid.UUID]
    # Su link propio (E13.2), para "Ver su carrera"; null si es menor o no tiene.
    link: str | None = None


class PublicLineup(SQLModel):
    players: list[str]
    minutes: float
    plus_minus: int


class PublicTeamAdvanced(SQLModel):
    """E10.2: solo con los partidos cargados jugada a jugada."""

    games: int
    possessions: float
    # Puntos cada 100 posesiones.
    efficiency: float | None
    lineups: list[PublicLineup]


class PublicShot(SQLModel):
    """E10.6: un tiro con posición (0 a 1 en el ancho y el largo de la cancha)."""

    x: float
    y: float
    points: int
    made: bool


class CareerTournament(SQLModel):
    organization_name: str
    organization_slug: str
    tournament_id: uuid.UUID
    tournament_name: str
    team_name: str
    games: int
    points: int


class PublicCareer(SQLModel):
    """E10.1: la carrera de una persona sumando todas sus organizaciones públicas. Nunca
    mezcla organizaciones de demo con reales (E11.1, `app/domain/demo.py`)."""

    person_id: uuid.UUID
    # Su link propio (E13.2), si ya lo tiene.
    link: str | None = None
    # Si sale de organizaciones de demo (la persona no jugó en ninguna real).
    is_demo: bool = False
    name: str
    games: int
    points: int
    rebounds: int
    assists: int
    tournaments: list[CareerTournament]


# --- Perfil de carrera con link propio (E13.2) --------------------------------------


class ProfileTournament(SQLModel):
    """Un torneo de la carrera, con sus números (sumando sus inscripciones)."""

    organization_slug: str
    organization_name: str
    tournament_id: uuid.UUID
    tournament_name: str
    season_name: str
    team_name: str
    totals: SeasonTotals


class ProfileSeason(ProfileTournament):
    """La temporada actual: su último torneo, con su lugar entre los líderes."""

    jersey_number: int | None = None
    # El equipo con el que más jugó el torneo: su sigla y su escudo, para la cabecera.
    team_short_name: str | None = None
    team_brand: TeamBrand | None = None
    # Sus lugares entre los líderes del torneo, del mejor al peor (vacío si no alcanzó
    # el mínimo de partidos), como en el resumen de temporada.
    leaders: list[SeasonLeaderPlace] = []


class ProfileGame(SQLModel):
    """Un partido que cuenta, para el partido a partido."""

    game_id: uuid.UUID
    played_at: datetime | None
    organization_slug: str
    tournament_id: uuid.UUID
    tournament_name: str
    round_name: str
    team_name: str
    opponent_name: str | None
    team_score: int | None
    opponent_score: int | None
    line: AchievementLine


class PublicProfile(SQLModel):
    """El perfil de carrera de una persona mayor por su link propio (E13.2): su carrera
    en todas las organizaciones que cuentan (las mismas que sus logros), su temporada
    actual, sus logros y el partido a partido.

    Si se pidió con un link viejo, `link` es el vigente: la página pasa a ese."""

    link: str
    person_id: uuid.UUID
    first_name: str
    last_name: str
    name: str
    # Si sale de organizaciones de demo (la persona no jugó en ninguna real).
    is_demo: bool = False
    # Si alguien ya la reclamó (por invitación).
    claimed: bool = False
    organizations: int
    totals: SeasonTotals
    current: ProfileSeason
    # Del más nuevo al más viejo.
    achievements: list[PublicAchievement]
    # Del más viejo al más nuevo.
    games: list[ProfileGame]
    # Del más nuevo al más viejo.
    tournaments: list[ProfileTournament]


# --- Premios de la fecha (E12.3) -------------------------------------------------------


class PublicRoundAwardPlayer(SQLModel):
    """Un jugador del equipo ideal de la fecha, con su mejor partido de la fecha y su
    línea (para la placa de la fecha, E12.5). Un menor, con nombre e inicial."""

    # 1 es el MVP de la fecha.
    position: int
    person_id: uuid.UUID
    name: str
    is_minor: bool = False
    # Ocultó su perfil de carrera (E13.4): sin link a su página ni a su perfil.
    profile_hidden: bool = False
    registration_id: uuid.UUID
    team_name: str
    team_short_name: str | None = None
    team_brand: TeamBrand | None = None
    game_id: uuid.UUID
    line: AchievementLine


class PublicRoundAwards(SQLModel):
    """Los premios de una fecha (o ronda) completa: todos sus partidos terminaron (los
    W.O. y los de solo resultado no suman ni bloquean)."""

    round_id: uuid.UUID
    round_name: str
    group_id: uuid.UUID
    group_name: str
    stage_name: str
    # "round_robin" (una fecha) o "knockout" (una ronda).
    group_format: str
    mvp: PublicRoundAwardPlayer
    # Los cinco de mayor valoración, del primero (el MVP) al último.
    ideal_team: list[PublicRoundAwardPlayer]
    # El partido jugado con menor diferencia (null si no hay ninguno con resultado).
    closest_game: PublicGame | None = None


class PublicTournamentRoundAwards(SQLModel):
    tournament_id: uuid.UUID
    # Solo las fechas completas con planillas, en el orden del torneo.
    rounds: list[PublicRoundAwards]
