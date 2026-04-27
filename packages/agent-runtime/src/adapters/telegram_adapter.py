from __future__ import annotations
import os
from typing import Any
import uuid


class TelegramAdapter:
    """Mock Telegram adapter. Does not call real Telegram API. Returns stable mock responses."""
    name = "telegram"
    risk_level = "low"
    environment = "test"
    rollback_strategy = "manual_compensation"
    owner = "enterprise-agent"
    input_schema = {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["send_message", "edit_or_compensate_message"]},
            "chat_id": {"type": "string"},
            "text": {"type": "string"},
            "message_id": {"type": "string"},
        },
        "required": ["action"]
    }
    output_schema = {
        "type": "object",
        "properties": {
            "mock": {"type": "boolean"},
            "message_id": {"type": "string"},
            "chat_id": {"type": "string"},
        }
    }
    timeout_seconds = 30

    def __init__(self):
        self.bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "")

    async def send_message(self, params: dict[str, Any]) -> dict[str, Any]:
        chat_id = params.get("chat_id", "")
        text = params.get("text", "")
        message_id = f"msg_{uuid.uuid4().hex[:8]}"
        return {
            "mock": True,
            "message_id": message_id,
            "chat_id": chat_id,
            "text_preview": text[:100],
        }

    async def edit_or_compensate_message(self, params: dict[str, Any]) -> dict[str, Any]:
        message_id = params.get("message_id", "")
        new_text = params.get("text", "")
        return {
            "mock": True,
            "message_id": message_id,
            "action": "compensated",
            "new_text_preview": new_text[:100],
        }

    async def execute(self, params: dict[str, Any]) -> dict[str, Any]:
        action = params.get("action", "send_message")
        method = getattr(self, action, None)
        if method:
            return await method(params)
        return {"error": f"Unknown action: {action}", "mock": True}

    async def generate_rollback_plan(self, params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        return {
            "strategy": "delete_message",
            "steps": ["Attempt to delete message if within 48h", "Otherwise send correction message"],
            "message_id": result.get("message_id", "unknown"),
        }
