import pytest
import json
from unittest.mock import AsyncMock, MagicMock, patch

from src.core.memory_engine import MemoryEngine
from src.core.provider_router import MockProviderAdapter


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def mappings(self):
        return self

    def all(self):
        return self._rows

    def first(self):
        return self._rows[0] if self._rows else None

    def scalar_one(self):
        return self._rows[0]["id"] if self._rows and isinstance(self._rows[0], dict) and "id" in self._rows[0] else 1


class FakeSession:
    def __init__(self, rows=None):
        self._rows = rows or []
        self.committed = False

    async def execute(self, stmt, params=None):
        return FakeResult(self._rows)

    async def commit(self):
        self.committed = True

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass


@pytest.fixture
def engine():
    router = MagicMock()
    router.embed = AsyncMock(return_value=[[0.1] * 1536])
    return MemoryEngine(router)


@pytest.mark.asyncio
async def test_retrieve_with_scope(engine):
    rows = [
        {"id": 1, "memory_type": "semantic", "content": "global fact", "scope": "global", "confidence": 0.9, "metadata": {}, "created_at": "2024-01-01"},
        {"id": 2, "memory_type": "semantic", "content": "session fact", "scope": "session:1", "confidence": 0.85, "metadata": {}, "created_at": "2024-01-01"},
    ]
    fake_session = FakeSession(rows)

    with patch("src.core.memory_engine.async_session", return_value=fake_session):
        result = await engine.retrieve("test", scope="session:1")
        assert len(result) == 2
        scopes = [r["scope"] for r in result]
        assert "session:1" in scopes


@pytest.mark.asyncio
async def test_store_with_session(engine):
    fake_session = FakeSession([{"id": 99}])

    with patch("src.core.memory_engine.async_session", return_value=fake_session):
        mid = await engine.store(
            "episodic", "task executed",
            source_task_id=1, source_session_id=5,
            scope="session:5", confidence=0.95
        )
        assert mid == 99


@pytest.mark.asyncio
async def test_update_after_task_creates_all_types(engine):
    fake_session = FakeSession([{"id": 1}, {"id": 2}, {"id": 3}, {"id": 4}])

    with patch("src.core.memory_engine.async_session", return_value=fake_session):
        result = await engine.update_after_task(
            task_id=1, task_title="Test",
            tool_results=[{"tool": "file.write", "status": "success", "execution_time_ms": 100}],
            eval_score=95.0, session_id=3
        )
        assert result["episodic"] is not None
        assert result["performance"] is not None


@pytest.mark.asyncio
async def test_retrieve_fallback_keyword(engine):
    # embed returns empty -> fallback to keyword
    engine.router.embed = AsyncMock(return_value=[])
    rows = [
        {"id": 1, "memory_type": "procedural", "content": "how to fix bug", "scope": "global", "confidence": 0.9, "metadata": {}, "created_at": "2024-01-01"},
    ]
    fake_session = FakeSession(rows)

    with patch("src.core.memory_engine.async_session", return_value=fake_session):
        result = await engine.retrieve("fix bug", memory_types=["procedural"])
        assert len(result) == 1
        assert result[0]["content"] == "how to fix bug"
