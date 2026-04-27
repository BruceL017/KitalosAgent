from __future__ import annotations
import os
import json
from typing import Any
import uuid


class LarkAdapter:
    """Mock Lark/Feishu adapter. Does not call real Lark API. Returns stable mock responses."""
    name = "lark"
    risk_level = "low"
    environment = "test"
    rollback_strategy = "revert_version"
    owner = "enterprise-agent"
    input_schema = {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["write_doc", "create_task", "send_message"]},
            "title": {"type": "string"},
            "content": {"type": "string"},
            "summary": {"type": "string"},
            "receive_id": {"type": "string"},
            "msg_type": {"type": "string"},
        },
        "required": ["action"]
    }
    output_schema = {
        "type": "object",
        "properties": {
            "mock": {"type": "boolean"},
            "doc_url": {"type": "string"},
            "task_id": {"type": "string"},
            "message_id": {"type": "string"},
        }
    }
    timeout_seconds = 30

    def __init__(self):
        self.app_id = os.getenv("LARK_APP_ID", "")
        self.app_secret = os.getenv("LARK_APP_SECRET", "")

    async def write_doc(self, params: dict[str, Any]) -> dict[str, Any]:
        title = params.get("title", "Untitled")
        content = params.get("content", "")
        doc_token = uuid.uuid4().hex[:8]
        return {
            "mock": True,
            "doc_url": f"https://mock-lark.example.com/doc/{doc_token}",
            "title": title,
            "word_count": len(content),
            "doc_token": doc_token,
        }

    async def create_task(self, params: dict[str, Any]) -> dict[str, Any]:
        summary = params.get("summary", "New Task")
        task_id = f"task_{uuid.uuid4().hex[:8]}"
        return {
            "mock": True,
            "task_id": task_id,
            "summary": summary,
            "status": "open",
        }

    async def send_message(self, params: dict[str, Any]) -> dict[str, Any]:
        receive_id = params.get("receive_id", "")
        content = params.get("content", "")
        msg_type = params.get("msg_type", "text")
        message_id = f"msg_{uuid.uuid4().hex[:8]}"
        return {
            "mock": True,
            "message_id": message_id,
            "receive_id": receive_id,
            "content_preview": content[:100],
            "msg_type": msg_type,
        }

    async def execute(self, params: dict[str, Any]) -> dict[str, Any]:
        action = params.get("action", "write_doc")
        method = getattr(self, action, None)
        if method:
            return await method(params)
        return {"error": f"Unknown action: {action}", "mock": True}

    async def generate_rollback_plan(self, params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        action = params.get("action", "")
        if action == "write_doc":
            return {"strategy": "revert_version", "steps": [f"Restore doc history: {result.get('doc_url', 'unknown')}"]}
        if action == "send_message":
            return {"strategy": "send_correction", "steps": ["Send correction message or recall if within time limit"]}
        return {"strategy": "manual_compensation", "steps": ["Manual cleanup via Lark admin"]}
