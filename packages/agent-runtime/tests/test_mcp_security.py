"""Tests for MCP gateway security boundaries."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.adapters.mcp_gateway import MCPGatewayAdapter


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
def gateway():
    return MCPGatewayAdapter()


@pytest.mark.asyncio
async def test_mcp_call_without_whitelist_blocked(gateway):
    server = {
        "id": 1,
        "name": "test_server",
        "capabilities": '{"tools": ["allowed_tool"]}',
        "is_active": True,
    }
    fake_session = FakeSession([server])
    with patch("src.adapters.mcp_gateway.async_session", return_value=fake_session):
        result = await gateway.call_tool({"server_id": 1, "tool_name": "forbidden_tool", "params": {}})
        assert result.get("blocked") is True
        assert "whitelist" in result["error"].lower()


@pytest.mark.asyncio
async def test_mcp_high_risk_without_rollback_blocked(gateway):
    server = {
        "id": 1,
        "name": "risky_server",
        "capabilities": '{"tools": ["dangerous_tool"], "risk_level": "high"}',
        "is_active": True,
    }
    fake_session = FakeSession([server])
    with patch("src.adapters.mcp_gateway.async_session", return_value=fake_session):
        result = await gateway.call_tool({"server_id": 1, "tool_name": "dangerous_tool", "params": {}})
        assert result.get("blocked") is True
        assert "rollback" in result["error"].lower()


@pytest.mark.asyncio
async def test_mcp_manifest_validation(gateway):
    server = {
        "id": 1,
        "name": "test_server",
        "capabilities": '{"tools": ["tool_a", "tool_b"], "risk_level": "low"}',
        "is_active": True,
    }
    fake_session = FakeSession([server])
    with patch("src.adapters.mcp_gateway.async_session", return_value=fake_session):
        valid = await gateway.validate_manifest(1, "tool_a")
        assert valid["valid"] is True
        assert "tool_a" in valid.get("allowed_tools", [])

        invalid = await gateway.validate_manifest(1, "tool_c")
        assert invalid["valid"] is False
