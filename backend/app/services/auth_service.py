from typing import Any, Dict

from fastapi import status
from pymongo.errors import DuplicateKeyError

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import create_access_token, hash_password, verify_password
from app.repositories.user_repository import UserRepository
from app.schemas.auth import AuthTokenResponse, LoginRequest, RegisterRequest, UserResponse


def serialize_user(doc: Dict[str, Any]) -> UserResponse:
    return UserResponse(
        id=str(doc["_id"]),
        email=doc["email"],
        full_name=doc["full_name"],
        role=doc.get("role", "researcher"),
        is_active=doc.get("is_active", True),
        created_at=doc["created_at"],
    )


class AuthService:
    def __init__(self, users: UserRepository, settings: Settings) -> None:
        self.users = users
        self.settings = settings

    def _issue_token_response(self, user_doc: Dict[str, Any]) -> AuthTokenResponse:
        token = create_access_token(
            subject=str(user_doc["_id"]),
            settings=self.settings,
            extra_claims={"email": user_doc["email"], "role": user_doc.get("role", "researcher")},
        )
        return AuthTokenResponse(
            access_token=token,
            token_type="bearer",
            expires_in_seconds=self.settings.jwt_access_token_expire_minutes * 60,
            user=serialize_user(user_doc),
        )

    async def register(self, payload: RegisterRequest) -> AuthTokenResponse:
        existing = await self.users.get_by_email(payload.email)
        if existing is not None:
            raise AppError(
                code="EMAIL_ALREADY_EXISTS",
                message="An account with this email address already exists.",
                status_code=status.HTTP_409_CONFLICT,
            )

        password_hash = hash_password(payload.password)
        try:
            user_doc = await self.users.create(
                email=payload.email,
                full_name=payload.full_name,
                password_hash=password_hash,
            )
        except DuplicateKeyError as exc:
            raise AppError(
                code="EMAIL_ALREADY_EXISTS",
                message="An account with this email address already exists.",
                status_code=status.HTTP_409_CONFLICT,
            ) from exc

        return self._issue_token_response(user_doc)

    async def login(self, payload: LoginRequest) -> AuthTokenResponse:
        user_doc = await self.users.get_by_email(payload.email)
        if user_doc is None or not verify_password(payload.password, user_doc.get("password_hash", "")):
            raise AppError(
                code="INVALID_CREDENTIALS",
                message="Invalid email or password.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        if not user_doc.get("is_active", True):
            raise AppError(
                code="ACCOUNT_DISABLED",
                message="This account is currently disabled.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return self._issue_token_response(user_doc)
