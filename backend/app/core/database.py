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
        # Phase 2 collections: immutable source snapshots, analysis runs, symbols, static findings
        await db["source_versions"].create_index(
            [("project_id", ASCENDING), ("version_number", DESCENDING)],
            unique=True,
            name="ux_source_versions_project_version",
        )
        await db["source_versions"].create_index(
            [("owner_id", ASCENDING), ("project_id", ASCENDING), ("created_at", DESCENDING)],
            name="ix_source_versions_owner_project_created",
        )
        await db["analysis_runs"].create_index(
            [("owner_id", ASCENDING), ("project_id", ASCENDING), ("created_at", DESCENDING)],
            name="ix_analysis_runs_owner_project_created",
        )
        await db["analysis_runs"].create_index(
            [("source_version_id", ASCENDING), ("created_at", DESCENDING)],
            name="ix_analysis_runs_version_created",
        )
        await db["functions"].create_index(
            [("analysis_run_id", ASCENDING), ("file_path", ASCENDING), ("start_line", ASCENDING)],
            name="ix_functions_run_file_line",
        )
        await db["static_findings"].create_index(
            [("analysis_run_id", ASCENDING), ("severity", ASCENDING), ("detection_source", ASCENDING)],
            name="ix_static_findings_run_sev_source",
        )
        await db["static_findings"].create_index(
            [("analysis_run_id", ASCENDING), ("file_path", ASCENDING), ("line", ASCENDING)],
            name="ix_static_findings_run_file_line",
        )
        # Phase 3 collections: AI test generation runs & candidate tests
        await db["test_generation_runs"].create_index(
            [("owner_id", ASCENDING), ("project_id", ASCENDING), ("created_at", DESCENDING)],
            name="ix_test_gen_runs_owner_project_created",
        )
        await db["test_generation_runs"].create_index(
            [("source_version_id", ASCENDING), ("created_at", DESCENDING)],
            name="ix_test_gen_runs_version_created",
        )
        await db["generated_tests"].create_index(
            [("generation_run_id", ASCENDING), ("name", ASCENDING)],
            name="ix_generated_tests_run_name",
        )
        await db["generated_tests"].create_index(
            [("owner_id", ASCENDING), ("project_id", ASCENDING), ("approval_status", ASCENDING)],
            name="ix_generated_tests_owner_project_approval",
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
