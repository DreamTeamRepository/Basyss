"""El Inicio de la organización y la búsqueda: lo que pasa hoy, lo que falta hacer y
cómo llegar rápido a un torneo, un equipo, una persona o una sede."""

import uuid

from sqlmodel import SQLModel

from app.models.games import TournamentGamePublic
from app.models.people import PersonRole


class HomeTournament(SQLModel):
    """Un torneo en marcha: cuántas fechas se jugaron de cuántas (las del cuadro con
    más fechas)."""

    id: uuid.UUID
    name: str
    rounds_played: int
    rounds_total: int


class HomeRoundToSchedule(SQLModel):
    """La próxima fecha de un cuadro con partidos sin día."""

    tournament_id: uuid.UUID
    tournament_name: str
    group_id: uuid.UUID
    group_name: str
    stage_name: str
    round_id: uuid.UUID
    round_name: str
    games: int


class HomePending(SQLModel):
    """Lo que el administrador tiene para hacer."""

    results_missing: list[TournamentGamePublic]
    rounds_to_schedule: list[HomeRoundToSchedule]
    without_scorekeeper: list[TournamentGamePublic]
    without_venue: list[TournamentGamePublic]
    invitations_pending: int


class HomeSetup(SQLModel):
    """Los pasos para poner en marcha la organización."""

    has_season: bool
    has_venues: bool
    has_teams: bool
    has_tournament: bool
    has_fixture: bool
    has_members: bool


class OrgHome(SQLModel):
    live: list[TournamentGamePublic]
    upcoming: list[TournamentGamePublic]
    recent: list[TournamentGamePublic]
    tournaments: list[HomeTournament]
    # Solo para el administrador.
    pending: HomePending | None = None
    setup: HomeSetup | None = None


class SearchTournament(SQLModel):
    id: uuid.UUID
    name: str
    season_name: str


class SearchRegistration(SQLModel):
    registration_id: uuid.UUID
    tournament_id: uuid.UUID
    tournament_name: str


class SearchTeam(SQLModel):
    id: uuid.UUID
    name: str
    short_name: str
    registrations: list[SearchRegistration]


class SearchPerson(SQLModel):
    person_id: uuid.UUID
    name: str
    roles: list[PersonRole]


class SearchVenue(SQLModel):
    id: uuid.UUID
    name: str
    city: str


class OrgSearch(SQLModel):
    tournaments: list[SearchTournament]
    teams: list[SearchTeam]
    people: list[SearchPerson]
    venues: list[SearchVenue]
