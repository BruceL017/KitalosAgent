import pytest
import json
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
        return self._rows[0]["id"] if self._rows and "id" in self._rows[0] else 1


class FakeSession:
    def __init__(self, rows=None):
        self._rows = rows or []
        self.committed = False
        self.queries = []

    async def execute(self, stmt, params=None):
        self.queries.append((str(stmt), params))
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
    return SkillEngine(router)


@pytest.mark.asyncio
async def test_rollback_skill(engine):
    fake_session = FakeSession([])
    with patch("src.core.skill_engine.async_session", return_value=fake_session):
        success = await engine.rollback_skill(1, 2)
        assert success is True
        # Should have executed 3 UPDATE statements
        assert len(fake_session.queries) == 3
        assert fake_session.committed


@pytest.mark.asyncio
async def test_get_active_skills(engine):
    rows = [
        {"id": 1, "name": "bug_fix", "description": "Fix bugs", "category": "dev", "current_version": 2, "content": {"steps": ["a"]}, "version_number": 2},
    ]
    fake_session = FakeSession(rows)
    with patch("src.core.skill_engine.async_session", return_value=fake_session):
        skills = await engine.get_active_skills(limit=10)
        assert len(skills) == 1
        assert skills[0]["name"] == "bug_fix"
