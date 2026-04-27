from __future__ import annotations
import json
import os
import re
from decimal import Decimal
from typing import Any, Optional
from datetime import datetime
from sqlalchemy import text
import redis.asyncio as aioredis


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o: Any) -> Any:
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def _dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, cls=_DecimalEncoder)

from src.db.database import async_session
from src.core.models import EventType

# Secret patterns for redaction
_SECRET_PATTERNS = [
    re.compile(r'(api_key|apikey|api-key|token|secret|password|auth)\s*[:=]\s*["\']?[a-zA-Z0-9_\-\.]{20,}["\']?', re.IGNORECASE),
    re.compile(r'sk-[a-zA-Z0-9]{20,}'),
    re.compile(r'ghp_[a-zA-Z0-9]{20,}'),
    re.compile(r'eyJ[a-zA-Z0-9_-]*\.eyJ[a-zA-Z0-9_-]*\.[a-zA-Z0-9_-]*'),
]


def _redact_secrets(obj: Any) -> Any:
    """Recursively redact secrets from dicts/lists/strings."""
    if isinstance(obj, dict):
        result = {}
        for k, v in obj.items():
            if isinstance(k, str) and any(s in k.lower() for s in ("key", "token", "secret", "password", "auth", "api_key")):
                result[k] = "[REDACTED]"
            else:
                result[k] = _redact_secrets(v)
        return result
    if isinstance(obj, list):
        return [_redact_secrets(i) for i in obj]
    if isinstance(obj, str):
        redacted = obj
        for pattern in _SECRET_PATTERNS:
            redacted = pattern.sub(lambda m: m.group(0)[:len(m.group(0))//4] + "...[REDACTED]", redacted)
        return redacted
    return obj


import uuid


class EventLogger:
    def __init__(self, task_id: int, session_id: int | None = None):
        self.task_id = task_id
        self.session_id = session_id
        self._sequence = 0
        self._parent_stack: list[int] = []
        self._trace_id = str(uuid.uuid4())

    async def log(
        self,
        event_type: EventType,
        payload: dict[str, Any],
        parent_event_id: Optional[int] = None
    ) -> int:
        self._sequence += 1
        seq = self._sequence

        if parent_event_id is None and self._parent_stack:
            parent_event_id = self._parent_stack[-1]

        # Inject context into payload
        enriched_payload = dict(payload)
        enriched_payload.setdefault("task_id", self.task_id)
        if self.session_id is not None:
            enriched_payload.setdefault("session_id", self.session_id)
        enriched_payload.setdefault("trace_id", self._trace_id)

        # Redact secrets before persistence
        safe_payload = _redact_secrets(enriched_payload)

        async with async_session() as session:
            result = await session.execute(
                text("""
                    INSERT INTO task_events (task_id, event_type, payload, sequence_number, parent_event_id, created_at)
                    VALUES (:task_id, :event_type, :payload, :seq, :parent_id, NOW())
                    RETURNING id
                """),
                {
                    "task_id": self.task_id,
                    "event_type": event_type.value,
                    "payload": _dumps(safe_payload),
                    "seq": seq,
                    "parent_id": parent_event_id,
                }
            )
            await session.commit()
            event_id = result.scalar_one()

        # Publish to Redis
        try:
            r = aioredis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379"))
            await r.publish("task:events", _dumps({
                "task_id": self.task_id,
                "event_type": event_type.value,
                "sequence_number": seq,
                "payload": safe_payload,
            }))
            await r.aclose()
        except Exception:
            pass

        return event_id

    def push_parent(self, event_id: int):
        self._parent_stack.append(event_id)

    def pop_parent(self):
        if self._parent_stack:
            self._parent_stack.pop()
