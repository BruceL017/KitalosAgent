from __future__ import annotations
import os
from typing import Any


class SupabaseAdapter:
    """Mock Supabase adapter. Does not call real Supabase API. Returns stable mock responses."""
    name = "supabase"
    risk_level = "high"
    environment = "test"
    rollback_strategy = "reverse_sql"
    owner = "enterprise-agent"
    input_schema = {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["read_sql", "execute_test_sql", "request_production_sql_approval", "generate_reverse_sql"]},
            "sql": {"type": "string"},
            "environment": {"type": "string", "enum": ["test", "production"]},
        },
        "required": ["action"]
    }
    output_schema = {
        "type": "object",
        "properties": {
            "mock": {"type": "boolean"},
            "rows_affected": {"type": "integer"},
            "result": {"type": "array"},
        }
    }
    timeout_seconds = 60

    def __init__(self):
        self.url = os.getenv("SUPABASE_URL", "")
        self.key = os.getenv("SUPABASE_SERVICE_KEY", "")

    async def read_sql(self, params: dict[str, Any]) -> dict[str, Any]:
        sql = params.get("sql", "SELECT 1")
        return {
            "mock": True,
            "result": [{"id": 1, "name": "mock_user", "email": "mock@example.com"}],
            "sql_preview": sql[:200],
            "rows_returned": 1,
        }

    async def execute_test_sql(self, params: dict[str, Any]) -> dict[str, Any]:
        sql = params.get("sql", "SELECT 1")
        return {
            "mock": True,
            "rows_affected": 0,
            "result": [{"status": "executed"}],
            "sql_preview": sql[:200],
            "environment": "test",
        }

    async def request_production_sql_approval(self, params: dict[str, Any]) -> dict[str, Any]:
        sql = params.get("sql", "")
        return {
            "mock": True,
            "approval_required": True,
            "reason": "Production SQL execution requires approval",
            "sql_preview": sql[:200],
            "environment": "production",
        }

    async def generate_reverse_sql(self, params: dict[str, Any]) -> dict[str, Any]:
        sql = params.get("sql", "")
        reverse_sql = "-- Manual rollback required"
        sql_upper = sql.strip().upper()
        if sql_upper.startswith("INSERT"):
            reverse_sql = f"-- DELETE FROM target_table WHERE condition_based_on_insert"
        elif sql_upper.startswith("UPDATE"):
            reverse_sql = f"-- UPDATE target_table SET original_values WHERE condition"
        elif sql_upper.startswith("DELETE"):
            reverse_sql = f"-- INSERT INTO target_table SELECT * FROM backup_or_log"
        return {
            "mock": True,
            "reverse_sql": reverse_sql,
            "original_sql": sql[:200],
        }

    async def execute(self, params: dict[str, Any]) -> dict[str, Any]:
        action = params.get("action", "read_sql")
        method = getattr(self, action, None)
        if method:
            return await method(params)
        return {"error": f"Unknown action: {action}", "mock": True}

    async def generate_rollback_plan(self, params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        sql = params.get("sql", "")
        reverse_sql = "-- Manual rollback required"
        sql_upper = sql.strip().upper()
        if sql_upper.startswith("INSERT"):
            reverse_sql = "-- DELETE FROM table WHERE condition"
        elif sql_upper.startswith("UPDATE"):
            reverse_sql = "-- UPDATE table SET original_values WHERE condition"
        elif sql_upper.startswith("DELETE"):
            reverse_sql = "-- INSERT INTO table SELECT * FROM backup"

        return {
            "strategy": "reverse_sql",
            "steps": ["Execute reverse SQL transaction", "Verify data consistency"],
            "reverse_sql": reverse_sql,
            "original_sql": sql[:200],
        }
