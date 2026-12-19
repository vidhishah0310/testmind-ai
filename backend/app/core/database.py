import logging
from typing import Any, Optional

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING

from app.core.config import Settings

logger = logging.getLogger("testmind.database")


class DatabaseManager:
    def __init__(self) -> None:
        self.client: Optional[AsyncIOMotorClient] = None
        self.db: Optional[AsyncIOMotorDatabase] = None

    async def connect(self, settings: Settings) -> None:
        self.client = AsyncIOMotorClient(
            settings.mongodb_uri,
            serverSelectionTimeoutMS=settings.mongodb_server_selection_timeout_ms,
        )
        self.db = self.client[settings.mongodb_db_name]
        try:
            await self.db.command("ping")
            await self.ensure_indexes(self.db)
            logger.info(
                "Connected to MongoDB and ensured indexes",
                extra={"extra_fields": {"database": settings.mongodb_db_name}},
            )
        except Exception as exc:
            logger.warning(
                "MongoDB unavailable during startup; health endpoint will report degraded status",
                extra={"extra_fields": {"error": str(exc)}},
            )

    async def ensure_indexes(self, db: Any) -> None:
        await db["users"].create_index([("email", ASCENDING)], unique=True, name="ux_users_email")
        await db["projects"].create_index(
            [("owner_id", ASCENDING), ("updated_at", DESCENDING)],
            name="ix_projects_owner_updated",
        )
        await db["projects"].create_index(
            [("owner_id", ASCENDING), ("name_normalized", ASCENDING)],
            unique=True,
            name="ux_projects_owner_name",
        )

    async def ping(self) -> bool:
        if self.db is None:
            return False
        try:
            await self.db.command("ping")
            return True
        except Exception:
            return False

    async def disconnect(self) -> None:
        if self.client is not None:
            self.client.close()
            self.client = None
            self.db = None


db_manager = DatabaseManager()
