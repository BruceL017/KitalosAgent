"""Tests for skill version diff and auto-evolve gating."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.core.skill_engine import SkillEngine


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
    router.chat = AsyncMock(return_value={"content": '{"proposed_changes": "test", "confidence": 0.8}'})
    return SkillEngine(router)


@pytest.mark.asyncio
async def test_version_diff_detects_changes(engine):
    rows = [
        {"version_number": 1, "content": '{"steps": ["a", "b"], "recommended_tools": ["t1"], "risk_hints": ["r1"]}'},
        {"version_number": 2, "content": '{"steps": ["a", "c"], "recommended_tools": ["t1", "t2"], "risk_hints": ["r1", "r2"]}'},
    ]
    fake_session = FakeSession(rows)
    with patch("src.core.skill_engine.async_session", return_value=fake_session):
        diff = await engine.get_version_diff(1, 1, 2)
        assert diff["has_changes"] is True
        assert "steps" in diff["changed_fields"]


@pytest.mark.asyncio
async def test_auto_evolve_eval_gate(engine):
    existing_skills = [{"id": 1, "name": "test_skill", "current_version": 1, "content": {}}]
    result = await engine.auto_evolve(1, "Test", [], existing_skills, eval_score=0.5)
    assert result["status"] == "proposal"
    assert "eval_score" in result.get("reason", "")
    assert result.get("new_version_id") is None


@pytest.mark.asyncio
async def test_rollback_skill_version(engine):
    rows = [{"id": 1}]
    fake_session = FakeSession(rows)
    with patch("src.core.skill_engine.async_session", return_value=fake_session):
        success = await engine.rollback_skill(1, 1)
        assert success is True
