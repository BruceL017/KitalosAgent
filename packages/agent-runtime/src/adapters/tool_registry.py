from __future__ import annotations
from typing import Any
from abc import ABC, abstractmethod

from src.adapters.github_adapter import GitHubAdapter
from src.adapters.lark_adapter import LarkAdapter
from src.adapters.supabase_adapter import SupabaseAdapter
from src.adapters.telegram_adapter import TelegramAdapter
from src.adapters.mcp_gateway import MCPGatewayAdapter

try:
    from jsonschema import validate, ValidationError
except ImportError:
    validate = None
    ValidationError = Exception


class ToolAdapter(ABC):
    name: str = ""
    risk_level: str = "low"
    environment: str = "test"
    rollback_strategy: str = "manual_compensation"
    owner: str = "system"
    input_schema: dict[str, Any] = {}
    output_schema: dict[str, Any] = {}
    timeout_seconds: int = 30

    @abstractmethod
    async def execute(self, params: dict[str, Any]) -> dict[str, Any]:
        ...

    @abstractmethod
    async def generate_rollback_plan(self, params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        ...


class MockFileAdapter(ToolAdapter):
    name = "file.write"
    risk_level = "low"
    environment = "test"
    rollback_strategy = "snapshot"
    owner = "system"
    input_schema = {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "content": {"type": "string"},
            "mime_type": {"type": "string"},
        },
        "required": ["path", "content"]
    }
    output_schema = {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "size_bytes": {"type": "integer"},
        }
    }
    timeout_seconds = 10

    async def execute(self, params: dict[str, Any]) -> dict[str, Any]:
        path = params.get("path", "/tmp/mock.txt")
        content = params.get("content", "")
        return {
            "path": path,
            "size_bytes": len(content.encode("utf-8")),
            "mime_type": params.get("mime_type", "text/plain"),
            "mock": True,
        }

    async def generate_rollback_plan(self, params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        return {
            "strategy": "snapshot",
            "steps": [f"Restore file {result.get('path', 'unknown')} from snapshot"],
        }


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, Any] = {}

    def register(self, adapter: Any):
        self._tools[adapter.name] = adapter

    def get(self, name: str) -> Any | None:
        return self._tools.get(name)

    def validate_input(self, name: str, params: dict[str, Any]) -> dict[str, Any]:
        """Validate tool input params against registered jsonschema.
        Returns {'valid': True} or {'valid': False, 'errors': [...]}
        """
        tool = self._tools.get(name)
        if not tool:
            return {"valid": False, "errors": [f"Tool {name} not found"]}
        schema = getattr(tool, "input_schema", {})
        if not schema:
            return {"valid": True}
        if validate is None:
            return {"valid": True, "note": "jsonschema not installed, skipping validation"}
        try:
            validate(instance=params, schema=schema)
            return {"valid": True}
        except ValidationError as e:
            return {"valid": False, "errors": [e.message], "schema_path": list(e.schema_path)}
        except Exception as e:
            return {"valid": False, "errors": [str(e)]}

    def list_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "name": t.name,
                "risk_level": t.risk_level,
                "environment": t.environment,
                "rollback_strategy": t.rollback_strategy,
                "owner": getattr(t, "owner", "system"),
                "input_schema": getattr(t, "input_schema", {}),
                "output_schema": getattr(t, "output_schema", {}),
                "timeout_seconds": getattr(t, "timeout_seconds", 30),
            }
            for t in self._tools.values()
        ]

    def get_manifest(self, name: str) -> dict[str, Any] | None:
        tool = self._tools.get(name)
        if not tool:
            return None
        return {
            "name": tool.name,
            "risk_level": tool.risk_level,
            "environment": tool.environment,
            "rollback_strategy": tool.rollback_strategy,
            "owner": getattr(tool, "owner", "system"),
            "input_schema": getattr(tool, "input_schema", {}),
            "output_schema": getattr(tool, "output_schema", {}),
            "timeout_seconds": getattr(tool, "timeout_seconds", 30),
            "approval_required": tool.risk_level in ("high", "critical") or tool.environment == "production",
        }


# Global registry
registry = ToolRegistry()
registry.register(MockFileAdapter())
registry.register(GitHubAdapter())
registry.register(LarkAdapter())
registry.register(SupabaseAdapter())
registry.register(TelegramAdapter())
registry.register(MCPGatewayAdapter())
