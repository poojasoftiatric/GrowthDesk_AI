from fastapi import APIRouter

from app.api.v1 import (
    analytics,
    assets,
    assistant,
    auth,
    campaigns,
    content,
    creators,
    dashboard,
    knowledge,
    system,
    workspaces,
)

api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(auth.router)
api_router.include_router(workspaces.router)
api_router.include_router(campaigns.router)
api_router.include_router(creators.router)
api_router.include_router(assets.router)
api_router.include_router(dashboard.router)
api_router.include_router(analytics.router)
api_router.include_router(knowledge.router)
api_router.include_router(assistant.router)
api_router.include_router(content.router)
