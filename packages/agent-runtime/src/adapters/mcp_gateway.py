from __future__ import annotations
import json
import os
from typing import Any

from sqlalchemy import text
from src.db.database import async_session


class MCPGatewayAdapter:
    name = "mcp_gateway"
    risk_level = "medium"
    environment = "test"
    rollback_strategy = "manual_compensation"

    async def list_tools(self, params: dict[str, Any]) -> dict[str, Any]:
        server_id = params.get("server_id")
        async with async_session() as session:
            if server_id:
                result = await session.execute(
                    text("SELECT * FROM mcp_servers WHERE id = :id AND is_active = TRUE"),
                    {"id": server_id}
                )
            else:
                result = await session.execute(text("SELECT * FROM mcp_servers WHERE is_active = TRUE"))
            rows = result.mappings().all()
            servers = []
            for r in rows:
                server = dict(r)
                for sensitive_field in ("env", "command", "args", "auth_config"):
                    server.pop(sensitive_field, None)
                servers.append(server)
            return {"servers": servers, "count": len(servers)}

    async def validate_manifest(self, server_id: int | None, tool_name: str) -> dict[str, Any]:
        """Validate that a tool is whitelisted for the given MCP server."""
        if not server_id:
            return {"valid": False, "error": "server_id is required"}
        async with async_session() as session:
            result = await session.execute(
                text("SELECT capabilities FROM mcp_servers WHERE id = :id AND is_active = TRUE"),
                {"id": server_id}
            )
            row = result.mappings().first()
            if not row:
                return {"valid": False, "error": "MCP server not found or inactive"}

            capabilities = dict(row).get("capabilities") or {}
            if isinstance(capabilities, str):
                import json
                try:
                    capabilities = json.loads(capabilities)
                except Exception:
                    capabilities = {}

            allowed_tools = capabilities.get("allowed_tools", capabilities.get("tools", []))
            if tool_name not in allowed_tools:
                return {"valid": False, "error": f"Tool '{tool_name}' not in server whitelist"}

            risk_level = capabilities.get("risk_level", "medium")
            rollback_strategy = capabilities.get("rollback_strategy")
            if risk_level in ("high", "critical") and not rollback_strategy:
                return {"valid": False, "error": f"High-risk server lacks rollback_strategy"}

            return {"valid": True, "risk_level": risk_level, "rollback_strategy": rollback_strategy, "allowed_tools": allowed_tools}

    async def call_tool(self, params: dict[str, Any]) -> dict[str, Any]:
        server_id = params.get("server_id")
        tool_name = params.get("tool_name", "")
        tool_params = params.get("params", {})

        # Security check
        validation = await self.validate_manifest(server_id, tool_name)
        if not validation.get("valid"):
            return {"error": validation["error"], "blocked": True, "mock": True}

        async with async_session() as session:
            result = await session.execute(
                text("SELECT * FROM mcp_servers WHERE id = :id AND is_active = TRUE"),
                {"id": server_id}
            )
            row = result.mappings().first()
            if not row:
                return {"error": "MCP server not found or inactive", "mock": True}

            server = dict(row)
            # MVP: 记录调用但不实际执行外部 MCP
            return {
                "mock": True,
                "server_name": server.get("name"),
                "tool_name": tool_name,
                "params": tool_params,
                "note": "MCP execution requires external server connection. Result mocked for v0.1.",
            }

    async def register_server(self, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name", "")
        server_type = params.get("server_type", "sse")
        endpoint = params.get("endpoint", "")
        async with async_session() as session:
            result = await session.execute(
                text("""
                    INSERT INTO mcp_servers (name, server_type, endpoint, is_active, created_at, updated_at)
                    VALUES (:name, :type, :endpoint, TRUE, NOW(), NOW())
                    ON CONFLICT (name) DO UPDATE SET
                        server_type = EXCLUDED.server_type,
                        endpoint = EXCLUDED.endpoint,
                        updated_at = NOW()
                    RETURNING id
                """),
                {"name": name, "type": server_type, "endpoint": endpoint}
            )
            await session.commit()
            return {"server_id": result.scalar_one(), "name": name, "status": "registered"}

    async def execute(self, params: dict[str, Any]) -> dict[str, Any]:
        action = params.get("action", "call_tool")
        if action == "call_tool":
            return await self.call_tool(params)
        elif action == "list_tools":
            return await self.list_tools(params)
        elif action == "register_server":
            return await self.register_server(params)
        else:
            return {"error": f"Unknown action: {action}"}

    async def generate_rollback_plan(self, params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        return {
            "strategy": "manual_compensation",
            "steps": ["Review MCP tool execution logs", "Contact MCP server admin if state mutation occurred"],
        }
