import copy
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from bson import ObjectId
from httpx import ASGITransport, AsyncClient
import pytest
import pytest_asyncio
from pymongo import DESCENDING, ReturnDocument
from pymongo.errors import DuplicateKeyError

# Ensure predictable test configuration before importing app
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-must-be-at-least-32-chars-long")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")

from app.api.deps import get_db
from app.core.database import db_manager
from app.main import create_app


class FakeInsertResult:
    def __init__(self, inserted_id: Any) -> None:
        self.inserted_id = inserted_id


class FakeDeleteResult:
    def __init__(self, deleted_count: int) -> None:
        self.deleted_count = deleted_count


class FakeCursor:
    def __init__(self, docs: List[Dict[str, Any]]) -> None:
        self._docs = docs
        self._sort_key: Optional[str] = None
        self._sort_dir: int = 1
        self._skip: int = 0
        self._limit: Optional[int] = None

    def sort(self, key: str, direction: int = 1) -> "FakeCursor":
        self._sort_key = key
        self._sort_dir = direction
        return self

    def skip(self, count: int) -> "FakeCursor":
        self._skip = count
        return self

    def limit(self, count: int) -> "FakeCursor":
        self._limit = count
        return self

    async def to_list(self, length: Optional[int] = None) -> List[Dict[str, Any]]:
        results = list(self._docs)
        if self._sort_key is not None:
            results.sort(key=lambda d: d.get(self._sort_key), reverse=(self._sort_dir == DESCENDING))
        results = results[self._skip :]
        cap = self._limit if self._limit is not None else length
        if cap is not None:
            results = results[:cap]
        return [copy.deepcopy(d) for d in results]


def _matches(doc: Dict[str, Any], query: Dict[str, Any]) -> bool:
    for key, condition in query.items():
        value = doc.get(key)
        if isinstance(condition, dict) and "$regex" in condition:
            flags = re.IGNORECASE if "i" in condition.get("$options", "") else 0
            if not isinstance(value, str) or re.search(condition["$regex"], value, flags) is None:
                return False
        elif value != condition:
            return False
    return True


class FakeCollection:
    def __init__(self) -> None:
        self._docs: List[Dict[str, Any]] = []
        self._unique_indexes: List[Tuple[str, ...]] = []

    async def create_index(self, keys: List[Tuple[str, int]], unique: bool = False, name: str = "") -> str:
        if unique:
            self._unique_indexes.append(tuple(k for k, _ in keys))
        return name

    def _check_unique(self, candidate: Dict[str, Any], exclude_id: Any = None) -> None:
        for index_fields in self._unique_indexes:
            for existing in self._docs:
                if exclude_id is not None and existing.get("_id") == exclude_id:
                    continue
                if all(existing.get(f) == candidate.get(f) for f in index_fields):
                    raise DuplicateKeyError(f"Duplicate key on index {index_fields}")

    async def find_one(self, query: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        for doc in self._docs:
            if _matches(doc, query):
                return copy.deepcopy(doc)
        return None

    async def insert_one(self, doc: Dict[str, Any]) -> FakeInsertResult:
        stored = copy.deepcopy(doc)
        stored.setdefault("_id", ObjectId())
        self._check_unique(stored)
        self._docs.append(stored)
        return FakeInsertResult(stored["_id"])

    async def count_documents(self, query: Dict[str, Any]) -> int:
        return sum(1 for doc in self._docs if _matches(doc, query))

    def find(self, query: Dict[str, Any]) -> FakeCursor:
        matched = [doc for doc in self._docs if _matches(doc, query)]
        return FakeCursor(matched)

    async def find_one_and_update(
        self,
        query: Dict[str, Any],
        update: Dict[str, Any],
        return_document: ReturnDocument = ReturnDocument.BEFORE,
    ) -> Optional[Dict[str, Any]]:
        for idx, doc in enumerate(self._docs):
            if _matches(doc, query):
                before = copy.deepcopy(doc)
                after = copy.deepcopy(doc)
                if "$set" in update:
                    after.update(update["$set"])
                self._check_unique(after, exclude_id=doc["_id"])
                self._docs[idx] = after
                return copy.deepcopy(after if return_document == ReturnDocument.AFTER else before)
        return None

    async def delete_one(self, query: Dict[str, Any]) -> FakeDeleteResult:
        for idx, doc in enumerate(self._docs):
            if _matches(doc, query):
                del self._docs[idx]
                return FakeDeleteResult(1)
        return FakeDeleteResult(0)


class FakeDatabase:
    def __init__(self) -> None:
        self._collections: Dict[str, FakeCollection] = {}

    def __getitem__(self, name: str) -> FakeCollection:
        if name not in self._collections:
            self._collections[name] = FakeCollection()
        return self._collections[name]

    async def command(self, cmd: str) -> Dict[str, Any]:
        if cmd == "ping":
            return {"ok": 1}
        raise ValueError(f"Unsupported command in FakeDatabase: {cmd}")


@pytest_asyncio.fixture
async def fake_db() -> FakeDatabase:
    db = FakeDatabase()
    await db_manager.ensure_indexes(db)
    return db


@pytest_asyncio.fixture
async def client(fake_db: FakeDatabase) -> AsyncClient:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: fake_db
    old_db = db_manager.db
    db_manager.db = fake_db
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac
    finally:
        db_manager.db = old_db
