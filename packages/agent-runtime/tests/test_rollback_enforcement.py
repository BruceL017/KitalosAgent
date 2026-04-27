"""Tests for rollback plan enforcement and high-risk tool blocking."""
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from src.services.task_worker import TaskWorker
from src.core.models import TaskStatus, EventType
from src.core.policy_engine import PermissionMode


@pytest.fixture
def worker():
    w = TaskWorker()
    w.router = MagicMock()
    w.router.load_from_db = AsyncMock()
    w.memory = MagicMock()
    w.memory.retrieve = AsyncMock(return_value=[])
    w.memory.update_after_task = AsyncMock(return_value={})
    w.skill = MagicMock()
    w.skill.get_active_skills = AsyncMock(return_value=[])
    w.skill.auto_evolve = AsyncMock(return_value={"status": "no_change"})
    w.policy = MagicMock()
    w.policy.evaluate = MagicMock(return_value={"allowed": True, "requires_approval": False, "reason": "test"})
    w.rollback = MagicMock()
    w.rollback.create_plan = AsyncMock(return_value=1)
    w.subagent = MagicMock()
    w.subagent.run_parallel = AsyncMock(return_value={"summary": "ok"})
    return w


@pytest.mark.asyncio
async def test_high_risk_tool_blocked_without_rollback_strategy(worker):
    """High-risk tools with only manual_compensation rollback strategy must be blocked."""
    from src.adapters.tool_registry import registry

    # Get a tool and temporarily set its risk_level to critical and rollback_strategy to manual_compensation
    tool = registry.get("github")
    original_risk = tool.risk_level
    original_strategy = tool.rollback_strategy
    tool.risk_level = "critical"
    tool.rollback_strategy = "manual_compensation"

    try:
        step = {"type": "tool_call", "tool": "github", "params": {"action": "read_issue", "owner": "test", "repo": "test"}}
        event_logger = MagicMock()
        event_logger.log = AsyncMock(return_value=1)

        result = await worker._execute_tool_step(1, step, PermissionMode.WORKSPACE_WRITE, event_logger)
        assert result["status"] == "failed"
        assert result.get("policy_blocked") is True
        assert "no concrete rollback strategy" in result["error"].lower()
    finally:
        tool.risk_level = original_risk
        tool.rollback_strategy = original_strategy


@pytest.mark.asyncio
async def test_tool_blocked_when_rollback_plan_empty(worker):
    """Tools that return empty rollback plans must be blocked."""
    from src.adapters.tool_registry import registry

    tool = registry.get("file.write")
    original_generate = tool.generate_rollback_plan

    async def empty_rollback(params, result):
        return {}

    tool.generate_rollback_plan = empty_rollback

    try:
        step = {"type": "tool_call", "tool": "file.write", "params": {"path": "/tmp/test.txt", "content": "hello"}}
        event_logger = MagicMock()
        event_logger.log = AsyncMock(return_value=1)

        # We need to also mock _record_tool_call and _update_tool_call to avoid DB issues
        with patch.object(worker, "_record_tool_call", new=AsyncMock(return_value=1)):
            with patch.object(worker, "_update_tool_call", new=AsyncMock()):
                result = await worker._execute_tool_step(1, step, PermissionMode.WORKSPACE_WRITE, event_logger)
                assert result["status"] == "failed"
                assert "rollback plan" in result["error"].lower()
    finally:
        tool.generate_rollback_plan = original_generate


@pytest.mark.asyncio
async def test_rollback_plan_created_for_successful_tool_call(worker):
    """Verify rollback plan is created after successful tool execution."""
    step = {"type": "tool_call", "tool": "file.write", "params": {"path": "/tmp/test.txt", "content": "hello"}}
    event_logger = MagicMock()
    event_logger.log = AsyncMock(return_value=1)

    with patch.object(worker, "_record_tool_call", new=AsyncMock(return_value=1)):
        with patch.object(worker, "_update_tool_call", new=AsyncMock()):
            with patch.object(worker.rollback, "create_plan", new=AsyncMock(return_value=42)) as mock_create:
                result = await worker._execute_tool_step(1, step, PermissionMode.WORKSPACE_WRITE, event_logger)
                assert result["status"] == "success"
                mock_create.assert_awaited_once()
