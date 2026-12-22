from fastapi import APIRouter

from app.api.v1 import auth, health, projects, sources, test_generation

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(projects.router)
api_v1_router.include_router(sources.router)
api_v1_router.include_router(test_generation.router)
