from typing import Any, Dict

from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt

from app.ai.providers import ProviderRegistry
from app.core.config import Settings, get_settings
from app.core.database import db_manager
from app.core.errors import AppError
from app.core.security import decode_access_token
from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.project_repository import ProjectRepository
from app.repositories.source_repository import SourceRepository
from app.repositories.test_generation_repository import TestGenerationRepository
from app.repositories.user_repository import UserRepository
from app.services.analysis_service import AnalysisService
from app.services.auth_service import AuthService
from app.services.project_service import ProjectService
from app.services.source_service import SourceService
from app.services.test_generation_service import TestGenerationService

bearer_scheme = HTTPBearer(auto_error=False)


def get_db() -> Any:
    if db_manager.db is None:
        raise AppError(
            code="DATABASE_UNAVAILABLE",
            message="Database connection is not initialized.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return db_manager.db


def get_user_repository(db: Any = Depends(get_db)) -> UserRepository:
    return UserRepository(db)


def get_project_repository(db: Any = Depends(get_db)) -> ProjectRepository:
    return ProjectRepository(db)


def get_auth_service(
    users: UserRepository = Depends(get_user_repository),
    settings: Settings = Depends(get_settings),
) -> AuthService:
    return AuthService(users=users, settings=settings)


def get_project_service(
    projects: ProjectRepository = Depends(get_project_repository),
) -> ProjectService:
    return ProjectService(projects=projects)


def get_source_repository(db: Any = Depends(get_db)) -> SourceRepository:
    return SourceRepository(db)


def get_analysis_repository(db: Any = Depends(get_db)) -> AnalysisRepository:
    return AnalysisRepository(db)


def get_analysis_service(
    projects: ProjectRepository = Depends(get_project_repository),
    sources: SourceRepository = Depends(get_source_repository),
    analyses: AnalysisRepository = Depends(get_analysis_repository),
    settings: Settings = Depends(get_settings),
) -> AnalysisService:
    return AnalysisService(projects=projects, sources=sources, analyses=analyses, settings=settings)


def get_source_service(
    projects: ProjectRepository = Depends(get_project_repository),
    sources: SourceRepository = Depends(get_source_repository),
    analyses: AnalysisService = Depends(get_analysis_service),
    settings: Settings = Depends(get_settings),
) -> SourceService:
    return SourceService(projects=projects, sources=sources, analyses=analyses, settings=settings)


def get_test_generation_repository(db: Any = Depends(get_db)) -> TestGenerationRepository:
    return TestGenerationRepository(db)


def get_provider_registry(settings: Settings = Depends(get_settings)) -> ProviderRegistry:
    return ProviderRegistry(settings=settings)


def get_test_generation_service(
    projects: ProjectRepository = Depends(get_project_repository),
    sources: SourceRepository = Depends(get_source_repository),
    analyses: AnalysisRepository = Depends(get_analysis_repository),
    test_gens: TestGenerationRepository = Depends(get_test_generation_repository),
    registry: ProviderRegistry = Depends(get_provider_registry),
    settings: Settings = Depends(get_settings),
) -> TestGenerationService:
    return TestGenerationService(
        projects=projects,
        sources=sources,
        analyses=analyses,
        test_gens=test_gens,
        registry=registry,
        settings=settings,
    )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    users: UserRepository = Depends(get_user_repository),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(
            code="AUTHENTICATION_REQUIRED",
            message="Authentication credentials were not provided.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    try:
        claims = decode_access_token(credentials.credentials, settings)
    except jwt.ExpiredSignatureError as exc:
        raise AppError(
            code="TOKEN_EXPIRED",
            message="Access token has expired.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise AppError(
            code="INVALID_TOKEN",
            message="Access token is invalid.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc

    user_id = claims.get("sub")
    if not isinstance(user_id, str):
        raise AppError(
            code="INVALID_TOKEN",
            message="Access token is missing a valid subject.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    user_doc = await users.get_by_id(user_id)
    if user_doc is None or not user_doc.get("is_active", True):
        raise AppError(
            code="INVALID_TOKEN",
            message="User associated with this token no longer exists or is inactive.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return user_doc
