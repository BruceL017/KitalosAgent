"""Tests for audit event querying and export."""
import pytest
import json
from unittest.mock import AsyncMock, MagicMock, patch

from src.core.audit_engine import AuditExporter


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
def exporter():
    return AuditExporter()


@pytest.mark.asyncio
async def test_audit_query_by_risk_level(exporter):
    rows = [
        {"id": 1, "task_id": 1, "event_type": "tool.called", "payload": {"risk_level": "high", "tool_name": "file.write"}, "sequence_number": 1, "created_at": "2024-01-01"},
        {"id": 2, "task_id": 1, "event_type": "tool.called", "payload": {"risk_level": "low", "tool_name": "github"}, "sequence_number": 2, "created_at": "2024-01-01"},
    ]
    fake_session = FakeSession(rows)
    with patch("src.core.audit_engine.async_session", return_value=fake_session):
        events = await exporter.query_events({"risk_level": "high"})
        assert len(events) == 2
        assert all("event_type" in e for e in events)


@pytest.mark.asyncio
async def test_audit_query_by_tool_name(exporter):
    rows = [
        {"id": 1, "task_id": 1, "event_type": "tool.called", "payload": {"tool_name": "github"}, "sequence_number": 1, "created_at": "2024-01-01"},
    ]
    fake_session = FakeSession(rows)
    with patch("src.core.audit_engine.async_session", return_value=fake_session):
        events = await exporter.query_events({"tool_name": "github"})
        assert len(events) == 1


@pytest.mark.asyncio
async def test_audit_export_json_format(exporter):
    rows = [
        {"id": 1, "task_id": 1, "event_type": "tool.called", "payload": {"tool_name": "github"}, "sequence_number": 1, "created_at": "2024-01-01"},
    ]
    fake_session = FakeSession(rows)
    with patch("src.core.audit_engine.async_session", return_value=fake_session):
        export = await exporter.export_json({"tool_name": "github"})
        data = json.loads(export)
        assert "exported_at" in data
        assert "count" in data
        assert isinstance(data["events"], list)


@pytest.mark.asyncio
async def test_audit_event_contains_trace_info(exporter):
    rows = [
        {"id": 1, "task_id": 42, "event_type": "tool.called", "payload": {"trace_id": "trace-123"}, "sequence_number": 1, "created_at": "2024-01-01"},
    ]
    fake_session = FakeSession(rows)
    with patch("src.core.audit_engine.async_session", return_value=fake_session):
        events = await exporter.query_events({})
        assert len(events) == 1
        assert events[0]["task_id"] == 42
        payload = events[0]["payload"]
        if isinstance(payload, str):
            payload = json.loads(payload)
        assert payload.get("trace_id") == "trace-123"
