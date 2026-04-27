"""Tests for rollback dry-run and execute lifecycle."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.core.rollback_engine import RollbackEngine
from src.core.event_logger import EventLogger
from src.core.models import EventType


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
    return RollbackEngine()


@pytest.mark.asyncio
async def test_rollback_dry_run_returns_plan(engine):
    rows = [{"id": 1, "strategy": "reverse_sql", "plan_payload": '{"reverse_sql": "DELETE FROM users WHERE id=1"}'}]
    fake_session = FakeSession(rows)
    with patch("src.core.rollback_engine.async_session", return_value=fake_session):
        plan = await engine.dry_run(1)
        assert plan["dry_run"] is True
        assert plan["status"] == "planned"
        assert "reverse SQL" in plan["steps"][0]
        assert not fake_session.committed


@pytest.mark.asyncio
async def test_rollback_execute_updates_status(engine):
    rows = [{"id": 1, "strategy": "snapshot", "plan_payload": '{"snapshot_path": "/tmp/snap"}'}]
    fake_session = FakeSession(rows)
    with patch("src.core.rollback_engine.async_session", return_value=fake_session):
        result = await engine.execute_rollback(1)
        assert result["success"] is True
        assert fake_session.committed


@pytest.mark.asyncio
async def test_rollback_execute_creates_event(engine):
    rows = [{"id": 1, "strategy": "revert_commit", "plan_payload": '{"commit_hash": "abc123"}'}]
    fake_session = FakeSession(rows)
    logger = MagicMock(spec=EventLogger)
    logger.log = AsyncMock(return_value=1)
    with patch("src.core.rollback_engine.async_session", return_value=fake_session):
        result = await engine.execute_rollback(1, logger=logger)
        assert result["success"] is True
        logger.log.assert_awaited_once()
        args = logger.log.await_args
        assert args[0][0] == EventType.ROLLBACK_EXECUTED


@pytest.mark.asyncio
async def test_rollback_skill_version(engine):
    rows = [{"id": 1}]
    fake_session = FakeSession(rows)
    with patch("src.core.rollback_engine.async_session", return_value=fake_session):
        with patch("src.core.skill_engine.async_session", return_value=fake_session):
            result = await engine.rollback_skill_version(1, 1)
            assert result["success"] is True
            assert result["skill_id"] == 1
            assert result["version"] == 1
