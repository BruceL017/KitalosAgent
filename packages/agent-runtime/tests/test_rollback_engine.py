"""Tests for Rollback Engine"""
import pytest
import asyncio
from src.core.rollback_engine import RollbackEngine


@pytest.mark.asyncio
async def test_rollback_strategies():
    engine = RollbackEngine()
    
    # Test revert_commit strategy
    result = await engine.execute_rollback_mock("revert_commit", {"commit_hash": "abc123"})
    assert result["success"] is True
    assert any("abc123" in step for step in result["steps_executed"])

    # Test reverse_sql strategy
    result = await engine.execute_rollback_mock("reverse_sql", {"reverse_sql": "DELETE FROM users WHERE id=1"})
    assert result["success"] is True
    assert any("reverse SQL" in step for step in result["steps_executed"])

    # Test revert_version strategy
    result = await engine.execute_rollback_mock("revert_version", {"doc_url": "https://example.com/doc"})
    assert result["success"] is True

    # Test delete_message strategy
    result = await engine.execute_rollback_mock("delete_message", {"message_id": "msg123"})
    assert result["success"] is True

    # Test manual_compensation strategy
    result = await engine.execute_rollback_mock("manual_compensation", {"compensation_task": "Fix data"})
    assert result["success"] is True

    # Test unknown strategy
    result = await engine.execute_rollback_mock("unknown", {})
    assert result["success"] is True
    assert any("Generic compensation" in step for step in result["steps_executed"])
