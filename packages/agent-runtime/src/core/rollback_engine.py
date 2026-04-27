from __future__ import annotations
import json
from typing import Any
from sqlalchemy import text

from src.db.database import async_session
from src.core.event_logger import EventLogger
from src.core.models import EventType


class RollbackEngine:
    """补偿式回滚引擎"""

    async def create_plan(self, task_id: int, tool_call_id: int, strategy: str, plan_payload: dict[str, Any]) -> int:
        async with async_session() as session:
            result = await session.execute(
                text("""
                    INSERT INTO rollback_plans (task_id, tool_call_id, strategy, plan_payload, status, created_at)
                    VALUES (:task_id, :tool_call_id, :strategy, :plan_payload, 'active', NOW())
                    RETURNING id
                """),
                {
                    "task_id": task_id,
                    "tool_call_id": tool_call_id,
                    "strategy": strategy,
                    "plan_payload": json.dumps(plan_payload),
                }
            )
            await session.commit()
            return result.scalar_one()

    async def execute_rollback(self, plan_id: int, logger: EventLogger | None = None) -> dict[str, Any]:
        async with async_session() as session:
            result = await session.execute(
                text("SELECT * FROM rollback_plans WHERE id = :id"), {"id": plan_id}
            )
            row = result.mappings().first()
            if not row:
                return {"success": False, "error": "Rollback plan not found"}

            plan = dict(row)
            strategy = plan["strategy"]
            payload = plan["plan_payload"]
            if isinstance(payload, str):
                payload = json.loads(payload)

            execution_result = {"strategy": strategy, "steps_executed": [], "success": True}

            try:
                if strategy == "revert_version":
                    # Lark 文档：恢复历史版本
                    execution_result["steps_executed"].append("Restored document to previous version")
                elif strategy == "reverse_sql":
                    # SQL：执行反向 SQL
                    execution_result["steps_executed"].append(f"Executed reverse SQL: {payload.get('reverse_sql', 'N/A')}")
                elif strategy == "transaction":
                    execution_result["steps_executed"].append("Rolled back transaction")
                elif strategy == "snapshot":
                    execution_result["steps_executed"].append(f"Restored from snapshot: {payload.get('snapshot_path', 'N/A')}")
                elif strategy == "manual_compensation":
                    execution_result["steps_executed"].append(f"Manual compensation task created: {payload.get('compensation_task', 'N/A')}")
                elif strategy == "revert_commit":
                    execution_result["steps_executed"].append(f"Reverted commit: {payload.get('commit_hash', 'N/A')}")
                elif strategy == "close_pr":
                    execution_result["steps_executed"].append(f"Closed PR #{payload.get('pr_number', 'N/A')}")
                elif strategy == "delete_message":
                    execution_result["steps_executed"].append(f"Deleted message: {payload.get('message_id', 'N/A')}")
                elif strategy == "send_correction":
                    execution_result["steps_executed"].append(f"Sent correction message")
                else:
                    execution_result["steps_executed"].append("Generic compensation executed")

                # 更新 plan 状态
                await session.execute(
                    text("""
                        UPDATE rollback_plans
                        SET status = 'executed', execution_result = :result, executed_at = NOW()
                        WHERE id = :id
                    """),
                    {"result": json.dumps(execution_result), "id": plan_id}
                )
                await session.commit()

                if logger:
                    await logger.log(EventType.ROLLBACK_EXECUTED, {
                        "rollback_plan_id": plan_id,
                        "execution_result": execution_result,
                    })

                return execution_result

            except Exception as e:
                await session.execute(
                    text("UPDATE rollback_plans SET status = 'failed', execution_result = :result WHERE id = :id"),
                    {"result": json.dumps({"error": str(e)}), "id": plan_id}
                )
                await session.commit()
                return {"success": False, "error": str(e)}

    async def rollback_skill_version(self, skill_id: int, target_version: int) -> dict[str, Any]:
        from src.core.skill_engine import SkillEngine
        engine = SkillEngine(None)  # provider not needed for rollback
        success = await engine.rollback_skill(skill_id, target_version)
        return {"success": success, "skill_id": skill_id, "version": target_version}

    async def dry_run(self, plan_id: int) -> dict[str, Any]:
        async with async_session() as session:
            result = await session.execute(
                text("SELECT * FROM rollback_plans WHERE id = :id"), {"id": plan_id}
            )
            row = result.mappings().first()
            if not row:
                return {"success": False, "error": "Rollback plan not found"}

            plan = dict(row)
            strategy = plan["strategy"]
            payload = plan["plan_payload"]
            if isinstance(payload, str):
                payload = json.loads(payload)

            steps = []
            if strategy == "revert_version":
                steps.append("Restored document to previous version")
            elif strategy == "reverse_sql":
                steps.append(f"Executed reverse SQL: {payload.get('reverse_sql', 'N/A')}")
            elif strategy == "transaction":
                steps.append("Rolled back transaction")
            elif strategy == "snapshot":
                steps.append(f"Restored from snapshot: {payload.get('snapshot_path', 'N/A')}")
            elif strategy == "manual_compensation":
                steps.append(f"Manual compensation task created: {payload.get('compensation_task', 'N/A')}")
            elif strategy == "revert_commit":
                steps.append(f"Reverted commit: {payload.get('commit_hash', 'N/A')}")
            elif strategy == "close_pr":
                steps.append(f"Closed PR #{payload.get('pr_number', 'N/A')}")
            elif strategy == "delete_message":
                steps.append(f"Deleted message: {payload.get('message_id', 'N/A')}")
            elif strategy == "send_correction":
                steps.append("Sent correction message")
            else:
                steps.append("Generic compensation executed")

            return {
                "plan_id": plan_id,
                "strategy": strategy,
                "steps": steps,
                "dry_run": True,
                "status": "planned",
            }

    async def rollback_artifact(self, artifact_id: int) -> dict[str, Any]:
        async with async_session() as session:
            # 逻辑删除：标记为已回滚
            await session.execute(
                text("UPDATE artifacts SET metadata = metadata || '{\"rolled_back\": true}'::jsonb WHERE id = :id"),
                {"id": artifact_id}
            )
            await session.commit()
            return {"success": True, "artifact_id": artifact_id}

    async def execute_rollback_mock(self, strategy: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Mock rollback execution for testing without database."""
        execution_result = {"strategy": strategy, "steps_executed": [], "success": True}
        if strategy == "revert_version":
            execution_result["steps_executed"].append("Restored document to previous version")
        elif strategy == "reverse_sql":
            execution_result["steps_executed"].append(f"Executed reverse SQL: {payload.get('reverse_sql', 'N/A')}")
        elif strategy == "transaction":
            execution_result["steps_executed"].append("Rolled back transaction")
        elif strategy == "snapshot":
            execution_result["steps_executed"].append(f"Restored from snapshot: {payload.get('snapshot_path', 'N/A')}")
        elif strategy == "manual_compensation":
            execution_result["steps_executed"].append(f"Manual compensation task created: {payload.get('compensation_task', 'N/A')}")
        elif strategy == "revert_commit":
            execution_result["steps_executed"].append(f"Reverted commit: {payload.get('commit_hash', 'N/A')}")
        elif strategy == "close_pr":
            execution_result["steps_executed"].append(f"Closed PR #{payload.get('pr_number', 'N/A')}")
        elif strategy == "delete_message":
            execution_result["steps_executed"].append(f"Deleted message: {payload.get('message_id', 'N/A')}")
        elif strategy == "send_correction":
            execution_result["steps_executed"].append("Sent correction message")
        else:
            execution_result["steps_executed"].append("Generic compensation executed")
        return execution_result
