from functools import lru_cache
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "TestMind AI"
    app_env: str = "development"
    app_debug: bool = False
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5180,http://127.0.0.1:5180,http://localhost:5174,http://127.0.0.1:5174,http://localhost:5173,http://127.0.0.1:5173"

    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "testmind_ai"
    mongodb_server_selection_timeout_ms: int = 5000

    jwt_secret_key: str = "dev-only-insecure-secret-change-me-32chars"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60

    rate_limit_auth_register: str = "10/minute"
    rate_limit_auth_login: str = "15/minute"
    rate_limit_enabled: bool = True

    # Source ingestion & static analysis limits (Phase 2)
    max_source_file_bytes: int = 1 * 1024 * 1024
    max_upload_bytes: int = 5 * 1024 * 1024
    max_uncompressed_bytes: int = 5 * 1024 * 1024
    max_snapshot_files: int = 100
    max_zip_compression_ratio: float = 50.0
    static_analysis_timeout_seconds: int = 30

    # AI test generation settings (Phase 3)
    openai_api_key: str = ""
    gemini_api_key: str = ""
    llm_default_provider: str = ""
    llm_default_model: str = ""
    llm_timeout_seconds: int = 60
    llm_max_retries: int = 2
    llm_max_source_chars: int = 24000
    llm_max_tokens: int = 4096
    llm_rate_limit_generate: str = "10/minute"

    log_level: str = "INFO"

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_secret_length(cls, value: str) -> str:
        if len(value) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters long.")
        return value

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
