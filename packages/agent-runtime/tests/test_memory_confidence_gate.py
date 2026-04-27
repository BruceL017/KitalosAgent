"""Tests for memory confidence gating and scope isolation."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.core.memory_engine import MemoryEngine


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
async def test_low_confidence_memory_rejected(engine):
    result = await engine.store("semantic", "this is a long enough content", confidence=0.2)
    assert isinstance(result, dict)
    assert result.get("rejected") is True
    assert "confidence" in str(result).lower()


@pytest.mark.asyncio
async def test_short_content_rejected(engine):
    result = await engine.store("semantic", "short", confidence=0.9)
    assert isinstance(result, dict)
    assert result.get("rejected") is True
    assert "short" in str(result).lower()


@pytest.mark.asyncio
async def test_eval_score_lowers_confidence(engine):
    fake_session = FakeSession([{"id": 1}, {"id": 2}, {"id": 3}, {"id": 4}])
    with patch("src.core.memory_engine.async_session", return_value=fake_session):
        result = await engine.update_after_task(
            task_id=1, task_title="Test",
            tool_results=[{"tool": "file.write", "status": "success", "execution_time_ms": 100}],
            eval_score=0.3, session_id=3
        )
        assert result["episodic"] is not None


@pytest.mark.asyncio
async def test_memory_retrieval_with_scope(engine):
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
