from __future__ import annotations
import json
from typing import Any
from datetime import datetime
from sqlalchemy import text

from src.db.database import async_session


class AuditExporter:
    async def query_events(self, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        filters = filters or {}
        async with async_session() as session:
            conditions = []
            params: dict[str, Any] = {}

            if "risk_level" in filters:
                conditions.append("payload->>'risk_level' = :risk_level")
                params["risk_level"] = filters["risk_level"]

            if "tool_name" in filters:
                conditions.append("payload->>'tool_name' = :tool_name")
                params["tool_name"] = filters["tool_name"]

            sql = "SELECT * FROM task_events"
            if conditions:
                sql += " WHERE " + " AND ".join(conditions)
            sql += " ORDER BY created_at DESC"

            if "limit" in filters:
                sql += " LIMIT :limit"
                params["limit"] = filters["limit"]

            result = await session.execute(text(sql), params)
            return [dict(r) for r in result.mappings().all()]

    async def export_json(self, filters: dict[str, Any] | None = None) -> str:
        events = await self.query_events(filters)
        return json.dumps({
            "exported_at": datetime.utcnow().isoformat(),
            "count": len(events),
            "events": events,
        }, ensure_ascii=False, default=str)
