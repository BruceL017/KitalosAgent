from __future__ import annotations
from pydantic import BaseModel, Field
from typing import Any, Optional
from datetime import datetime
from enum import Enum


class TaskStatus(str, Enum):
    PENDING = "pending"
    PLANNING = "planning"
    WAITING_APPROVAL = "waiting_approval"
    EXECUTING = "executing"
    UPDATING_MEMORY = "updating_memory"
    UPDATING_SKILL = "updating_skill"
    EVALUATING = "evaluating"
    RETRYING = "retrying"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class EventType(str, Enum):
    TASK_CREATED = "task.created"
    CONTEXT_RETRIEVED = "context.retrieved"
    MEMORY_USED = "memory.used"
    SKILL_USED = "skill.used"
    PLAN_CREATED = "plan.created"
    APPROVAL_REQUESTED = "approval.requested"
    APPROVAL_RESOLVED = "approval.resolved"
    TOOL_CALLED = "tool.called"
    TOOL_RESULT = "tool.result"
    ARTIFACT_CREATED = "artifact.created"
    ROLLBACK_PLAN_CREATED = "rollback.plan_created"
    MEMORY_UPDATED = "memory.updated"
    SKILL_UPDATED = "skill.updated"
    EVAL_COMPLETED = "eval.completed"
    TASK_COMPLETED = "task.completed"
    TASK_FAILED = "task.failed"
    TASK_PAUSED = "task.paused"
    TASK_RESUMED = "task.resumed"
    TASK_CANCELLED = "task.cancelled"
    TASK_RETRYING = "task.retrying"
    SUBAGENT_CREATED = "subagent.created"
    SUBAGENT_COMPLETED = "subagent.completed"
    REASONING = "reasoning"
    PROVIDER_SELECTED = "provider.selected"
    PROVIDER_FALLBACK = "provider.fallback"
    POLICY_DECISION = "policy.decision"
    ROLLBACK_EXECUTED = "rollback.executed"


class TaskGoal(BaseModel):
    objective: str
    parameters: dict[str, Any] = Field(default_factory=dict)


class TaskContext(BaseModel):
    memories: list[dict[str, Any]] = Field(default_factory=list)
    skills: list[dict[str, Any]] = Field(default_factory=list)
    tools_available: list[str] = Field(default_factory=list)


class ToolCallRequest(BaseModel):
    tool_name: str
    input_params: dict[str, Any] = Field(default_factory=dict)
    risk_level: str = "low"
    environment: str = "test"


class ToolCallResult(BaseModel):
    tool_name: str
    status: str
    output: Any
    error: Optional[str] = None
    execution_time_ms: int = 0


class AgentMessage(BaseModel):
    role: str  # system, developer, user, assistant, tool
    content: str = ""
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    tool_call_id: Optional[str] = None
    name: Optional[str] = None


class ProviderConfig(BaseModel):
    provider: str
    api_key_encrypted: str
    base_url: Optional[str] = None
    default_model: Optional[str] = None
    priority: int = 0
    is_active: bool = True
    config: dict[str, Any] = Field(default_factory=dict)
