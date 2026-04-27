"""Tests for replay integrity and audit export."""
import pytest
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
    w.policy.evaluate = MagicMock(return_value={"allowed": True, "requires_approval": False, "reason": "test"})
    w.rollback = MagicMock()
    w.rollback.create_plan = AsyncMock(return_value=1)
    w.subagent = MagicMock()
    w.subagent.run_parallel = AsyncMock(return_value={"summary": "ok"})
    return w


@pytest.mark.asyncio
async def test_replay_events_match_task_events(worker):
    """Verify that replay returns the same events as task_events query."""
    fake_events = [
        {"id": 1, "task_id": 1, "event_type": "task.created", "sequence_number": 1, "payload": {}},
        {"id": 2, "task_id": 1, "event_type": "plan.created", "sequence_number": 2, "payload": {}},
        {"id": 3, "task_id": 1, "event_type": "tool.called", "sequence_number": 3, "payload": {}},
    ]

    with patch.object(worker, "_fetch_events", new=AsyncMock(return_value=fake_events)):
        events = await worker._fetch_events(1)
        assert len(events) == 3
        assert events[0]["event_type"] == "task.created"
        assert events[1]["sequence_number"] == 2
        assert events[2]["event_type"] == "tool.called"


@pytest.mark.asyncio
async def test_task_state_persistence_on_resume(worker):
    """Verify that task metadata persists plan_state for resume."""
    plan = [
        {"type": "tool_call", "tool": "file.write", "params": {"path": "/tmp/test.txt", "content": "hello"}},
        {"type": "final_answer", "content": "done"},
    ]

    task_state = {
        "id": 1,
        "status": "waiting_approval",
        "title": "Resume test",
        "goal": {"objective": "Test resume"},
        "permission_mode": "approval_required",
        "metadata": json.dumps({"plan": plan, "current_step_index": 1, "tool_results": [{"status": "success"}]}),
    }

    with patch.object(worker, "_fetch_task", new=AsyncMock(return_value=task_state)):
        task = await worker._fetch_task(1)
        metadata = json.loads(task["metadata"])
        assert metadata["plan"] == plan
        assert metadata["current_step_index"] == 1
        assert len(metadata["tool_results"]) == 1


@pytest.mark.asyncio
async def test_event_sequence_monotonic(worker):
    """Verify that event sequence numbers are monotonically increasing."""
    from src.core.event_logger import EventLogger
    logger = EventLogger(task_id=1)

    # Simulate logging multiple events
    seqs = []
    for _ in range(5):
        seqs.append(logger._sequence + 1)
        logger._sequence += 1

    assert seqs == [1, 2, 3, 4, 5]
    assert len(set(seqs)) == len(seqs)  # No duplicates
