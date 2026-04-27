import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from src.services.task_worker import TaskWorker
from src.core.models import TaskStatus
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
async def test_execute_tool_step_with_retry_success_on_second_attempt(worker):
    step = {"type": "tool_call", "tool": "file.write", "params": {"path": "/tmp/test.txt", "content": "hello"}}
    
    call_count = 0
    async def side_effect(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return {"status": "failed", "tool": "file.write", "error": "temp error", "recoverable": True}
        return {"status": "success", "tool": "file.write", "result": {"mock": True}}

    logger = MagicMock()
    logger.log = AsyncMock(return_value=1)
    with patch.object(worker, "_execute_tool_step", side_effect=side_effect):
        result = await worker._execute_tool_step_with_retry(1, step, PermissionMode.WORKSPACE_WRITE, logger, 0)
        assert result["status"] == "success"
        assert call_count == 2


@pytest.mark.asyncio
async def test_execute_tool_step_with_retry_skips_after_max_retries(worker):
    step = {"type": "tool_call", "tool": "file.write", "params": {"path": "/tmp/test.txt", "content": "hello"}}
    
    async def always_fail(*args, **kwargs):
        return {"status": "failed", "tool": "file.write", "error": "persistent error", "recoverable": True}

    logger = MagicMock()
    logger.log = AsyncMock(return_value=1)
    with patch.object(worker, "_execute_tool_step", side_effect=always_fail):
        result = await worker._execute_tool_step_with_retry(1, step, PermissionMode.WORKSPACE_WRITE, logger, 0)
        assert result["status"] == "skipped"


@pytest.mark.asyncio
async def test_execute_tool_step_with_retry_unrecoverable_fails_immediately(worker):
    step = {"type": "tool_call", "tool": "file.write", "params": {"path": "/tmp/test.txt", "content": "hello"}}
    
    async def unrecoverable(*args, **kwargs):
        return {"status": "failed", "tool": "file.write", "error": "fatal", "recoverable": False}

    with patch.object(worker, "_execute_tool_step", side_effect=unrecoverable):
        result = await worker._execute_tool_step_with_retry(1, step, PermissionMode.WORKSPACE_WRITE, MagicMock(), 0)
        assert result["status"] == "failed"
        assert result["recoverable"] is False
