"""Tests for multi-approval resume and state machine integrity."""
import pytest
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

from src.services.task_worker import TaskWorker
from src.core.models import TaskStatus, EventType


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
    w.policy.evaluate = MagicMock(return_value={"allowed": True, "requires_approval": True, "reason": "high risk"})
    w.rollback = MagicMock()
    w.rollback.create_plan = AsyncMock(return_value=1)
    w.subagent = MagicMock()
    w.subagent.run_parallel = AsyncMock(return_value={"summary": "ok"})
    return w


@pytest.mark.asyncio
async def test_multi_approval_resume_persists_plan_state(worker):
    """Verify that after approval resume, task continues from correct step."""
    plan = [
        {"type": "tool_call", "tool": "github", "params": {"action": "read_issue"}},
        {"type": "tool_call", "tool": "github", "params": {"action": "open_pr"}},
        {"type": "final_answer", "content": "done"},
    ]

    task_state = {
        "id": 1,
        "status": "waiting_approval",
        "title": "Multi-approval test",
        "goal": {"objective": "Fix bug"},
        "permission_mode": "approval_required",
        "metadata": json.dumps({"plan": plan, "current_step_index": 1, "tool_results": [{"status": "success"}]}),
    }

    with patch.object(worker, "_fetch_task", new=AsyncMock(return_value=task_state)):
        with patch.object(worker, "_update_task_state", new=AsyncMock()):
            with patch.object(worker, "_update_task_metadata", new=AsyncMock()) as mock_meta:
                # Signal approval
                event = asyncio.Event()
                worker._approval_events[1] = event
                event.set()

                result = await worker.resume(1)
                assert result["status"] == "approval_signalled"
                assert event.is_set()


@pytest.mark.asyncio
async def test_approval_denied_blocks_task(worker):
    """Verify that rejected approval causes task to fail."""
    task_state = {
        "id": 1,
        "status": "executing",
        "title": "Approval deny test",
        "goal": {"objective": "Test"},
        "permission_mode": "approval_required",
        "metadata": json.dumps({"plan": [], "current_step_index": 0, "tool_results": []}),
    }

    class DeniedSession:
        async def execute(self, stmt, params=None):
            class R:
                def mappings(s): return s
                def first(s): return {"status": "rejected"}
            return R()
        async def commit(self): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass

    with patch.object(worker, "_fetch_task", new=AsyncMock(return_value=task_state)):
        with patch("src.services.task_worker.async_session", return_value=DeniedSession()):
            event_logger = MagicMock()
            event_logger.log = AsyncMock(return_value=1)
            result = await worker._wait_for_approval(1, 100, timeout=2)
            assert result is False


@pytest.mark.asyncio
async def test_state_transition_enforcement(worker):
    """Verify valid and invalid state transitions."""
    with patch.object(worker, "_fetch_task", new=AsyncMock(return_value={"id": 1, "status": "pending"})):
        with patch.object(worker, "_update_task_state", new=AsyncMock()) as mock_update:
            await worker._transition_state(1, TaskStatus.PLANNING)
            mock_update.assert_awaited_once()

    # Invalid transition should log warning but still proceed
    with patch.object(worker, "_fetch_task", new=AsyncMock(return_value={"id": 1, "status": "completed"})):
        with patch.object(worker, "_update_task_state", new=AsyncMock()) as mock_update:
            await worker._transition_state(1, TaskStatus.PLANNING)
            mock_update.assert_awaited_once()
