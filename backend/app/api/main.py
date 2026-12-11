from fastapi import APIRouter

from app.api.routes import (
    competition,
    fixtures,
    games,
    geo,
    home,
    invitations,
    knockout_fixtures,
    login,
    organizations,
    people,
    private,
    public,
    ranking_categories,
    rankings,
    rosters,
    round_robin_fixtures,
    stages,
    standings,
    teams,
    tournaments,
    users,
    utils,
    venues,
)
from app.core.config import settings

api_router = APIRouter()
api_router.include_router(login.router)
api_router.include_router(public.router)
api_router.include_router(public.people_router)
api_router.include_router(public.profiles_router)
api_router.include_router(geo.router)
api_router.include_router(ranking_categories.router)
api_router.include_router(rankings.router)
api_router.include_router(organizations.me_router)
api_router.include_router(people.me_router)
api_router.include_router(users.router)
api_router.include_router(utils.router)
api_router.include_router(organizations.platform_router)
api_router.include_router(organizations.plans_router)
api_router.include_router(organizations.org_router)
api_router.include_router(invitations.router)
api_router.include_router(people.org_router)
api_router.include_router(people.platform_router)
api_router.include_router(competition.seasons_router)
api_router.include_router(competition.categories_router)
api_router.include_router(venues.router)
api_router.include_router(tournaments.router)
api_router.include_router(teams.router)
api_router.include_router(teams.registrations_router)
api_router.include_router(rosters.router)
api_router.include_router(rosters.team_rosters_router)
api_router.include_router(stages.router)
api_router.include_router(stages.groups_router)
api_router.include_router(fixtures.router)
api_router.include_router(knockout_fixtures.router)
api_router.include_router(round_robin_fixtures.router)
api_router.include_router(games.router)
api_router.include_router(games.mine_router)
api_router.include_router(home.router)
api_router.include_router(standings.router)


if settings.FASTAPI_ENV == "development":
    api_router.include_router(private.router)
