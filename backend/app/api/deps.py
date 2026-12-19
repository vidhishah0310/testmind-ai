from typing import Any, Dict

from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt

from app.core.config import Settings, get_settings
from app.core.database import db_manager
from app.core.errors import AppError
from app.core.security import decode_access_token
from app.repositories.project_repository import ProjectRepository
from app.repositories.user_repository import UserRepository
from app.services.auth_service import AuthService
from app.services.project_service import ProjectService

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
