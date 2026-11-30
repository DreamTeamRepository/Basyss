from fastapi import APIRouter

from app.api.routes import invitations, login, organizations, private, users, utils
from app.core.config import settings

api_router = APIRouter()
api_router.include_router(login.router)
api_router.include_router(organizations.me_router)
api_router.include_router(users.router)
api_router.include_router(utils.router)
api_router.include_router(organizations.platform_router)
api_router.include_router(organizations.org_router)
api_router.include_router(invitations.router)


if settings.FASTAPI_ENV == "development":
    api_router.include_router(private.router)
