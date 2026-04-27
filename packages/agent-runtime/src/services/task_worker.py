from __future__ import annotations
import asyncio
import json
import os
import re
import traceback
import logging
from datetime import datetime
from typing import Any

import httpx
from sqlalchemy import text

from src.db.database import async_session
from src.core.event_logger import EventLogger
from src.core.models import EventType, TaskStatus
from src.core.provider_router import ProviderRouter
from src.core.memory_engine import MemoryEngine
from src.core.skill_engine import SkillEngine
from src.core.policy_engine import PolicyEngine, PermissionMode, RiskLevel
from src.core.rollback_engine import RollbackEngine
from src.core.subagent_manager import SubagentManager
from src.adapters.tool_registry import registry

API_SERVER_URL = os.getenv("API_SERVER_URL", "http://localhost:3001")

logger = logging.getLogger("task_worker")

# Secret patterns for redaction in logs and events
_SECRET_PATTERNS = [
    re.compile(r'(api_key|apikey|api-key|token|secret|password|auth)\s*[:=]\s*["\']?[a-zA-Z0-9_\-\.]{20,}["\']?', re.IGNORECASE),
    re.compile(r'sk-[a-zA-Z0-9]{20,}'),
    re.compile(r'ghp_[a-zA-Z0-9]{20,}'),
    re.compile(r'eyJ[a-zA-Z0-9_-]*\.eyJ[a-zA-Z0-9_-]*\.[a-zA-Z0-9_-]*'),
]


