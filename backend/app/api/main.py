from fastapi import APIRouter

from app.api.routes import (
    analyses,
    group_portrait,
    items,
    login,
    pillar_two,
    private,
    users,
    utils,
    workspace_chat,
    workspace_flow,
    workspace_inputs,
    workspaces,
)
from app.core.config import settings

api_router = APIRouter()
api_router.include_router(login.router)
api_router.include_router(users.router)
api_router.include_router(utils.router)
api_router.include_router(items.router)
api_router.include_router(workspaces.router)
api_router.include_router(workspace_inputs.router)
api_router.include_router(workspace_chat.router)
api_router.include_router(workspace_flow.router)
api_router.include_router(group_portrait.router)
api_router.include_router(pillar_two.router)
api_router.include_router(analyses.router)


if settings.FASTAPI_ENV == "development":
    api_router.include_router(private.router)
