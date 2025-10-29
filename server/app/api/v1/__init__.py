from fastapi import APIRouter

from . import auth, config, events, health, license, memory, self_improvement

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(config.router, prefix="/config", tags=["config"])
api_router.include_router(license.router, prefix="/license", tags=["license"])
api_router.include_router(memory.router, prefix="/memory", tags=["memory"])
api_router.include_router(events.router, prefix="/events", tags=["events"])
api_router.include_router(self_improvement.router)