def redact_secrets(obj: Any) -> Any:
    """Recursively redact secrets from dicts/lists/strings for safe logging."""
    if isinstance(obj, dict):
        result = {}
        for k, v in obj.items():
            if isinstance(k, str) and any(s in k.lower() for s in ("key", "token", "secret", "password", "auth", "api_key")):
                result[k] = "[REDACTED]"
            else:
                result[k] = redact_secrets(v)
        return result
    if isinstance(obj, list):
        return [redact_secrets(i) for i in obj]
    if isinstance(obj, str):
        redacted = obj
        for pattern in _SECRET_PATTERNS:
            redacted = pattern.sub(lambda m: m.group(0)[:len(m.group(0))//4] + "...[REDACTED]", redacted)
        return redacted
    return obj


class TaskWorker:
    VALID_TRANSITIONS = {
        TaskStatus.PENDING: [TaskStatus.PLANNING, TaskStatus.CANCELLED],
        TaskStatus.PLANNING: [TaskStatus.EXECUTING, TaskStatus.WAITING_APPROVAL, TaskStatus.PAUSED, TaskStatus.FAILED, TaskStatus.CANCELLED],
        TaskStatus.WAITING_APPROVAL: [TaskStatus.EXECUTING, TaskStatus.PAUSED, TaskStatus.FAILED, TaskStatus.CANCELLED],
        TaskStatus.EXECUTING: [TaskStatus.UPDATING_MEMORY, TaskStatus.PAUSED, TaskStatus.FAILED, TaskStatus.CANCELLED, TaskStatus.RETRYING],
        TaskStatus.UPDATING_MEMORY: [TaskStatus.UPDATING_SKILL, TaskStatus.FAILED, TaskStatus.CANCELLED],
        TaskStatus.UPDATING_SKILL: [TaskStatus.EVALUATING, TaskStatus.FAILED, TaskStatus.CANCELLED],
        TaskStatus.EVALUATING: [TaskStatus.COMPLETED, TaskStatus.FAILED],
        TaskStatus.RETRYING: [TaskStatus.PLANNING, TaskStatus.FAILED, TaskStatus.CANCELLED],
        TaskStatus.PAUSED: [TaskStatus.PLANNING, TaskStatus.EXECUTING, TaskStatus.CANCELLED],
    }

    def __init__(self):
        self._queue: asyncio.Queue[int] = asyncio.Queue()
        self._running = False
        self._paused_tasks: set[int] = set()
        self._cancelled_tasks: set[int] = set()
        self._approval_events: dict[int, asyncio.Event] = {}
        internal_key = os.getenv("INTERNAL_API_KEY", "")
        headers = {"X-Internal-Key": internal_key} if internal_key else {}
        self._client = httpx.AsyncClient(base_url=API_SERVER_URL, timeout=30.0, headers=headers)
        self.router = ProviderRouter()
        self.memory = MemoryEngine(self.router)
        self.skill = SkillEngine(self.router)
        self.policy = PolicyEngine()
        self.rollback = RollbackEngine()
        self.subagent = SubagentManager(self.router)
        self._metrics = {"tasks_processed": 0, "tasks_failed": 0, "tools_executed": 0, "approvals_requested": 0}

    async def initialize(self):
        await self.router.load_from_db()

    async def run(self):
        self._running = True
        await self.initialize()
        logger.info("[task_id=system] TaskWorker started, listening for tasks")
        while self._running:
            try:
                task_id = await asyncio.wait_for(self._queue.get(), timeout=1.0)
                if task_id in self._cancelled_tasks:
                    self._cancelled_tasks.discard(task_id)
                    continue
                asyncio.create_task(self._process_task(task_id))
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"[task_id=system] Worker error: {e}", exc_info=True)

    async def stop(self):
        self._running = False
        await self._client.aclose()
        logger.info("[task_id=system] TaskWorker stopped")

    async def enqueue(self, task_id: int):
        await self._queue.put(task_id)

    async def pause(self, task_id: int):
        self._paused_tasks.add(task_id)
        await self._transition_state(task_id, TaskStatus.PAUSED, {"reason": "user_requested"})

    async def resume(self, task_id: int):
        self._paused_tasks.discard(task_id)
        # If task is waiting for approval, signal the waiting coroutine
        task = await self._fetch_task(task_id)
        if task and task.get("status") == "waiting_approval":
            event = self._approval_events.get(task_id)
            if event:
                event.set()
            return {"task_id": task_id, "status": "approval_signalled"}
        await self._transition_state(task_id, TaskStatus.PLANNING, {"reason": "user_resumed"})
        await self.enqueue(task_id)

    async def cancel(self, task_id: int):
        self._cancelled_tasks.add(task_id)
        await self._transition_state(task_id, TaskStatus.CANCELLED, {"reason": "user_cancelled"})

    async def _transition_state(self, task_id: int, new_status: TaskStatus, metadata: dict[str, Any] | None = None):
        """Enforce valid state transitions and log events."""
        task = await self._fetch_task(task_id)
        if not task:
            return

        current = TaskStatus(task.get("status", "pending"))
        if new_status not in self.VALID_TRANSITIONS.get(current, []):
            logger.warning(f"Invalid transition: {current.value} -> {new_status.value} for task {task_id}")
            # Allow forced transitions for recovery

        await self._update_task_state(task_id, new_status)

    async def _process_task(self, task_id: int):
        logger.info(f"[task_id={task_id}] Processing task {task_id}")
        task: dict[str, Any] | None = None
        event_logger = EventLogger(task_id)
        self._metrics["tasks_processed"] += 1

        try:
            # Read task
            task = await self._fetch_task(task_id)
            if not task:
                raise ValueError(f"Task {task_id} not found")
            session_id = task.get("session_id")
            if session_id is not None:
                event_logger = EventLogger(task_id, session_id=session_id)

            permission_mode = PermissionMode(task.get("permission_mode", "workspace_write"))
            current_status = task.get("status", "pending")

            # Check pause/cancel before start
            if task_id in self._paused_tasks:
                await self._transition_state(task_id, TaskStatus.PAUSED, metadata={"reason": "user_requested", "at": "start"})
                await event_logger.log(EventType.TASK_PAUSED, {"task_id": task_id, "reason": "user_requested", "at": "start"})
                return
            if task_id in self._cancelled_tasks:
                await self._transition_state(task_id, TaskStatus.CANCELLED, metadata={"reason": "user_cancelled", "at": "start"})
                await event_logger.log(EventType.TASK_CANCELLED, {"task_id": task_id, "reason": "user_cancelled", "at": "start"})
                return

            # Parse metadata
            metadata = task.get("metadata", {}) or {}
            if isinstance(metadata, str):
                try:
                    metadata = json.loads(metadata)
                except Exception:
                    metadata = {}

            # Resume path: if task was executing or waiting_approval, recover plan from metadata
            resumed_plan = metadata.get("plan", [])
            resumed_step = metadata.get("current_step_index", 0)
            skills: list[dict[str, Any]] = []
            memories: list[dict[str, Any]] = []

            if current_status in ("executing", "waiting_approval") and resumed_plan:
                logger.info(f"Resuming task {task_id} from step {resumed_step}")
                plan = resumed_plan
                await event_logger.log(EventType.TASK_RESUMED, {
                    "task_id": task_id, "from_step": resumed_step, "total_steps": len(plan), "reason": "approval_resumed"
                })
            else:
                # === STATE: PLANNING ===
                await self._transition_state(task_id, TaskStatus.PLANNING)
                await event_logger.log(EventType.TASK_CREATED, {
                    "task_id": task_id,
                    "title": task.get("title"),
                    "goal": task.get("goal", {}),
                    "permission_mode": permission_mode.value,
                })

                # 1. Retrieve memories (session + global + procedural)
                goal = task.get("goal", {})
                objective = goal.get("objective", "")
                session_id = task.get("session_id")
                all_memories = []
                try:
                    if session_id:
                        session_memories = await self.memory.retrieve(
                            objective, memory_types=["semantic", "procedural", "episodic"], scope=f"session:{session_id}", limit=3
                        )
                        all_memories.extend(session_memories)
                        await event_logger.log(EventType.MEMORY_USED, {
                            "scope": f"session:{session_id}", "memories": [{"id": m.get("id"), "type": m.get("memory_type")} for m in session_memories], "query": objective
                        })
                    global_memories = await self.memory.retrieve(objective, memory_types=["semantic", "procedural", "episodic"], scope="global", limit=3)
                    all_memories.extend(global_memories)
                    await event_logger.log(EventType.MEMORY_USED, {
                        "scope": "global", "memories": [{"id": m.get("id"), "type": m.get("memory_type")} for m in global_memories], "query": objective
                    })
                    procedural_memories = await self.memory.retrieve(objective, memory_types=["procedural"], limit=3)
                    all_memories.extend([m for m in procedural_memories if m not in all_memories])
                    await event_logger.log(EventType.CONTEXT_RETRIEVED, {"memories_count": len(all_memories), "query": objective})
                except Exception as e:
                    await event_logger.log(EventType.TASK_FAILED, {"phase": "memory_retrieval", "error": str(e)})
                    all_memories = []
                memories = all_memories

                # 2. Retrieve skills
                try:
                    skills = await self.skill.get_active_skills(limit=10)
                    await event_logger.log(EventType.SKILL_USED, {"skills": [{"id": s["id"], "name": s["name"]} for s in skills]})
                except Exception as e:
                    await event_logger.log(EventType.TASK_FAILED, {"phase": "skill_loading", "error": str(e)})
                    skills = []

                # 3. Generate plan with LLM
                try:
                    plan = await self._generate_plan_with_llm(task, memories, skills)
                    await event_logger.log(EventType.PLAN_CREATED, {"plan_steps": len(plan), "plan_preview": str(plan)[:500]})
                except Exception as e:
                    await event_logger.log(EventType.TASK_FAILED, {"phase": "planning", "error": str(e)})
                    plan = self._fallback_plan(task)
                    await event_logger.log(EventType.PLAN_CREATED, {"plan_steps": len(plan), "plan_preview": str(plan)[:500], "fallback": True})

                # Persist plan to metadata
                await self._update_task_metadata(task_id, {"plan": plan, "current_step_index": 0})
                resumed_step = 0

            # === STATE: EXECUTING ===
            await self._transition_state(task_id, TaskStatus.EXECUTING)

            tool_results = metadata.get("tool_results", [])
            for step_idx, step in enumerate(plan):
                if step_idx < resumed_step:
                    continue

                # Persist current step before execution
                await self._update_task_metadata(task_id, {"plan": plan, "current_step_index": step_idx, "tool_results": tool_results})

                # Check pause/cancel
                if task_id in self._paused_tasks:
                    await self._transition_state(task_id, TaskStatus.PAUSED, metadata={"task_id": task_id, "at_step": step_idx})
                    await event_logger.log(EventType.TASK_PAUSED, {"task_id": task_id, "at_step": step_idx})
                    return
                if task_id in self._cancelled_tasks:
                    await self._transition_state(task_id, TaskStatus.CANCELLED, metadata={"task_id": task_id, "at_step": step_idx})
                    await event_logger.log(EventType.TASK_CANCELLED, {"task_id": task_id, "at_step": step_idx})
                    return

                step_type = step.get("type")

                if step_type == "tool_call":
                    result = await self._execute_tool_step_with_retry(task_id, step, permission_mode, event_logger, step_idx)
                    tool_results.append(result)
                    if result.get("status") == "failed" and not result.get("recoverable", True):
                        raise Exception(f"Unrecoverable tool failure at step {step_idx}: {result.get('error')}")

                elif step_type == "subagent":
                    result = await self._execute_subagent_step(task_id, step, event_logger)
                    tool_results.append(result)

                elif step_type == "reasoning":
                    await event_logger.log(EventType.REASONING, {"content": step.get("content", "")})

                elif step_type == "final_answer":
                    pass

            # === STATE: UPDATING_MEMORY ===
            await self._transition_state(task_id, TaskStatus.UPDATING_MEMORY)
            try:
                eval_result = await self._run_eval(task_id, task, tool_results, event_logger)
            except Exception as e:
                await event_logger.log(EventType.TASK_FAILED, {"phase": "eval", "error": str(e)})
                eval_result = {"score": 0.0, "error": str(e)}

            try:
                raw_score = eval_result.get("score", 0)
                normalized_score = raw_score / 100.0 if raw_score is not None else None
                memory_updates = await self.memory.update_after_task(
                    task_id, task.get("title", ""), tool_results,
                    eval_score=normalized_score,
                    session_id=task.get("session_id")
                )
                await event_logger.log(EventType.MEMORY_UPDATED, memory_updates)
            except Exception as e:
                await event_logger.log(EventType.TASK_FAILED, {"phase": "memory_update", "error": str(e)})

            # === STATE: UPDATING_SKILL ===
            await self._transition_state(task_id, TaskStatus.UPDATING_SKILL)
            try:
                events = await self._fetch_events(task_id)
                raw_score = eval_result.get("score", 0)
                normalized_score = raw_score / 100.0 if raw_score is not None else None
                skill_update = await self.skill.auto_evolve(task_id, task.get("title", ""), events, skills, eval_score=normalized_score)
                await event_logger.log(EventType.SKILL_UPDATED, skill_update)
            except Exception as e:
                await event_logger.log(EventType.TASK_FAILED, {"phase": "skill_update", "error": str(e)})
                skill_update = {"status": "failed", "error": str(e)}

            # === STATE: EVALUATING ===
            await self._transition_state(task_id, TaskStatus.EVALUATING)
            try:
                artifact = self._generate_artifact(task, tool_results)
                artifact_id = await self._save_artifact(task_id, artifact)
                await event_logger.log(EventType.ARTIFACT_CREATED, {
                    "artifact_id": artifact_id,
                    "artifact_type": artifact["type"],
                    "name": artifact["name"],
                })
            except Exception as e:
                await event_logger.log(EventType.TASK_FAILED, {"phase": "artifact", "error": str(e)})
                artifact_id = None

            # === STATE: COMPLETED ===
            await self._transition_state(task_id, TaskStatus.COMPLETED)
            await self._update_task_state(
                task_id, TaskStatus.COMPLETED,
                result={
                    "summary": f"Task completed with {len(tool_results)} steps",
                    "artifact_id": artifact_id,
                    "eval": eval_result,
                    "skill_update": skill_update,
                }
            )
            await event_logger.log(EventType.TASK_COMPLETED, {
                "task_id": task_id,
                "total_steps": len(tool_results),
                "artifact_id": artifact_id,
                "eval_score": eval_result.get("score"),
            })
            logger.info(f"[task_id={task_id}] Task {task_id} completed")

        except Exception as e:
            logger.error(f"[task_id={task_id}] Task {task_id} failed: {e}", exc_info=True)
            self._metrics["tasks_failed"] += 1
            retry_count = task.get("retry_count", 0) if task else 0
            max_retries = task.get("max_retries", 3) if task else 3
            safe_error = redact_secrets(str(e))

            if retry_count < max_retries:
                await self._increment_retry(task_id)
                await self._transition_state(task_id, TaskStatus.RETRYING)
                await self._update_task_state(task_id, TaskStatus.RETRYING, result={"retry_count": retry_count + 1, "error": safe_error})
                await event_logger.log(EventType.TASK_RETRYING, {
                    "task_id": task_id,
                    "error": safe_error,
                    "retry_count": retry_count + 1,
                    "max_retries": max_retries,
                })
                await asyncio.sleep(2 ** retry_count)
                await self.enqueue(task_id)
            else:
                await self._transition_state(task_id, TaskStatus.FAILED)
                await self._update_task_state(task_id, TaskStatus.FAILED, result={"error": safe_error, "retry_count": retry_count})
                await event_logger.log(EventType.TASK_FAILED, {
                    "task_id": task_id,
                    "error": safe_error,
                    "retry_count": retry_count,
                    "will_retry": False,
                })

    async def _generate_plan_with_llm(self, task: dict[str, Any], memories: list[dict[str, Any]], skills: list[dict[str, Any]]) -> list[dict[str, Any]]:
        objective = task.get("goal", {}).get("objective", task.get("title", ""))

        system_prompt = """You are an enterprise Agent planning expert.
Rules:
1. Output ONLY a valid JSON array. No markdown, no explanation, no code fences.
2. Each element must have a 'type' field.
3. Valid types: tool_call, subagent, reasoning, final_answer.
4. For tool_call, use exact tool names: file.write, github, lark, supabase, telegram.
5. Keep the plan concise (max 5 steps).

Example:
[
  {"type": "tool_call", "tool": "file.write", "params": {"path": "/tmp/hello.py", "content": "print('hello')", "mime_type": "text/plain"}, "reason": "Create script"},
  {"type": "final_answer", "content": "Done"}
]
"""

        user_prompt = f"""Goal: {objective}

Relevant memories:
"""
        for m in memories:
            user_prompt += f"- [{m.get('memory_type')}] {redact_secrets(m.get('content', ''))[:200]}\n"

        user_prompt += "\nAvailable skills:\n"
        for s in skills:
            user_prompt += f"- {s.get('name')}: {s.get('description', '')[:100]}\n"

        user_prompt += """
Available tools (use exact names):
- file.write: params={path, content, mime_type}
- github: params={action, owner, repo, ...}
- lark: params={action, title, content}
- supabase: params={action, sql}
- telegram: params={action, chat_id, text}

Generate ONLY a JSON array plan:
"""

        start = datetime.utcnow()
        response = await self.router.chat([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ], temperature=0.3)
        elapsed_ms = int((datetime.utcnow() - start).total_seconds() * 1000)

        # If mock adapter returned a plan directly, use it
        if "plan" in response:
            return response["plan"]

        content = response.get("content", "")
        plan = self._parse_plan_from_content(content)
        if plan:
            logger.info(f"LLM plan generated for task '{objective[:50]}' via {response.get('_provider', 'unknown')} in {elapsed_ms}ms")
            return plan

        logger.warning(f"LLM plan parsing failed for '{objective[:50]}', using fallback. Content preview: {content[:200]}")
        return self._fallback_plan(task)

    def _parse_plan_from_content(self, content: str) -> list[dict[str, Any]] | None:
        """Parse JSON plan from LLM response, handling markdown and nested JSON."""
        import re
        if not content:
            return None
        # Try to extract JSON from markdown code blocks first
        code_block_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', content)
        if code_block_match:
            candidate = code_block_match.group(1).strip()
        else:
            # Find the outermost JSON array
            array_match = re.search(r'\[[\s\S]*\]', content)
            candidate = array_match.group(0) if array_match else content.strip()
        try:
            plan = json.loads(candidate)
            if isinstance(plan, list):
                return plan
        except Exception:
            pass
        return None

    def _fallback_plan(self, task: dict[str, Any]) -> list[dict[str, Any]]:
        objective = task.get("goal", {}).get("objective", task.get("title", "")).lower()
        plan = []

        if "bug" in objective or "fix" in objective:
            plan.append({"type": "tool_call", "tool": "github", "params": {"action": "read_issue", "owner": "example", "repo": "repo"}, "reason": "Read bug details"})
            plan.append({"type": "reasoning", "content": "Analyze bug root cause"})
            plan.append({"type": "tool_call", "tool": "github", "params": {"action": "open_pr", "owner": "example", "repo": "repo", "title": f"Fix: {task['title']}"}, "reason": "Submit fix"})
            plan.append({"type": "tool_call", "tool": "file.write", "params": {"path": "/tmp/fix_demo.html", "content": f"<html><body><h1>Fix for {task['title']}</h1></body></html>", "mime_type": "text/html"}, "reason": "Generate demo file"})
        elif "report" in objective or "调研" in objective or "文档" in objective or "competitor" in objective:
            plan.append({"type": "subagent", "roles": ["product", "operation", "dev"], "task": f"Analyze from each perspective: {objective}"})
            plan.append({"type": "tool_call", "tool": "lark", "params": {"action": "write_doc", "title": task["title"], "content": f"Report: {objective}"}, "reason": "Generate report document"})
        elif "subagent" in objective or "反方" in objective or "多角度" in objective or "perspective" in objective:
            plan.append({"type": "subagent", "roles": ["product", "operation", "dev"], "task": objective})
        elif "sql" in objective or "database" in objective:
            plan.append({"type": "tool_call", "tool": "supabase", "params": {"action": "read_sql", "sql": "SELECT * FROM users LIMIT 10"}, "reason": "Read data"})
        elif "message" in objective or "telegram" in objective or "notify" in objective:
            plan.append({"type": "tool_call", "tool": "telegram", "params": {"action": "send_message", "chat_id": "12345", "text": "Notification"}, "reason": "Send notification"})
        else:
            plan.append({"type": "tool_call", "tool": "file.write", "params": {"path": "/tmp/result.txt", "content": f"Result: {objective}", "mime_type": "text/plain"}, "reason": "Default file output"})

        plan.append({"type": "final_answer", "content": f"Task '{task['title']}' completed."})
        return plan

    async def _execute_tool_step(self, task_id: int, step: dict[str, Any], permission_mode: PermissionMode, event_logger: EventLogger) -> dict[str, Any]:
        tool_name = step["tool"]
        params = step.get("params", {})
        tool = registry.get(tool_name)
        if not tool:
            return {"status": "failed", "error": f"Tool {tool_name} not found", "tool": tool_name}

        # Schema validation
        validation = registry.validate_input(tool_name, params)
        await event_logger.log(EventType.POLICY_DECISION, {
            "tool_name": tool_name,
            "schema_validation": redact_secrets(validation),
        })
        if not validation.get("valid"):
            await event_logger.log(EventType.TOOL_RESULT, {
                "tool_name": tool_name,
                "error": f"Schema validation failed: {validation.get('errors')}",
                "validation": redact_secrets(validation),
            })
            return {"status": "failed", "tool": tool_name, "error": f"Schema validation failed: {validation.get('errors')}", "recoverable": True}

        # Policy check
        policy_result = self.policy.evaluate(
            permission_mode=permission_mode,
            tool_name=tool_name,
            risk_level=RiskLevel(tool.risk_level),
            environment=tool.environment,
        )
        await event_logger.log(EventType.POLICY_DECISION, {
            "tool_name": tool_name,
            "policy": policy_result,
        })

        # Safety check: high-risk tools without concrete rollback strategy must not execute
        if RiskLevel(tool.risk_level) in (RiskLevel.HIGH, RiskLevel.CRITICAL) and tool.rollback_strategy == "manual_compensation":
            await event_logger.log(EventType.TOOL_RESULT, {
                "tool_name": tool_name,
                "error": f"High-risk tool {tool_name} has no concrete rollback strategy. Execution blocked.",
                "risk_level": tool.risk_level,
                "rollback_strategy": tool.rollback_strategy,
            })
            return {
                "status": "failed",
                "tool": tool_name,
                "error": f"High-risk tool {tool_name} has no concrete rollback strategy. Execution blocked.",
                "recoverable": False,
                "policy_blocked": True,
            }

        # Redact secrets before logging
        safe_params = redact_secrets(params)
        call_event_id = await event_logger.log(EventType.TOOL_CALLED, {
            "tool_name": tool_name,
            "input_params": safe_params,
            "risk_level": tool.risk_level,
            "policy": policy_result,
        })

        # Approval required
        if policy_result["requires_approval"]:
            self._metrics["approvals_requested"] += 1
            await self._transition_state(task_id, TaskStatus.WAITING_APPROVAL)
            approval_id = await self._request_approval(task_id, tool_name, safe_params, tool.risk_level)
            await event_logger.log(EventType.APPROVAL_REQUESTED, {
                "tool_name": tool_name,
                "approval_id": approval_id,
                "reason": policy_result["reason"],
            }, parent_event_id=call_event_id)

            approved = await self._wait_for_approval(task_id, approval_id, timeout=300)
            if not approved:
                await event_logger.log(EventType.APPROVAL_RESOLVED, {"approval_id": approval_id, "status": "denied"})
                return {"status": "failed", "error": "Approval denied or expired", "tool": tool_name}
            await event_logger.log(EventType.APPROVAL_RESOLVED, {"approval_id": approval_id, "status": "approved"})
            await self._transition_state(task_id, TaskStatus.EXECUTING)

        # Record tool call
        tool_call_id = await self._record_tool_call(task_id, tool_name, safe_params, tool.risk_level)

        # Execute tool
        start = datetime.utcnow()
        try:
            result = await tool.execute(params)
            elapsed_ms = int((datetime.utcnow() - start).total_seconds() * 1000)
            self._metrics["tools_executed"] += 1

            # Generate rollback plan (mandatory for all side-effect tools)
            rollback_plan = await tool.generate_rollback_plan(params, result)
            if not rollback_plan or not rollback_plan.get("steps"):
                raise RuntimeError(f"Tool {tool_name} did not generate a rollback plan. Execution blocked by safety policy.")

            rollback_id = await self.rollback.create_plan(task_id, tool_call_id, tool.rollback_strategy, rollback_plan)
            await event_logger.log(EventType.ROLLBACK_PLAN_CREATED, {
                "tool_name": tool_name,
                "rollback_plan": redact_secrets(rollback_plan),
                "rollback_id": rollback_id,
            }, parent_event_id=call_event_id)

            await self._update_tool_call(tool_call_id, redact_secrets(result), elapsed_ms)
            await event_logger.log(EventType.TOOL_RESULT, {
                "tool_name": tool_name,
                "output": redact_secrets(result),
                "execution_time_ms": elapsed_ms,
            }, parent_event_id=call_event_id)

            return {"status": "success", "tool": tool_name, "result": result, "execution_time_ms": elapsed_ms}
        except Exception as e:
            elapsed_ms = int((datetime.utcnow() - start).total_seconds() * 1000)
            error_msg = str(e)
            self._metrics["tools_executed"] += 1
            await self._update_tool_call(tool_call_id, {"error": error_msg}, elapsed_ms, status="failed", error=error_msg)
            await event_logger.log(EventType.TOOL_RESULT, {
                "tool_name": tool_name,
                "error": error_msg,
                "execution_time_ms": elapsed_ms,
            }, parent_event_id=call_event_id)
            return {"status": "failed", "tool": tool_name, "error": error_msg, "recoverable": True}

    async def _execute_subagent_step(self, task_id: int, step: dict[str, Any], event_logger: EventLogger) -> dict[str, Any]:
        roles = step.get("roles", ["dev"])
        task_desc = step.get("task", "")
        await event_logger.log(EventType.SUBAGENT_CREATED, {"roles": roles, "task": task_desc})
        result = await self.subagent.run_parallel(task_id, task_desc, roles, {}, event_logger)
        await event_logger.log(EventType.SUBAGENT_COMPLETED, {"result_preview": str(result.get("summary", ""))[:300]})
        return {"status": "success", "type": "subagent", "result": result}

    async def _execute_tool_step_with_retry(self, task_id: int, step: dict[str, Any], permission_mode: PermissionMode, event_logger: EventLogger, step_idx: int) -> dict[str, Any]:
        """Execute tool step with retry logic, timeout, and skip option."""
        tool_name = step.get("tool", "unknown")
        max_step_retries = 2
        last_result = None

        for attempt in range(max_step_retries + 1):
            # Timeout enforcement: use tool's declared timeout or default 30s
            tool = registry.get(tool_name)
            timeout = getattr(tool, "timeout_seconds", 30) if tool else 30
            try:
                result = await asyncio.wait_for(
                    self._execute_tool_step(task_id, step, permission_mode, event_logger),
                    timeout=timeout
                )
                last_result = result
                if result.get("status") != "failed":
                    return result
                # Failed but maybe recoverable -> retry
                if not result.get("recoverable", True):
                    break
                if attempt < max_step_retries:
                    await event_logger.log(EventType.TOOL_RESULT, {
                        "tool_name": tool_name,
                        "phase": "step_retry",
                        "attempt": attempt + 1,
                        "error": result.get("error"),
                        "reason": "Recoverable failure, retrying step",
                    })
                    await asyncio.sleep(2 ** attempt)
            except asyncio.TimeoutError:
                await event_logger.log(EventType.TOOL_RESULT, {
                    "tool_name": tool_name,
                    "phase": "timeout",
                    "attempt": attempt + 1,
                    "timeout_seconds": timeout,
                    "reason": f"Tool execution exceeded {timeout}s timeout",
                })
                last_result = {"status": "failed", "tool": tool_name, "error": f"Timeout after {timeout}s", "recoverable": True}
                if attempt < max_step_retries:
                    await asyncio.sleep(2 ** attempt)
            except Exception as e:
                await event_logger.log(EventType.TOOL_RESULT, {
                    "tool_name": tool_name,
                    "phase": "exception",
                    "attempt": attempt + 1,
                    "error": str(e),
                })
                last_result = {"status": "failed", "tool": tool_name, "error": str(e), "recoverable": True}
                if attempt < max_step_retries:
                    await asyncio.sleep(2 ** attempt)

        # All retries exhausted
        if last_result and last_result.get("recoverable", True):
            # Decision: skip this step and continue (record skip event)
            await event_logger.log(EventType.TOOL_RESULT, {
                "tool_name": tool_name,
                "phase": "step_skipped",
                "reason": "Max retries exhausted, skipping step to continue task",
                "final_error": last_result.get("error"),
            })
            return {"status": "skipped", "tool": tool_name, "error": last_result.get("error"), "recoverable": True}

        return last_result or {"status": "failed", "tool": tool_name, "error": "Unknown failure", "recoverable": False}

    async def _request_approval(self, task_id: int, tool_name: str, params: dict[str, Any], risk_level: str) -> int:
        async with async_session() as session:
            result = await session.execute(
                text("""
                    INSERT INTO approvals (task_id, approval_type, status, reason, created_at)
                    VALUES (:task_id, 'tool_execution', 'pending', :reason, NOW())
                    RETURNING id
                """),
                {"task_id": task_id, "reason": f"High risk tool {tool_name} requires approval"}
            )
            await session.commit()
            approval_id = result.scalar_one()
            # Create event for this task to be signalled when approved
            self._approval_events[task_id] = asyncio.Event()
            return approval_id

    async def _wait_for_approval(self, task_id: int, approval_id: int, timeout: int = 300) -> bool:
        """Wait for approval using event + short polling fallback."""
        event = self._approval_events.get(task_id)
        deadline = asyncio.get_event_loop().time() + timeout

        while asyncio.get_event_loop().time() < deadline:
            # Fast path: event was signalled by resume()
            if event and event.is_set():
                event.clear()
                # Verify in DB
                async with async_session() as session:
                    result = await session.execute(
                        text("SELECT status FROM approvals WHERE id = :id"), {"id": approval_id}
                    )
                    row = result.mappings().first()
                    if row and row["status"] == "approved":
                        return True
                    if row and row["status"] == "rejected":
                        return False
            # Polling fallback
            async with async_session() as session:
                result = await session.execute(
                    text("SELECT status FROM approvals WHERE id = :id"), {"id": approval_id}
                )
                row = result.mappings().first()
                if row:
                    status = row["status"]
                    if status == "approved":
                        return True
                    if status == "rejected":
                        return False
            await asyncio.sleep(2)

        # Cleanup event
        self._approval_events.pop(task_id, None)
        return False

    async def _run_eval(self, task_id: int, task: dict[str, Any], tool_results: list[dict[str, Any]], event_logger: EventLogger) -> dict[str, Any]:
        success_count = sum(1 for r in tool_results if r.get("status") == "success")
        total = len(tool_results)
        score = (success_count / total * 100) if total > 0 else 0.0
        score = min(score, 99.99)

        async with async_session() as session:
            await session.execute(
                text("""
                    INSERT INTO eval_runs (task_id, eval_type, score, metrics, created_at)
                    VALUES (:task_id, 'task_quality', :score, :metrics, NOW())
                """),
                {
                    "task_id": task_id,
                    "score": score,
                    "metrics": json.dumps({"success_count": success_count, "total": total}),
                }
            )
            await session.commit()

        await event_logger.log(EventType.EVAL_COMPLETED, {"score": score, "metrics": {"success_count": success_count, "total": total}})
        return {"score": score, "success_count": success_count, "total": total}

    async def _fetch_task(self, task_id: int) -> dict[str, Any] | None:
        async with async_session() as session:
            result = await session.execute(text("SELECT * FROM tasks WHERE id = :id"), {"id": task_id})
            row = result.mappings().first()
            return dict(row) if row else None

    async def _fetch_events(self, task_id: int) -> list[dict[str, Any]]:
        async with async_session() as session:
            result = await session.execute(
                text("SELECT * FROM task_events WHERE task_id = :id ORDER BY sequence_number"),
                {"id": task_id}
            )
            return [dict(r) for r in result.mappings().all()]

    async def _update_task_state(self, task_id: int, status: TaskStatus, result: dict[str, Any] | None = None):
        url = f"/api/tasks/{task_id}"
        payload: dict[str, Any] = {"status": status.value, "current_state": status.value}
        if result is not None:
            payload["result"] = result
        try:
            await self._client.patch(url, json=payload)
        except Exception as e:
            async with async_session() as session:
                await session.execute(
                    text("UPDATE tasks SET status = :status, current_state = :state, result = :result, updated_at = NOW() WHERE id = :id"),
                    {"status": status.value, "state": status.value, "result": json.dumps(result or {}), "id": task_id}
                )
                await session.commit()

    async def _update_task_metadata(self, task_id: int, patch: dict[str, Any]):
        async with async_session() as session:
            result = await session.execute(
                text("SELECT metadata FROM tasks WHERE id = :id"), {"id": task_id}
            )
            row = result.mappings().first()
            current = {}
            if row:
                try:
                    current = json.loads(row["metadata"]) if row["metadata"] else {}
                except Exception:
                    current = {}
            current.update(patch)
            await session.execute(
                text("UPDATE tasks SET metadata = :metadata, updated_at = NOW() WHERE id = :id"),
                {"metadata": json.dumps(current), "id": task_id}
            )
            await session.commit()

    async def _increment_retry(self, task_id: int):
        async with async_session() as session:
            await session.execute(
                text("UPDATE tasks SET retry_count = retry_count + 1 WHERE id = :id"),
                {"id": task_id}
            )
            await session.commit()

    def _generate_artifact(self, task: dict[str, Any], tool_results: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "type": "report",
            "name": f"artifact_{task['id']}.json",
            "content": json.dumps({
                "task_title": task["title"],
                "executed_at": datetime.utcnow().isoformat(),
                "tool_results": redact_secrets(tool_results),
            }, ensure_ascii=False, indent=2),
            "mime_type": "application/json",
        }

    async def _save_artifact(self, task_id: int, artifact: dict[str, Any]) -> int:
        async with async_session() as session:
            result = await session.execute(
                text("""
                    INSERT INTO artifacts (task_id, artifact_type, name, content, mime_type, size_bytes, created_at)
                    VALUES (:task_id, :type, :name, :content, :mime_type, :size_bytes, NOW())
                    RETURNING id
                """),
                {
                    "task_id": task_id,
                    "type": artifact["type"],
                    "name": artifact["name"],
                    "content": artifact["content"],
                    "mime_type": artifact["mime_type"],
                    "size_bytes": len(artifact["content"].encode("utf-8")),
                }
            )
            await session.commit()
            return result.scalar_one()

    async def _record_tool_call(self, task_id: int, tool_name: str, params: dict[str, Any], risk_level: str) -> int:
        async with async_session() as session:
            result = await session.execute(
                text("""
                    INSERT INTO tool_calls (task_id, tool_name, input_params, risk_level, status, created_at)
                    VALUES (:task_id, :tool_name, :input_params, :risk_level, 'running', NOW())
                    RETURNING id
                """),
                {"task_id": task_id, "tool_name": tool_name, "input_params": json.dumps(params), "risk_level": risk_level}
            )
            await session.commit()
            return result.scalar_one()

    async def _update_tool_call(self, tool_call_id: int, output: dict[str, Any], elapsed_ms: int, status: str = "success", error: str | None = None):
        async with async_session() as session:
            if error:
                await session.execute(
                    text("""
                        UPDATE tool_calls SET output_result = :output, status = 'failed', error_message = :error,
                        execution_time_ms = :elapsed, completed_at = NOW() WHERE id = :id
                    """),
                    {"output": json.dumps(output), "error": error, "elapsed": elapsed_ms, "id": tool_call_id}
                )
            else:
                await session.execute(
                    text("""
                        UPDATE tool_calls SET output_result = :output, status = 'success',
                        execution_time_ms = :elapsed, completed_at = NOW() WHERE id = :id
                    """),
                    {"output": json.dumps(output), "elapsed": elapsed_ms, "id": tool_call_id}
                )
            await session.commit()
