from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import PaginationMeta


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=1000)
    language: str = Field(default="python", pattern="^python$")

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Project name must contain at least 2 non-space characters.")
        return cleaned

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str) -> str:
        return value.strip()


class ProjectUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("name")
    @classmethod
    def strip_optional_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Project name must contain at least 2 non-space characters.")
        return cleaned

    @field_validator("description")
    @classmethod
    def strip_optional_description(cls, value: Optional[str]) -> Optional[str]:
        return value.strip() if value is not None else None


class ProjectResponse(BaseModel):
    id: str
    owner_id: str
    name: str
    description: str
    language: str
    latest_version_number: int
    run_count: int
    created_at: datetime
    updated_at: datetime


class ProjectListResponse(BaseModel):
    items: List[ProjectResponse]
    meta: PaginationMeta
